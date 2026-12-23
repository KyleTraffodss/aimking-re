package com.akfree;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileReader;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.security.MessageDigest;
import java.util.Map;

/**
 * v24 Fortress Anti-Ban Shield running exclusively inside 8 Ball Pool's virtual process
 * (:platform.gameplugin.P00).
 *
 * Verified against 8 Ball Pool 56.36.3 (versionCode=4100) binaries:
 *  1. Anybrain AI Biometrics Shield (com.miniclip.mcanybrain.Anybrain):
 *     - Uses 8BP's own verified public static switch `shouldRegisterTouches(boolean)` and static field
 *       `shouldRegisterTouches` (classes3.dex) to stop synthetic AutoPlay MotionEvents from being
 *       forwarded into `libanybrainSDK.so` -> `AnybrainTouchCallback` -> `deeep-storage.anybrain.gg`.
 *     - Touches ZERO bytes of `libgame-*.so` or `libanybrainSDK.so`, keeping `libloader.so` (Arxan
 *       `antamp_integrity_main_run`) checksums 100% intact.
 *  2. Per-Slot P00 Device Identity Spoofer:
 *     - Reads the active Account Vault slot (1..3) from `humanizer_vault.properties`.
 *     - When the slot uses a coherent device profile (not REAL_DEVICE), updates `android.os.Build.*`
 *       and injects a deterministic, persistent 16-hex `android_id` into `Settings$Secure`'s
 *       `sNameValueCache` (`mValues`) inside `:platform.gameplugin.P00` so 8BP sees an isolated
 *       device identity per slot instead of reusing a flagged phone's real `ANDROID_ID`.
 */
public final class P00FortressShield {
    private static volatile boolean processChecked = false;
    private static volatile boolean isGamePluginProcess = false;

    // Cached reflection handles for com.miniclip.mcanybrain.Anybrain
    private static volatile boolean anybrainLookupDone = false;
    private static volatile long lastAnybrainLookupMs = 0L;
    private static Class<?> anybrainClass = null;
    private static Field fShouldRegisterTouches = null;
    private static Method mShouldRegisterTouches = null;
    private static volatile int anybrainSuppressCount = 0;
    private static volatile String anybrainStatus = "WAIT";

    // Per-slot P00 identity state
    private static volatile int appliedIdentitySlot = -1;
    private static volatile String appliedIdentitySeed = "";
    private static volatile String identityStatus = "WAIT";

    private static volatile long lastTickMs = 0L;

    private P00FortressShield() {}

    public static synchronized void resetForTest() {
        processChecked = false;
        isGamePluginProcess = false;
        anybrainLookupDone = false;
        lastAnybrainLookupMs = 0L;
        anybrainClass = null;
        fShouldRegisterTouches = null;
        mShouldRegisterTouches = null;
        anybrainSuppressCount = 0;
        anybrainStatus = "WAIT";
        appliedIdentitySlot = -1;
        appliedIdentitySeed = "";
        identityStatus = "WAIT";
        lastTickMs = 0L;
    }

    public static String getAnybrainStatus() {
        return anybrainStatus;
    }

    public static int getAnybrainSuppressCount() {
        return anybrainSuppressCount;
    }

    public static String getIdentityStatus() {
        return identityStatus;
    }

    public static String getCompactHudTag() {
        return "AB:" + anybrainStatus + " | ID:" + identityStatus;
    }

    /**
     * Pure deterministic helper: derives a valid 16-char lowercase hex Android ID unique to a
     * Vault slot's seed + model so each slot presents a distinct persistent `android_id` to 8BP.
     */
    public static String deriveSlotAndroidId(String seedHex, String model) {
        String s = (seedHex == null || seedHex.length() == 0) ? "1" : seedHex.trim();
        String m = (model == null || model.length() == 0) ? "unknown" : model.trim();
        String hash = sha256Hex(s + ":p00_android_id_v24:" + m);
        return hash.substring(0, 16);
    }

