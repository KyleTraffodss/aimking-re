package com.akfree;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileReader;
import java.lang.reflect.Field;
import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.security.MessageDigest;
import java.util.Map;
import java.util.concurrent.CountDownLatch;

/**
 * v24 Fortress Anti-Ban Shield running exclusively inside 8 Ball Pool's virtual process
 * (:platform.gameplugin.P00).
 *
 * Verified against 8 Ball Pool 56.36.3 (versionCode=4100) binaries & Android 16 (API 36):
 *  1. Early Process-Birth Initialization + Watchdog (`onProcessInit` via `MemDumper.start()`):
 *     - Executes from `MainApp.<clinit>()` BEFORE 8BP's `Application.onCreate()` and login SDK
 *       read `Build.*` / `Settings.Secure.ANDROID_ID` or call `Anybrain.init(Activity)`.
 *     - Keeps a lightweight 1.5s daemon watchdog inside `:platform.gameplugin.P00` so protection
 *       remains active even when AutoQueue is OFF (manual Aim Line or AutoPlay-only sessions).
 *  2. Anybrain AI Biometrics Pre-Init Kill-Switch & Touch Mute (`com.miniclip.mcanybrain.Anybrain`):
 *     - Pre-init path: if caught before `Anybrain.init(Activity)`, pre-marks `initialized = true`,
 *       `loadedLibrary = false`, `shouldRegisterTouches = false`, and releases `loadLibraryCountDown`
 *       so `libanybrainSDK.so` NEVER loads — stopping BOTH synthetic touch capture AND NDK
 *       `ASensorManager` Accelerometer/Gyroscope streaming to `deeep-storage.anybrain.gg`.
 *     - Post-init fallback: if `Anybrain.init()` already ran, continuously enforces
 *       `shouldRegisterTouches(false)` so synthetic AutoPlay touches never reach `AnybrainTouchCallback`.
 *     - Touches ZERO bytes of `libgame-*.so` or `libanybrainSDK.so`, keeping `libloader.so` (Arxan
 *       `antamp_integrity_main_run`) checksums 100% intact.
 *  3. Per-Slot P00 Device Identity Spoofer (Android 8–16 safe):
 *     - Updates `android.os.Build.*` coherently from the active Account Vault slot (`Acc 1..3`).
 *     - Wraps `Settings$Secure.sNameValueCache.mProviderHolder.mContentProvider` (`IContentProvider`)
 *       with a dynamic `Proxy` intercepting `GET_secure` / `"android_id"` (surviving Android 12–16
 *       `mGenerationTracker` cache invalidations!) AND updates `mValues`, then performs honest
 *       read-back verification (`A1+AID` vs `A1+BUILD`).
 */
public final class P00FortressShield {
    private static volatile boolean processChecked = false;
    private static volatile boolean isGamePluginProcess = false;
    private static volatile boolean watchdogStarted = false;

    // Cached reflection handles for com.miniclip.mcanybrain.Anybrain
    private static volatile boolean anybrainLookupDone = false;
    private static volatile long lastAnybrainLookupMs = 0L;
    private static Class<?> anybrainClass = null;
    private static Field fInitialized = null;
    private static Field fInitializing = null;
    private static Field fLoadedLibrary = null;
    private static Field fLoadLibraryCountDown = null;
    private static Field fShouldRegisterTouches = null;
    private static Method mShouldRegisterTouches = null;
    private static volatile int anybrainSuppressCount = 0;
    private static volatile String anybrainStatus = "WAIT";

    // Per-slot P00 identity state & live IContentProvider proxy target
    private static volatile int appliedIdentitySlot = -1;
    private static volatile String appliedIdentitySeed = "";
    private static volatile boolean androidIdVerified = false;
    private static volatile String activeFakeAndroidId = null;
    private static volatile boolean providerProxyInstalled = false;
    private static volatile String identityStatus = "WAIT";

    private static volatile long lastTickMs = 0L;

