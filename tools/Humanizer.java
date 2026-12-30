package com.akfree;

import android.content.Context;
import android.content.SharedPreferences;
import android.provider.Settings;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.Random;

/**
 * Coherent multi-account persistent device identity humanizer (v19).
 *
 * Key upgrades over v18:
 *  - Coherent real-world device tuples {model, board, codename, brand} so boards never
 *    mismatch models (fixes v18's mismatched universal5485 + CPH2173 pairing).
 *  - 3-slot persistent Account Vault (Acc 1 / Acc 2 / Acc 3) stored in
 *    /sdcard/Android/data/com.xxxx.seconding/files/humanizer_vault.properties, with
 *    automatic one-time migration from legacy v18 humanizer_profile.properties.
 *  - Constant host package name ("com.xxxx.seconding") across processes so :platform.gameplugin.P00
 *    and com.xxxx.seconding always produce the exact same device_id hash.
 */
public final class Humanizer {
    private static final String DEFAULT_DIR = "/sdcard/Android/data/com.xxxx.seconding/files";
    private static volatile String baseDir = DEFAULT_DIR;
    public static final int NUM_SLOTS = 3;
    private static final int PROFILE_REAL_DEVICE = -2;

    // Coherent {model, board, codename, brand} real Android device tuples
    private static final String[][] PROFILES = {
            {"SM-A125F",      "mt6765",    "a12",           "samsung"},
            {"SM-A325F",      "mt6768",    "a32",           "samsung"},
            {"SM-A525F",      "atoll",     "a52q",          "samsung"},
            {"SM-A546E",      "s5e8835",   "a54x",          "samsung"},
            {"SM-M127F",      "exynos850", "m12",           "samsung"},
            {"CPH2173",       "lahaina",   "OP4E5D",        "OPPO"},
            {"CPH2387",       "holi",      "OP535DL1",      "OPPO"},
            {"CPH2477",       "mt6833",    "OP565BL1",      "OPPO"},
            {"RMX3231",       "ums9230",   "RE5499",        "realme"},
            {"RMX3363",       "lahaina",   "RE548B",        "realme"},
            {"220333QAG",     "bengal",    "fog",           "Xiaomi"},
            {"2201117TG",     "bengal",    "spes",          "Xiaomi"},
            {"M2003J15SC",    "mt6768",    "merlin",        "Xiaomi"},
            {"23021RAA2Y",    "bengal",    "tapas",         "Xiaomi"},
            {"V2026",         "bengal",    "PD2038F",       "vivo"},
            {"Infinix X688B", "mt6765",    "Infinix-X688B", "Infinix"}
    };

    private static volatile int activeSlot = 1; // 1..NUM_SLOTS
    private static final long[] slotSeed = new long[NUM_SLOTS + 1];
    private static final int[] slotProfIdx = new int[NUM_SLOTS + 1];
    private static volatile long cachedMtime = -1L;

    // Ephemeral fallback when stableDeviceId == false
    private static volatile long ephemeralSeed = 0L;
    private static volatile int ephemeralProfIdx = 0;

    private Humanizer() {}

    /** Allows unit tests to redirect vault storage to a temp folder. */
    public static synchronized void setBaseDirForTest(String dir) {
        baseDir = (dir != null && dir.length() > 0) ? dir : DEFAULT_DIR;
        clearMemoryCache();
    }

    public static synchronized void clearMemoryCache() {
        activeSlot = 1;
        for (int i = 0; i <= NUM_SLOTS; i++) {
            slotSeed[i] = 0L;
            slotProfIdx[i] = -1;
        }
        cachedMtime = -1L;
        ephemeralSeed = 0L;
        ephemeralProfIdx = 0;
    }

    private static File resolveDir(Context ctx) {
        File extDir = new File(baseDir);
        if (extDir.exists() || extDir.mkdirs()) {
            return extDir;
        }
        if (ctx != null) {
            try {
                File internal = ctx.getFilesDir();
                if (internal != null) return internal;
            } catch (Throwable ignored) {}
        }
        return extDir;
    }

    private static File vaultFile(Context ctx) {
        return new File(resolveDir(ctx), "humanizer_vault.properties");
    }

    private static File legacyProfileFile(Context ctx) {
        return new File(resolveDir(ctx), "humanizer_profile.properties");
    }

    private static boolean isStableMode() {
        try {
            Class<?> sc = Class.forName("com.akfree.StealthConfig");
            sc.getMethod("reload", boolean.class).invoke(null, Boolean.FALSE);
            return sc.getField("stableDeviceId").getBoolean(null);
        } catch (Throwable ignored) {
            return true;
        }
    }