    /**
     * Pure helper: constructs a coherent Android Build.FINGERPRINT string matching the slot's
     * {brand, codename, model} tuple so Build.* fields remain internally consistent.
     */
    public static String buildCoherentFingerprint(String brand, String codename, String model) {
        String b = sanitizeToken(brand, "samsung");
        String d = sanitizeToken(codename, "a54x");
        String m = sanitizeToken(model, "SM-A546E");
        return b + "/" + d + "/" + d + ":14/UP1A.231005.007/" + m + "XXU6B:user/release-keys";
    }

    private static String sanitizeToken(String s, String fallback) {
        if (s == null) return fallback;
        String t = s.trim().replace(' ', '_').replace('/', '_').replace(':', '_');
        return t.length() > 0 ? t : fallback;
    }

    /**
     * Lightweight periodic hook invoked from AqTuner.tune() inside `:platform.gameplugin.P00`.
     * No-ops immediately outside `:platform.gameplugin.P00`.
     */
    public static void onTick(long nowMs, boolean inMatch) {
        if (!isRunningInGamePluginProcess()) {
            return;
        }
        // Throttle to once per 750ms while in-match (re-asserts Anybrain=false if match start flipped it)
        // or once per 4000ms in lobby.
        long minInterval = inMatch ? 750L : 4000L;
        if (lastTickMs != 0L && (nowMs - lastTickMs) < minInterval) {
            return;
        }
        lastTickMs = nowMs;

        if (StealthConfig.p00IdentitySpoofEnabled) {
            applyP00IdentityIfNeeded();
        } else {
            identityStatus = "OFF";
        }

        if (StealthConfig.anybrainShieldEnabled) {
            enforceAnybrainShield(nowMs, null);
        } else {
            anybrainStatus = "OFF";
        }
    }

    /**
     * Enforces `shouldRegisterTouches = false` on `com.miniclip.mcanybrain.Anybrain` (or an injected
     * mock class in JVM unit tests). Returns true if the target class was muted cleanly.
     */
    public static synchronized boolean enforceAnybrainShield(long nowMs, Class<?> overrideClassForTest) {
        try {
            Class<?> cls = overrideClassForTest;
            if (cls == null) {
                if (!anybrainLookupDone && (nowMs - lastAnybrainLookupMs) >= 3000L) {
                    lastAnybrainLookupMs = nowMs;
                    anybrainClass = resolveAnybrainClass();
                    if (anybrainClass != null) {
                        anybrainLookupDone = true;
                        cacheAnybrainMembers(anybrainClass);
                    }
                }
                cls = anybrainClass;
            } else if (cls != anybrainClass) {
                anybrainClass = cls;
                anybrainLookupDone = true;
                cacheAnybrainMembers(cls);
            }

            if (cls == null) {
                anybrainStatus = "WAIT";
                return false;
            }

            boolean wasEnabled = true;
            if (fShouldRegisterTouches != null) {
                try {
                    wasEnabled = fShouldRegisterTouches.getBoolean(null);
                } catch (Throwable ignored) {}
            }

            if (wasEnabled) {
                boolean muted = false;
                if (mShouldRegisterTouches != null) {
                    try {
                        mShouldRegisterTouches.invoke(null, Boolean.FALSE);
                        muted = true;
                    } catch (Throwable ignored) {}
                }
                if (fShouldRegisterTouches != null) {
                    try {
                        fShouldRegisterTouches.setBoolean(null, false);
                        muted = true;
                    } catch (Throwable ignored) {}
                }
                if (muted) {
                    anybrainSuppressCount++;
                    anybrainStatus = "MUTED";
                    return true;
                }
            } else {
                anybrainStatus = "MUTED";
                return true;
            }
        } catch (Throwable t) {
            StealthConfig.recordError("fortress.ab", t);
        }
        return false;
    }

    private static void cacheAnybrainMembers(Class<?> cls) {
        fShouldRegisterTouches = null;
        mShouldRegisterTouches = null;
        try {
            Field f = cls.getDeclaredField("shouldRegisterTouches");
            f.setAccessible(true);
            fShouldRegisterTouches = f;
        } catch (Throwable ignored) {}
        try {
            Method m = cls.getDeclaredMethod("shouldRegisterTouches", boolean.class);
            m.setAccessible(true);
            mShouldRegisterTouches = m;
        } catch (Throwable ignored) {}
    }