    private P00FortressShield() {}

    public static synchronized void resetForTest() {
        processChecked = false;
        isGamePluginProcess = false;
        watchdogStarted = false;
        anybrainLookupDone = false;
        lastAnybrainLookupMs = 0L;
        anybrainClass = null;
        fInitialized = null;
        fInitializing = null;
        fLoadedLibrary = null;
        fLoadLibraryCountDown = null;
        fShouldRegisterTouches = null;
        mShouldRegisterTouches = null;
        anybrainSuppressCount = 0;
        anybrainStatus = "WAIT";
        appliedIdentitySlot = -1;
        appliedIdentitySeed = "";
        androidIdVerified = false;
        activeFakeAndroidId = null;
        providerProxyInstalled = false;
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

    /**
     * Pure testable matcher for `IContentProvider.call(...)` interception across Android 8–16.
     * Matches any `call` overload where `"GET_secure"` is immediately followed by `"android_id"`
     * (Android 10-11 4-arg and Android 12-16 AttributionSource 5-arg signatures alike).
     * Returns `fakeId` when matched, or null to delegate unchanged to the real provider.
     */
    public static String matchSettingsSecureAndroidIdCall(String methodName, Object[] args, String fakeId) {
        if (fakeId == null || fakeId.length() == 0) return null;
        if (!"call".equals(methodName) || args == null || args.length < 2) return null;
        for (int i = 0; i + 1 < args.length; i++) {
            if ("GET_secure".equals(args[i]) && "android_id".equals(args[i + 1])) {
                return fakeId;
            }
        }
        return null;
    }

    private static String sanitizeToken(String s, String fallback) {
        if (s == null) return fallback;
        String t = s.trim().replace(' ', '_').replace('/', '_').replace(':', '_');
        return t.length() > 0 ? t : fallback;
    }

    /**
     * Early process-birth hook called from `MemDumper.start()` inside `MainApp.<clinit>()`.
     * No-ops immediately outside `:platform.gameplugin.P00` (zero cost in host/:lbcore).
     */
    public static synchronized void onProcessInit() {
        if (!isRunningInGamePluginProcess()) {
            return;
        }
        long now = System.currentTimeMillis();
        try {
            StealthConfig.reload(true, now);
            if (StealthConfig.p00IdentitySpoofEnabled) {
                applyP00IdentityIfNeeded();
            } else {
                activeFakeAndroidId = null;
                identityStatus = "OFF";
            }
            if (StealthConfig.anybrainShieldEnabled) {
                enforceAnybrainShield(now, null);
            } else {
                anybrainStatus = "OFF";
            }
        } catch (Throwable t) {
            StealthConfig.recordError("fortress.init", t);
        }

        if (!watchdogStarted) {
            watchdogStarted = true;
            Thread t = new Thread(new Runnable() {
                public void run() {
                    while (true) {
                        try {
                            Thread.sleep(1500L);
                            onTick(System.currentTimeMillis(), false);
                        } catch (InterruptedException ie) {
                            return;
                        } catch (Throwable ignored) {}
                    }
                }
            }, "P00FortressWatch");
            t.setDaemon(true);
            t.setPriority(Thread.MIN_PRIORITY);
            t.start();
        }
    }

    /**
     * Lightweight periodic hook invoked both from `AqTuner.tune()` and `P00FortressWatch`.
     * No-ops immediately outside `:platform.gameplugin.P00`.
     */
    public static void onTick(long nowMs, boolean inMatch) {
        if (!isRunningInGamePluginProcess()) {
            return;
        }
        long minInterval = inMatch ? 750L : 1500L;
        if (lastTickMs != 0L && (nowMs - lastTickMs) < minInterval) {
            return;
        }
        lastTickMs = nowMs;

        // Sync live UI toggles / slot switches written by :lbcore immediately
        StealthConfig.reloadIfDiskChanged(nowMs);

        if (StealthConfig.p00IdentitySpoofEnabled) {
            applyP00IdentityIfNeeded();
        } else {
            activeFakeAndroidId = null;
            androidIdVerified = false;
            identityStatus = "OFF";
        }

        if (StealthConfig.anybrainShieldEnabled) {
            enforceAnybrainShield(nowMs, null);
        } else {
            anybrainStatus = "OFF";
        }

        StealthConfig.recordFortressStatus(anybrainStatus, identityStatus);
    }

    /**
     * Enforces Anybrain protection on `com.miniclip.mcanybrain.Anybrain` (or a mock class in JVM tests):
     *  - Pre-init (`!initialized && !initializing && !loadedLibrary`): pre-marks `initialized = true`,
     *    keeps `loadedLibrary = false`, sets `shouldRegisterTouches = false`, and counts down
     *    `loadLibraryCountDown` so `libanybrainSDK.so` (touches + NDK Accel/Gyro) NEVER loads.
     *  - Post-init fallback: continuously enforces `shouldRegisterTouches(false)` + field `false`.
     */
    public static synchronized boolean enforceAnybrainShield(long nowMs, Class<?> overrideClassForTest) {
        try {
            Class<?> cls = overrideClassForTest;
            if (cls == null) {
                if (!anybrainLookupDone && (nowMs - lastAnybrainLookupMs) >= 1200L) {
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

            // 1. Pre-init kill-switch: prevent libanybrainSDK.so & ASensorManager from ever loading
            if (fInitialized != null && fLoadedLibrary != null) {
                try {
                    boolean isInit = fInitialized.getBoolean(null);
                    boolean isIniting = (fInitializing != null) && fInitializing.getBoolean(null);
                    boolean isLoaded = fLoadedLibrary.getBoolean(null);
                    if (!isInit && !isIniting && !isLoaded) {
                        if (mShouldRegisterTouches != null) {
                            try { mShouldRegisterTouches.invoke(null, Boolean.FALSE); } catch (Throwable ignored) {}
                        }
                        if (fShouldRegisterTouches != null) {
                            try { fShouldRegisterTouches.setBoolean(null, false); } catch (Throwable ignored) {}
                        }
                        fLoadedLibrary.setBoolean(null, false);
                        fInitialized.setBoolean(null, true);
                        if (fLoadLibraryCountDown != null) {
                            Object latch = fLoadLibraryCountDown.get(null);
                            if (latch instanceof CountDownLatch) {
                                ((CountDownLatch) latch).countDown();
                            }
                        }
                        anybrainSuppressCount++;
                        anybrainStatus = "BLOCKED";
                        return true;
                    }
                    if (isInit && !isLoaded) {
                        // Already pre-blocked cleanly; keep touches false
                        if (fShouldRegisterTouches != null && fShouldRegisterTouches.getBoolean(null)) {
                            fShouldRegisterTouches.setBoolean(null, false);
                            anybrainSuppressCount++;
                        }
                        anybrainStatus = "BLOCKED";
                        return true;
                    }
                } catch (Throwable ignored) {}
            }

            // 2. Post-init fallback: mute synthetic touch forwarding if libanybrainSDK.so already loaded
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
        fInitialized = null;
        fInitializing = null;
        fLoadedLibrary = null;
        fLoadLibraryCountDown = null;
        fShouldRegisterTouches = null;
        mShouldRegisterTouches = null;
        fInitialized = findDeclaredField(cls, "initialized");
        fInitializing = findDeclaredField(cls, "initializing");
        fLoadedLibrary = findDeclaredField(cls, "loadedLibrary");
        fLoadLibraryCountDown = findDeclaredField(cls, "loadLibraryCountDown");
        fShouldRegisterTouches = findDeclaredField(cls, "shouldRegisterTouches");
        try {
            Method m = cls.getDeclaredMethod("shouldRegisterTouches", boolean.class);
            m.setAccessible(true);
            mShouldRegisterTouches = m;
        } catch (Throwable ignored) {}
    }

    private static Field findDeclaredField(Class<?> cls, String name) {
        Class<?> cur = cls;
        while (cur != null) {
            try {
                Field f = cur.getDeclaredField(name);
                f.setAccessible(true);
                return f;
            } catch (NoSuchFieldException e) {
                cur = cur.getSuperclass();
            } catch (Throwable t) {
                return null;
            }
        }
        return null;
    }

    private static Class<?> resolveAnybrainClass() {
        final String name = "com.miniclip.mcanybrain.Anybrain";
        // 1. Try current Application ClassLoader (8BP's loaded APK ClassLoader inside P00)
        try {
            Object app = getCurrentApplication();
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

    private static Object getCurrentApplication() {
        try {
            Class<?> at = Class.forName("android.app.ActivityThread");
            return at.getMethod("currentApplication").invoke(null);
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static Object getCurrentContentResolver() {
        try {
            Object app = getCurrentApplication();
            if (app != null) {
                return app.getClass().getMethod("getContentResolver").invoke(app);
            }
        } catch (Throwable ignored) {}
        return null;
    }

    private static Object newSpoofBundle(String fakeAndroidId) throws Exception {
        Class<?> bundleCls = Class.forName("android.os.Bundle");
        Object b = bundleCls.getConstructor(int.class).newInstance(Integer.valueOf(1));
        bundleCls.getMethod("putString", String.class, String.class).invoke(b, "value", fakeAndroidId);
        return b;
    }

    private static String readSettingsSecureAndroidId(Object cr) {
        if (cr == null) return null;
        try {
            Class<?> sec = Class.forName("android.provider.Settings$Secure");
            Class<?> crCls = Class.forName("android.content.ContentResolver");
            Method mGet = sec.getMethod("getString", crCls, String.class);
            Object v = mGet.invoke(null, cr, "android_id");
            return (v instanceof String) ? (String) v : null;
        } catch (Throwable ignored) {
            return null;
        }
    }

    /**
     * Reads active slot profile from `humanizer_vault.properties` and applies coherent `Build.*`
     * + Android 8–16 `Settings.Secure.ANDROID_ID` proxy/cache spoofing inside `:platform.gameplugin.P00`.
     */
    public static synchronized void applyP00IdentityIfNeeded() {
        File vf = new File(StealthConfig.getBaseDir(), "humanizer_vault.properties");
        if (!vf.exists()) {
            activeFakeAndroidId = null;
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
            activeFakeAndroidId = null;
            androidIdVerified = false;
            identityStatus = "REAL";
            return;
        }
        if (seed.length() == 0 || model.length() == 0) {
            identityStatus = "WAIT";
            return;
        }

        boolean sameSlot = (appliedIdentitySlot == activeSlot && seed.equals(appliedIdentitySeed));
        if (sameSlot && androidIdVerified) {
            return;
        }

        String fakeAndroidId = deriveSlotAndroidId(seed, model);
        if (!sameSlot) {
            String fakeFp = buildCoherentFingerprint(brand, codename, model);
            setStaticStringField("android.os.Build", "MODEL", model);
            setStaticStringField("android.os.Build", "BRAND", brand);
            setStaticStringField("android.os.Build", "MANUFACTURER", brand);
            setStaticStringField("android.os.Build", "DEVICE", codename);
            setStaticStringField("android.os.Build", "PRODUCT", codename);
            setStaticStringField("android.os.Build", "BOARD", board);
            setStaticStringField("android.os.Build", "HARDWARE", board);
            setStaticStringField("android.os.Build", "FINGERPRINT", fakeFp);
            appliedIdentitySlot = activeSlot;
            appliedIdentitySeed = seed;
            androidIdVerified = false;
        }

        int aidState = injectAndVerifySettingsSecureAndroidId(fakeAndroidId);
        if (aidState == 2) {
            androidIdVerified = true;
            identityStatus = "A" + activeSlot + "+AID";
        } else if (aidState == 1) {
            // Applied early during <clinit> before Application attached; watchdog will verify on next tick
            identityStatus = "A" + activeSlot + "+BOOT";
        } else {
            identityStatus = "A" + activeSlot + "+BUILD";
        }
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

    /**
     * Installs Android 8–16 safe `IContentProvider` proxy on `Settings$Secure.sNameValueCache.mProviderHolder`
     * + updates `mValues` cache, then verifies via real `Settings.Secure.getString(cr, "android_id")`.
     * Returns: 2 = verified read-back match, 1 = waiting for ContentResolver attachment, 0 = failed.
     */
    @SuppressWarnings("unchecked")
    private static int injectAndVerifySettingsSecureAndroidId(String fakeAndroidId) {
        activeFakeAndroidId = fakeAndroidId;
        Object cr = getCurrentContentResolver();
        try {
            Class<?> sec = Class.forName("android.provider.Settings$Secure");
            Field fCache = findDeclaredField(sec, "sNameValueCache");
            if (fCache == null) return cr == null ? 1 : 0;
            Object cache = fCache.get(null);
            if (cache == null) return cr == null ? 1 : 0;

            // Layer 1: Wrap mProviderHolder.mContentProvider (survives Android 12–16 mGenerationTracker clears!)
            Field fHolder = findDeclaredField(cache.getClass(), "mProviderHolder");
            if (fHolder != null) {
                Object holder = fHolder.get(cache);
                if (holder != null) {
                    Field fProvider = findDeclaredField(holder.getClass(), "mContentProvider");
                    if (fProvider != null) {
                        Object realProvider = fProvider.get(holder);
                        if (realProvider == null && cr != null) {
                            try {
                                Class<?> crCls = Class.forName("android.content.ContentResolver");
                                Method mGet = holder.getClass().getDeclaredMethod("getProvider", crCls);
                                mGet.setAccessible(true);
                                realProvider = mGet.invoke(holder, cr);
                            } catch (Throwable ignored) {}
                        }
                        if (realProvider != null && !providerProxyInstalled) {
                            Class<?> icpCls = Class.forName("android.content.IContentProvider");
                            if (icpCls.isInstance(realProvider) && !Proxy.isProxyClass(realProvider.getClass())) {
                                final Object target = realProvider;
                                Object proxy = Proxy.newProxyInstance(
                                        icpCls.getClassLoader(),
                                        new Class<?>[] { icpCls },
                                        new InvocationHandler() {
                                            public Object invoke(Object p, Method m, Object[] args) throws Throwable {
                                                String spoofVal = matchSettingsSecureAndroidIdCall(
                                                        m.getName(), args, activeFakeAndroidId);
                                                if (spoofVal != null) {
                                                    return newSpoofBundle(spoofVal);
                                                }
                                                try {
                                                    return m.invoke(target, args);
                                                } catch (java.lang.reflect.InvocationTargetException ite) {
                                                    throw ite.getTargetException();
                                                }
                                            }
                                        });
                                synchronized (holder) {
                                    fProvider.set(holder, proxy);
                                }
                                providerProxyInstalled = true;
                            }
                        }
                    }
                }
            }

            // Layer 2: Update in-process mValues cache as well
            Field fValues = findDeclaredField(cache.getClass(), "mValues");
            if (fValues != null) {
                Object mapObj = fValues.get(cache);
                if (mapObj instanceof Map) {
                    synchronized (cache) {
                        ((Map<Object, Object>) mapObj).put("android_id", fakeAndroidId);
                    }
                }
            }

            // Layer 3: Honest read-back check once ContentResolver is attached
            if (cr == null) {
                return 1;
            }
            String observed = readSettingsSecureAndroidId(cr);
            return fakeAndroidId.equals(observed) ? 2 : 0;
        } catch (Throwable t) {
            if (cr != null) {
                StealthConfig.recordError("fortress.aid", t);
            }
            return cr == null ? 1 : 0;
        }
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