    private static int findProfileIndexByModel(String model) {
        if (model == null) return -1;
        for (int i = 0; i < PROFILES.length; i++) {
            if (PROFILES[i][0].equalsIgnoreCase(model)) return i;
        }
        return -1;
    }

    private static void generateIntoSlot(int slot) {
        long s = new SecureRandom().nextLong();
        if (s == 0L) s = 1L;
        Random r = new Random(s);
        slotSeed[slot] = s;
        slotProfIdx[slot] = r.nextInt(PROFILES.length);
    }

    private static synchronized void ensureLoaded(Context ctx) {
        boolean stable = isStableMode();
        if (!stable) {
            if (ephemeralSeed == 0L) {
                long s = new SecureRandom().nextLong();
                if (s == 0L) s = 1L;
                ephemeralSeed = s;
                ephemeralProfIdx = new Random(s).nextInt(PROFILES.length);
            }
            return;
        }

        File vf = vaultFile(ctx);
        if (vf.exists()) {
            long mt = vf.lastModified();
            if (isSlotReady(activeSlot) && mt == cachedMtime) {
                return;
            }
            if (loadVault(vf, mt)) {
                if (!isSlotReady(activeSlot)) {
                    generateIntoSlot(activeSlot);
                    saveVault(vf);
                }
                return;
            }
        }

        // One-time migration from v18 humanizer_profile.properties (preserves seed, repairs board coherence)
        File legacy = legacyProfileFile(ctx);
        if (legacy.exists() && migrateLegacyIntoSlot1(legacy)) {
            activeSlot = 1;
            saveVault(vf);
            return;
        }

        // Fresh initialization
        activeSlot = 1;
        generateIntoSlot(1);
        saveVault(vf);
    }

    private static boolean migrateLegacyIntoSlot1(File legacy) {
        BufferedReader br = null;
        try {
            br = new BufferedReader(new FileReader(legacy));
            long seed = 0L;
            String model = null;
            String line;
            while ((line = br.readLine()) != null) {
                line = line.trim();
                int eq = line.indexOf('=');
                if (eq <= 0) continue;
                String k = line.substring(0, eq).trim();
                String v = line.substring(eq + 1).trim();
                if ("seed".equals(k)) {
                    seed = Long.parseUnsignedLong(v, 16);
                } else if ("model".equals(k) && v.length() > 0) {
                    model = v;
                }
            }
            if (seed != 0L) {
                int idx = findProfileIndexByModel(model);
                if (idx < 0) {
                    idx = new Random(seed).nextInt(PROFILES.length);
                }
                slotSeed[1] = seed;
                slotProfIdx[1] = idx;
                return true;
            }
        } catch (Throwable ignored) {
        } finally {
            try { if (br != null) br.close(); } catch (Throwable ignored) {}
        }
        return false;
    }