    private static Class<?> resolveAnybrainClass() {
        final String name = "com.miniclip.mcanybrain.Anybrain";
        // 1. Try current Application ClassLoader (8BP's loaded APK ClassLoader inside P00)
        try {
            Class<?> at = Class.forName("android.app.ActivityThread");
            Object app = at.getMethod("currentApplication").invoke(null);
            if (app != null) {
                ClassLoader cl = app.getClass().getClassLoader();
                if (cl != null) {
                    try { return Class.forName(name, false, cl); } catch (Throwable ignored) {}
                }
            }
        } catch (Throwable ignored) {}
        // 2. Try thread context ClassLoader
        try {
            ClassLoader tcl = Thread.currentThread().getContextClassLoader();
            if (tcl != null) {
                try { return Class.forName(name, false, tcl); } catch (Throwable ignored) {}
            }
        } catch (Throwable ignored) {}
        // 3. Direct Class.forName fallback
        try {
            return Class.forName(name, false, P00FortressShield.class.getClassLoader());
        } catch (Throwable ignored) {
            return null;
        }
    }

    /**
     * Reads active slot profile from `humanizer_vault.properties` and applies coherent `Build.*`
     * + `Settings.Secure.ANDROID_ID` cache spoofing inside `:platform.gameplugin.P00`.
     */
    public static synchronized void applyP00IdentityIfNeeded() {
        File vf = new File(StealthConfig.getBaseDir(), "humanizer_vault.properties");
        if (!vf.exists()) {
            identityStatus = "NO_VAULT";
            return;
        }
        int activeSlot = 1;
        String seed = "";
        String model = "";
        String board = "";
        String codename = "";
        String brand = "";
        int prof = -1;

        BufferedReader br = null;
        try {
            br = new BufferedReader(new FileReader(vf));
            // Two-pass via small in-memory map? Simpler: parse activeSlot first or collect arrays[4]
            String[] seeds = new String[4];
            String[] models = new String[4];
            String[] boards = new String[4];
            String[] codes = new String[4];
            String[] brands = new String[4];
            int[] profs = new int[] { -1, -1, -1, -1 };

            String line;
            while ((line = br.readLine()) != null) {
                line = line.trim();
                if (line.length() == 0 || line.startsWith("#")) continue;
                int eq = line.indexOf('=');
                if (eq <= 0) continue;
                String k = line.substring(0, eq).trim();
                String v = line.substring(eq + 1).trim();
                if ("activeSlot".equals(k)) {
                    try {
                        int s = Integer.parseInt(v);
                        if (s >= 1 && s <= 3) activeSlot = s;
                    } catch (Throwable ignored) {}
                } else if (k.startsWith("slot") && k.length() >= 7) {
                    int s = k.charAt(4) - '0';
                    if (s < 1 || s > 3) continue;
                    String suf = k.substring(5);
                    if ("_seed".equals(suf)) seeds[s] = v;
                    else if ("_model".equals(suf)) models[s] = v;
                    else if ("_board".equals(suf)) boards[s] = v;
                    else if ("_codename".equals(suf)) codes[s] = v;
                    else if ("_brand".equals(suf)) brands[s] = v;
                    else if ("_profile".equals(suf)) {
                        try { profs[s] = Integer.parseInt(v); } catch (Throwable ignored) {}
                    }
                }
            }
            seed = seeds[activeSlot] != null ? seeds[activeSlot] : "";
            model = models[activeSlot] != null ? models[activeSlot] : "";
            board = boards[activeSlot] != null ? boards[activeSlot] : "";
            codename = codes[activeSlot] != null ? codes[activeSlot] : "";
            brand = brands[activeSlot] != null ? brands[activeSlot] : "";
            prof = profs[activeSlot];
        } catch (Throwable t) {
            StealthConfig.recordError("fortress.vault", t);
            return;
        } finally {
            try { if (br != null) br.close(); } catch (Throwable ignored) {}
        }

        if (prof == -2 || "REAL".equalsIgnoreCase(model)) {
            appliedIdentitySlot = activeSlot;
            appliedIdentitySeed = "REAL";
            identityStatus = "REAL";
            return;
        }
        if (seed.length() == 0 || model.length() == 0) {
            identityStatus = "WAIT";
            return;
        }
        if (appliedIdentitySlot == activeSlot && seed.equals(appliedIdentitySeed)) {
            return;
        }

        String fakeAndroidId = deriveSlotAndroidId(seed, model);
        String fakeFp = buildCoherentFingerprint(brand, codename, model);
        setStaticStringField("android.os.Build", "MODEL", model);
        setStaticStringField("android.os.Build", "BRAND", brand);
        setStaticStringField("android.os.Build", "MANUFACTURER", brand);
        setStaticStringField("android.os.Build", "DEVICE", codename);
        setStaticStringField("android.os.Build", "PRODUCT", codename);
        setStaticStringField("android.os.Build", "BOARD", board);
        setStaticStringField("android.os.Build", "HARDWARE", board);
        setStaticStringField("android.os.Build", "FINGERPRINT", fakeFp);
        injectSettingsSecureAndroidId(fakeAndroidId);

        appliedIdentitySlot = activeSlot;
        appliedIdentitySeed = seed;
        identityStatus = "A" + activeSlot + ":" + model;
    }

    private static void setStaticStringField(String clsName, String fieldName, String val) {
        if (val == null || val.length() == 0) return;
        try {
            Class<?> c = Class.forName(clsName);
            Field f = c.getDeclaredField(fieldName);
            f.setAccessible(true);
            f.set(null, val);
        } catch (Throwable ignored) {}
    }

    @SuppressWarnings("unchecked")
    private static void injectSettingsSecureAndroidId(String fakeAndroidId) {
        try {
            Class<?> sec = Class.forName("android.provider.Settings$Secure");
            Field fCache = sec.getDeclaredField("sNameValueCache");
            fCache.setAccessible(true);
            Object cache = fCache.get(null);
            if (cache == null) return;
            Field fValues = null;
            Class<?> cur = cache.getClass();
            while (cur != null && fValues == null) {
                try {
                    fValues = cur.getDeclaredField("mValues");
                } catch (NoSuchFieldException e) {
                    cur = cur.getSuperclass();
                }
            }
            if (fValues == null) return;
            fValues.setAccessible(true);
            Object mapObj = fValues.get(cache);
            if (mapObj instanceof Map) {
                synchronized (cache) {
                    ((Map<Object, Object>) mapObj).put("android_id", fakeAndroidId);
                }
            }
        } catch (Throwable ignored) {}
    }

    private static boolean isRunningInGamePluginProcess() {
        if (processChecked) return isGamePluginProcess;
        processChecked = true;
        BufferedReader br = null;
        try {
            br = new BufferedReader(new FileReader("/proc/self/cmdline"));
            String raw = br.readLine();
            if (raw != null) {
                String proc = raw.replace('\0', ' ').trim();
                isGamePluginProcess = proc.contains("gameplugin") || proc.contains("eightballpool");
            }
        } catch (Throwable ignored) {
            isGamePluginProcess = false;
        } finally {
            try { if (br != null) br.close(); } catch (Throwable ignored) {}
        }
        return isGamePluginProcess;
    }

    private static String sha256Hex(String s) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            byte[] d = md.digest(s.getBytes("UTF-8"));
            StringBuilder sb = new StringBuilder(64);
            for (int i = 0; i < d.length; i++) {
                sb.append(Character.forDigit((d[i] >> 4) & 0xF, 16))
                  .append(Character.forDigit(d[i] & 0xF, 16));
            }
            return sb.toString();
        } catch (Throwable t) {
            return "a1b2c3d4e5f60718";
        }
    }
}