    private static boolean loadVault(File f, long mt) {
        BufferedReader br = null;
        try {
            int parsedActive = 1;
            long[] seeds = new long[NUM_SLOTS + 1];
            int[] profs = new int[NUM_SLOTS + 1];
            for (int i = 0; i <= NUM_SLOTS; i++) profs[i] = -1;

            br = new BufferedReader(new FileReader(f));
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
                        if (s >= 1 && s <= NUM_SLOTS) parsedActive = s;
                    } catch (NumberFormatException ignored) {}
                } else if (k.startsWith("slot") && k.length() >= 7) {
                    int slot = k.charAt(4) - '0';
                    if (slot < 1 || slot > NUM_SLOTS) continue;
                    String suffix = k.substring(5);
                    if ("_seed".equals(suffix)) {
                        try {
                            seeds[slot] = Long.parseUnsignedLong(v, 16);
                        } catch (NumberFormatException ignored) {}
                    } else if ("_profile".equals(suffix)) {
                        try {
                            int idx = Integer.parseInt(v);
                            if (idx == PROFILE_REAL_DEVICE || (idx >= 0 && idx < PROFILES.length)) {
                                profs[slot] = idx;
                            }
                        } catch (NumberFormatException ignored) {}
                    } else if ("_model".equals(suffix) && profs[slot] == -1) {
                        if ("REAL".equalsIgnoreCase(v)) {
                            profs[slot] = PROFILE_REAL_DEVICE;
                        } else {
                            int idx = findProfileIndexByModel(v);
                            if (idx >= 0) profs[slot] = idx;
                        }
                    }
                }
            }

            boolean anyValid = false;
            for (int i = 1; i <= NUM_SLOTS; i++) {
                if (profs[i] == PROFILE_REAL_DEVICE || (seeds[i] != 0L && profs[i] >= 0)) {
                    slotSeed[i] = (profs[i] == PROFILE_REAL_DEVICE && seeds[i] == 0L) ? 1L : seeds[i];
                    slotProfIdx[i] = profs[i];
                    anyValid = true;
                } else {
                    slotSeed[i] = 0L;
                    slotProfIdx[i] = -1;
                }
            }
            if (anyValid) {
                activeSlot = parsedActive;
                cachedMtime = mt;
                return true;
            }
        } catch (Throwable ignored) {
        } finally {
            try { if (br != null) br.close(); } catch (Throwable ignored) {}
        }
        return false;
    }

    private static boolean isSlotReady(int slot) {
        if (slot < 1 || slot > NUM_SLOTS) return false;
        return slotProfIdx[slot] == PROFILE_REAL_DEVICE || (slotSeed[slot] != 0L && slotProfIdx[slot] >= 0);
    }

    private static String safeBuildField(String name, String fallback) {
        try {
            String v = (String) android.os.Build.class.getField(name).get(null);
            if (v != null && v.trim().length() > 0) return v.trim();
        } catch (Throwable ignored) {}
        return fallback;
    }

    private static void saveVault(File target) {
        FileOutputStream o = null;
        try {
            File parent = target.getParentFile();
            if (parent != null && !parent.exists()) parent.mkdirs();
            StringBuilder sb = new StringBuilder(512);
            sb.append("# AimKing v21 Persistent Coherent Device Vault (Slots 1..3)\n");
            sb.append("activeSlot=").append(activeSlot).append('\n');
            for (int i = 1; i <= NUM_SLOTS; i++) {
                if (!isSlotReady(i)) continue;
                if (slotProfIdx[i] == PROFILE_REAL_DEVICE) {
                    sb.append("slot").append(i).append("_seed=1\n");
                    sb.append("slot").append(i).append("_profile=").append(PROFILE_REAL_DEVICE).append('\n');
                    sb.append("slot").append(i).append("_model=REAL\n");
                    sb.append("slot").append(i).append("_board=").append(safeBuildField("BOARD", "real")).append('\n');
                    sb.append("slot").append(i).append("_codename=").append(safeBuildField("DEVICE", "real")).append('\n');
                    sb.append("slot").append(i).append("_brand=").append(safeBuildField("BRAND", "real")).append('\n');
                } else {
                    String[] p = PROFILES[slotProfIdx[i]];
                    sb.append("slot").append(i).append("_seed=").append(Long.toHexString(slotSeed[i])).append('\n');
                    sb.append("slot").append(i).append("_profile=").append(slotProfIdx[i]).append('\n');
                    sb.append("slot").append(i).append("_model=").append(p[0]).append('\n');
                    sb.append("slot").append(i).append("_board=").append(p[1]).append('\n');
                    sb.append("slot").append(i).append("_codename=").append(p[2]).append('\n');
                    sb.append("slot").append(i).append("_brand=").append(p[3]).append('\n');
                }
            }
            sb.append("updated_ms=").append(System.currentTimeMillis()).append('\n');

            File tmp = new File(parent, target.getName() + ".tmp");
            o = new FileOutputStream(tmp, false);
            o.write(sb.toString().getBytes("UTF-8"));
            o.flush();
            o.close();
            o = null;
            if (!tmp.renameTo(target)) {
                o = new FileOutputStream(target, false);
                o.write(sb.toString().getBytes("UTF-8"));
                o.flush();
                o.close();
                o = null;
                tmp.delete();
            }
            cachedMtime = target.lastModified();
        } catch (Throwable ignored) {
        } finally {
            try { if (o != null) o.close(); } catch (Throwable ignored) {}
        }
    }

    public static synchronized int getActiveSlot(Context ctx) {
        ensureLoaded(ctx);
        return activeSlot;
    }

    /** Switches active persistent Account Vault slot (1..3); creates coherent profile on first use. */
    public static synchronized String switchSlot(Context ctx, int slot) {
        if (slot < 1 || slot > NUM_SLOTS) slot = 1;
        ensureLoaded(ctx);
        activeSlot = slot;
        if (!isSlotReady(slot)) {
            generateIntoSlot(slot);
        }
        saveVault(vaultFile(ctx));
        if (ctx != null) {
            apply(ctx);
        }
        return getCurrentSummary(ctx);
    }

    /** Resets active account slot to the real physical phone's current device identity (zero fake model). */
    public static synchronized String bindRealDevice(Context ctx) {
        ensureLoaded(ctx);
        int s = activeSlot;
        slotProfIdx[s] = PROFILE_REAL_DEVICE;
        slotSeed[s] = 1L;
        saveVault(vaultFile(ctx));
        if (ctx != null) {
            apply(ctx);
        }
        return getCurrentSummary(ctx);
    }

    /** Manually rotates ONLY the active account slot's seed + coherent device profile. */
    public static synchronized String rotateIdentity(Context ctx) {
        ensureLoaded(ctx);
        int s = activeSlot;
        long prev = slotSeed[s];
        for (int tries = 0; tries < 5; tries++) {
            generateIntoSlot(s);
            if (slotSeed[s] != prev) break;
        }
        saveVault(vaultFile(ctx));
        if (ctx != null) {
            apply(ctx);
        }
        return getCurrentSummary(ctx);
    }

    /** Display summary for the Stealth tab, e.g. "[A1] a4f9c2e1 | REAL: CPH2637" or "[A2] ... | SM-M127F (exynos850)". */
    public static synchronized String getCurrentSummary(Context ctx) {
        ensureLoaded(ctx);
        boolean stable = isStableMode();
        int idx = stable ? slotProfIdx[activeSlot] : ephemeralProfIdx;
        String id = deviceId(ctx);
        String prefix = (id != null && id.length() >= 8) ? id.substring(0, 8) : "00000000";
        String tag = stable ? ("[A" + activeSlot + "] ") : "[TEMP] ";
        if (stable && idx == PROFILE_REAL_DEVICE) {
            String rm = safeBuildField("MODEL", "Phone");
            String rb = safeBuildField("BOARD", "stock");
            return tag + prefix + " | REAL: " + rm + " (" + rb + ")";
        }
        if (idx < 0 || idx >= PROFILES.length) idx = 0;
        String[] prof = PROFILES[idx];
        return tag + prefix + " | " + prof[0] + " (" + prof[1] + ")";
    }

    public static void apply(Context ctx) {
        try {
            if (ctx == null) return;
            ensureLoaded(ctx);
            long seed = isStableMode() ? slotSeed[activeSlot] : ephemeralSeed;
            SharedPreferences pal = ctx.getSharedPreferences("pal_auth_prefs", 0);
            String h = hex(Long.toHexString(seed));
            pal.edit()
                    .putString("pal_token", "local-" + h.substring(0, 16))
                    .putString("pal_key", "local")
                    .putString("pal_username", "guest-" + h.substring(16, 20))
                    .putString("pal_password", "")
                    .putLong("pal_expires_at", 4102444800000L)
                    .apply();
            setFirebaseId(ctx, seed);
        } catch (Throwable ignored) {}
    }

    /** Replacement for PalAuthClient.getDeviceId: persistent coherent per-account device_id. */
    public static String deviceId(Context ctx) {
        try {
            ensureLoaded(ctx);
            boolean stable = isStableMode();
            long seed = stable ? slotSeed[activeSlot] : ephemeralSeed;
            int idx = stable ? slotProfIdx[activeSlot] : ephemeralProfIdx;
            String androidId = "";
            // Constant host package guarantees identical hash in :platform.gameplugin.P00 and launcher
            final String pkg = "com.xxxx.seconding";
            if (ctx != null) {
                try {
                    String aid = Settings.Secure.getString(ctx.getContentResolver(), "android_id");
                    if (aid != null) androidId = aid;
                } catch (Throwable ignored) {}
            }
            if (stable && idx == PROFILE_REAL_DEVICE) {
                String rm = safeBuildField("MODEL", "unknown");
                String rb = safeBuildField("BOARD", "unknown");
                String rd = safeBuildField("DEVICE", "unknown");
                return hex(androidId + ":REAL:" + rb + ":" + rm + ":" + rd + ":" + pkg);
            }
            if (idx < 0 || idx >= PROFILES.length) idx = 0;
            String[] prof = PROFILES[idx];
            return hex(androidId + ":" + Long.toHexString(seed) + ":" + prof[1] + ":" + prof[0] + ":" + prof[2] + ":" + pkg);
        } catch (Throwable t) {
            return "0000000000000000000000000000000000000000000000000000000000000000";
        }
    }

    private static void setFirebaseId(Context ctx, long seed) {
        try {
            Class<?> fa = Class.forName("com.google.firebase.analytics.FirebaseAnalytics");
            Object inst = fa.getMethod("getInstance", Context.class).invoke(null, ctx);
            String id = ("AK" + hex(Long.toString(seed, 36))).toUpperCase();
            fa.getMethod("setUserId", String.class).invoke(inst, id.substring(0, 9));
        } catch (Throwable ignored) {}
    }

    private static String hex(String s) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            byte[] d = md.digest(s.getBytes("UTF-8"));
            StringBuilder sb = new StringBuilder(64);
            for (byte b : d) sb.append(Character.forDigit((b >> 4) & 0xF, 16))
                               .append(Character.forDigit(b & 0xF, 16));
            return sb.toString();
        } catch (Exception e) {
            return "0000000000000000000000000000000000000000000000000000000000000000";
        }
    }
}
