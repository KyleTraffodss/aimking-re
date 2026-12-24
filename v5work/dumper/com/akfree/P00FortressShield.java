package com.akfree;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileReader;
import java.lang.ref.WeakReference;
import java.lang.reflect.Field;
import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.security.MessageDigest;
import java.util.Collection;
import java.util.Map;
import java.util.concurrent.CountDownLatch;

/**
 * v24 Fortress Anti-Ban Shield running exclusively inside 8 Ball Pool's virtual process
 * (:platform.gameplugin.P00).
 *
 * Verified against 8 Ball Pool 56.36.3 (versionCode=4100) binaries & Android 16 (API 36):
 *  1. Early Process-Birth Initialization + Fast-Boot Watchdog (`onProcessInit` via `MemDumper.start()`):
 *     - Executes from `MainApp.<clinit>()` BEFORE 8BP's `Application.onCreate()` and login SDK
 *       read `Build.*`, `Settings.Secure.ANDROID_ID`, or GAID (`SystemUtils.deviceID()`).
 *     - Fast-polls every 100ms during the first 15s of `P00` boot to catch 8BP's guest `LoadedApk`
 *       ClassLoader (`ActivityThread.mPackages["com.miniclip.eightballpool"]`) BEFORE `Anybrain.init()`
 *       or `SystemUtils.init()` execute, then drops to a low-power 1.5s loop (active even when AutoQueue is OFF).
 *  2. Anybrain AI Biometrics Pre-Init Kill-Switch & Touch Mute (`com.miniclip.mcanybrain.Anybrain`):
 *     - Pre-init path: pre-marks `initialized = true`, `loadedLibrary = false`, `shouldRegisterTouches = false`,
 *       and releases `loadLibraryCountDown` so `libanybrainSDK.so` NEVER loads — stopping BOTH synthetic touch
 *       capture AND NDK `ASensorManager` Accelerometer/Gyroscope streaming to `deeep-storage.anybrain.gg`.
 *     - Post-init fallback: continuously enforces `shouldRegisterTouches(false)`.
 *     - Touches ZERO bytes of `libgame-*.so` or `libanybrainSDK.so`, keeping `libloader.so` (Arxan) checksums intact.
 *  3. Per-Slot P00 Device Identity Spoofer (Build.* + Android 8–16 ANDROID_ID + Miniclip GAID):
 *     - Spoofs ALL coherent `android.os.Build.*` fields (`MODEL`, `BRAND`, `MANUFACTURER`, `DEVICE`, `PRODUCT`,
 *       `BOARD`, `HARDWARE`, `ID`, `DISPLAY`, `BOOTLOADER`, `TAGS`, `TYPE`, `FINGERPRINT`) matched to the
 *       runtime `Build.VERSION.RELEASE` so `DeviceInfo.operatingSystemVersion()` never mismatches `FINGERPRINT`.
 *     - Wraps `Settings$Secure.sNameValueCache.mProviderHolder.mContentProvider` (`IContentProvider`) with a
 *       dynamic `Proxy` intercepting `GET_secure`/`android_id` (surviving Android 12–16 `mGenerationTracker`
 *       cache invalidations) + updates `mValues`, verified via honest `Settings.Secure.getString()` read-back.
 *     - Isolates `com.miniclip.charon.utils.SystemUtils.uniqueID` (Google Advertising ID / GAID) per Account
 *       Vault slot with a deterministic RFC-4122 UUIDv4 so new accounts are never linked by real phone GAID.
 */
public final class P00FortressShield {
    private static final String TARGET_PKG = "com.miniclip.eightballpool";
    private static final String ANYBRAIN_CLASS = "com.miniclip.mcanybrain.Anybrain";
    private static final String CHARON_SYSUTILS_CLASS = "com.miniclip.charon.utils.SystemUtils";

    private static volatile boolean processChecked = false;
    private static volatile boolean isGamePluginProcess = false;
    private static volatile boolean watchdogStarted = false;
    private static volatile long bootStartedMs = 0L;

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

    // Cached reflection handles for com.miniclip.charon.utils.SystemUtils (Miniclip GAID deviceID)
    private static volatile boolean charonLookupDone = false;
    private static volatile long lastCharonLookupMs = 0L;
    private static Class<?> charonClass = null;
    private static Field fCharonInit = null;
    private static Field fCharonUniqueId = null;
    private static volatile boolean gaidVerified = false;

    // Per-slot P00 identity state & live IContentProvider proxy target
    private static volatile int appliedIdentitySlot = -1;
    private static volatile String appliedIdentitySeed = "";
    private static volatile String activeFakeGaid = null;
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
        bootStartedMs = 0L;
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
        charonLookupDone = false;
        lastCharonLookupMs = 0L;
        charonClass = null;
        fCharonInit = null;
        fCharonUniqueId = null;
        gaidVerified = false;
        appliedIdentitySlot = -1;
        appliedIdentitySeed = "";
        activeFakeGaid = null;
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

    public static boolean isGaidVerified() {
        return gaidVerified;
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
     * Pure deterministic helper: derives a valid lowercase RFC-4122 UUIDv4 Google Advertising ID
     * (GAID) unique to a Vault slot's seed + model so `com.miniclip.charon.utils.SystemUtils.deviceID()`
     * never links a new account to the real phone's banned GAID.
     */
    public static String deriveSlotGaid(String seedHex, String model) {
        String s = (seedHex == null || seedHex.length() == 0) ? "1" : seedHex.trim();
        String m = (model == null || model.length() == 0) ? "unknown" : model.trim();
        String h = sha256Hex(s + ":p00_gaid_v24:" + m);
        // Set UUID version nibble = '4' and RFC-4122 variant nibble in {8,9,a,b}
        char varNib = "89ab".charAt(Character.digit(h.charAt(16), 16) & 3);
        return h.substring(0, 8) + "-"
                + h.substring(8, 12) + "-4"
                + h.substring(13, 16) + "-"
                + varNib + h.substring(17, 20) + "-"
                + h.substring(20, 32);
    }

    /** Maps Android Build.VERSION.RELEASE to a realistic matching AOSP Build.ID tag. */
    public static String buildIdForRelease(String release) {
        String r = (release == null) ? "" : release.trim();
        if (r.startsWith("16")) return "BP2A.250605.031";
        if (r.startsWith("15")) return "AP3A.241005.015";
        if (r.startsWith("14")) return "UP1A.231005.007";
        if (r.startsWith("13")) return "TP1A.220905.001";
        if (r.startsWith("12")) return "SP1A.210812.016";
        return "UP1A.231005.007";
    }

    private static String runtimeAndroidRelease() {
        try {
            Class<?> bv = Class.forName("android.os.Build$VERSION");
            Field f = bv.getDeclaredField("RELEASE");
            Object v = f.get(null);
            if (v instanceof String && ((String) v).trim().length() > 0) {
                return ((String) v).trim();
            }
        } catch (Throwable ignored) {}
        return "14";
    }

    /**
     * Pure helper: constructs a coherent Android Build.FINGERPRINT string matching the slot's
     * {brand, codename, model} tuple AND the exact runtime `Build.VERSION.RELEASE` so
     * `DeviceInfo.operatingSystemVersion()` never conflicts with `Build.FINGERPRINT`.
     */
    public static String buildCoherentFingerprint(String brand, String codename, String model) {
        return buildCoherentFingerprintForRelease(brand, codename, model, runtimeAndroidRelease());
    }

    public static String buildCoherentFingerprintForRelease(
            String brand, String codename, String model, String release) {
        String b = sanitizeToken(brand, "samsung");
        String d = sanitizeToken(codename, "a54x");
        String m = sanitizeToken(model, "SM-A546E");
        String rel = sanitizeToken(release, "14");
        String bid = buildIdForRelease(rel);
        return b + "/" + d + "/" + d + ":" + rel + "/" + bid + "/" + m + "XXU6B:user/release-keys";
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
        if (bootStartedMs == 0L) {
            bootStartedMs = now;
        }
        try {
            StealthConfig.reload(true, now);
            if (StealthConfig.p00IdentitySpoofEnabled) {
                applyP00IdentityIfNeeded(now);
            } else {
                activeFakeAndroidId = null;
                activeFakeGaid = null;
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
                            long nowLoop = System.currentTimeMillis();
                            boolean fastBootWindow = (nowLoop - bootStartedMs) < 15_000L
                                    && (!anybrainLookupDone || !charonLookupDone);
                            Thread.sleep(fastBootWindow ? 100L : 1500L);
                            onTick(System.currentTimeMillis(), fastBootWindow);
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
     * Lightweight periodic hook invoked from `AqTuner.tune()` and `P00FortressWatch`.
     * No-ops immediately outside `:platform.gameplugin.P00`.
     */
    public static void onTick(long nowMs, boolean inMatchOrFastBoot) {
        if (!isRunningInGamePluginProcess()) {
            return;
        }
        boolean fastBoot = bootStartedMs > 0L && (nowMs - bootStartedMs) < 15_000L
                && (!anybrainLookupDone || !charonLookupDone);
        long minInterval = fastBoot ? 90L : (inMatchOrFastBoot ? 750L : 1500L);
        if (lastTickMs != 0L && (nowMs - lastTickMs) < minInterval) {
            return;
        }
        lastTickMs = nowMs;

        // Sync live UI toggles / slot switches written by :lbcore immediately
        StealthConfig.reloadIfDiskChanged(nowMs);

        if (StealthConfig.p00IdentitySpoofEnabled) {
            applyP00IdentityIfNeeded(nowMs);
        } else {
            activeFakeAndroidId = null;
            activeFakeGaid = null;
            androidIdVerified = false;
            gaidVerified = false;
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
                long lookupCooldown = (bootStartedMs > 0L && (nowMs - bootStartedMs) < 15_000L) ? 80L : 1200L;
                if (!anybrainLookupDone && (nowMs - lastAnybrainLookupMs) >= lookupCooldown) {
                    lastAnybrainLookupMs = nowMs;
                    anybrainClass = resolveGuestClass(ANYBRAIN_CLASS);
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

    /**
     * Spoofs `com.miniclip.charon.utils.SystemUtils` (`initialized = true`, `uniqueID = fakeGaid`)
     * so `SystemUtils.deviceID()` returns our per-slot deterministic UUIDv4 GAID instead of fetching
     * the real phone's Google Advertising ID via `AdvertisingIdClient.getAdvertisingIdInfo()`.
     */
    public static synchronized boolean enforceCharonGaidSpoof(
            long nowMs, String fakeGaid, Class<?> overrideClassForTest) {
        if (fakeGaid == null || fakeGaid.length() == 0) {
            gaidVerified = false;
            return false;
        }
        try {
            Class<?> cls = overrideClassForTest;
            if (cls == null) {
                long lookupCooldown = (bootStartedMs > 0L && (nowMs - bootStartedMs) < 15_000L) ? 80L : 1200L;
                if (!charonLookupDone && (nowMs - lastCharonLookupMs) >= lookupCooldown) {
                    lastCharonLookupMs = nowMs;
                    charonClass = resolveGuestClass(CHARON_SYSUTILS_CLASS);
                    if (charonClass != null) {
                        charonLookupDone = true;
                        fCharonInit = findDeclaredField(charonClass, "initialized");
                        fCharonUniqueId = findDeclaredField(charonClass, "uniqueID");
                    }
                }
                cls = charonClass;
            } else if (cls != charonClass) {
                charonClass = cls;
                charonLookupDone = true;
                fCharonInit = findDeclaredField(cls, "initialized");
                fCharonUniqueId = findDeclaredField(cls, "uniqueID");
            }

            if (cls == null || fCharonUniqueId == null) {
                return false;
            }
            if (fCharonInit != null) {
                try { fCharonInit.setBoolean(null, true); } catch (Throwable ignored) {}
            }
            Object cur = fCharonUniqueId.get(null);
            if (!fakeGaid.equals(cur)) {
                fCharonUniqueId.set(null, fakeGaid);
            }
            gaidVerified = fakeGaid.equals(fCharonUniqueId.get(null));
            return gaidVerified;
        } catch (Throwable t) {
            StealthConfig.recordError("fortress.gaid", t);
            return false;
        }
    }

    private static void cacheAnybrainMembers(Class<?> cls) {
        fInitialized = findDeclaredField(cls, "initialized");
        fInitializing = findDeclaredField(cls, "initializing");
        fLoadedLibrary = findDeclaredField(cls, "loadedLibrary");
        fLoadLibraryCountDown = findDeclaredField(cls, "loadLibraryCountDown");
        fShouldRegisterTouches = findDeclaredField(cls, "shouldRegisterTouches");
        mShouldRegisterTouches = null;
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

    /**
     * Resolves an 8 Ball Pool guest class inside `:platform.gameplugin.P00` across ALL ClassLoader
     * registries (`ActivityThread.mPackages["com.miniclip.eightballpool"]`, `mAllApplications`,
     * `mActivities`, `currentApplication`, thread context, and self) so virtual sandbox isolation
     * in `mcore.jar` never hides 8BP's `PathClassLoader`.
     */
    private static Class<?> resolveGuestClass(String name) {
        // 1. Inspect ActivityThread's guest LoadedApk (mPackages), mAllApplications, and mActivities
        try {
            Class<?> atCls = Class.forName("android.app.ActivityThread");
            Object at = atCls.getMethod("currentActivityThread").invoke(null);
            if (at != null) {
                // 1a. mPackages -> LoadedApk("com.miniclip.eightballpool").getClassLoader()
                Field fPkgs = findDeclaredField(atCls, "mPackages");
                if (fPkgs != null) {
                    Object pkgsObj = fPkgs.get(at);
                    if (pkgsObj instanceof Map) {
                        Object ref = ((Map<?, ?>) pkgsObj).get(TARGET_PKG);
                        Class<?> found = tryLoadFromLoadedApkRef(ref, name);
                        if (found != null) return found;
                        for (Object entryRef : ((Map<?, ?>) pkgsObj).values()) {
                            found = tryLoadFromLoadedApkRef(entryRef, name);
                            if (found != null) return found;
                        }
                    }
                }
                // 1b. mAllApplications (covers guest Application instances alongside host MainApp)
                Field fApps = findDeclaredField(atCls, "mAllApplications");
                if (fApps != null) {
                    Object appsObj = fApps.get(at);
                    if (appsObj instanceof Collection) {
                        for (Object app : (Collection<?>) appsObj) {
                            if (app == null) continue;
                            Class<?> found = tryLoadClass(app.getClass().getClassLoader(), name);
                            if (found != null) return found;
                        }
                    }
                }
                // 1c. mActivities (live EightBallPoolBaseActivity's ClassLoader)
                Field fActs = findDeclaredField(atCls, "mActivities");
                if (fActs != null) {
                    Object actsObj = fActs.get(at);
                    if (actsObj instanceof Map) {
                        for (Object rec : ((Map<?, ?>) actsObj).values()) {
                            if (rec == null) continue;
                            Field fAct = findDeclaredField(rec.getClass(), "activity");
                            if (fAct != null) {
                                Object act = fAct.get(rec);
                                if (act != null) {
                                    Class<?> found = tryLoadClass(act.getClass().getClassLoader(), name);
                                    if (found != null) return found;
                                }
                            }
                        }
                    }
                }
            }
        } catch (Throwable ignored) {}

        // 2. Current Application ClassLoader
        try {
            Object app = getCurrentApplication();
            if (app != null) {
                Class<?> found = tryLoadClass(app.getClass().getClassLoader(), name);
                if (found != null) return found;
            }
        } catch (Throwable ignored) {}

        // 3. Thread context ClassLoader & self fallback
        Class<?> found = tryLoadClass(Thread.currentThread().getContextClassLoader(), name);
        if (found != null) return found;
        return tryLoadClass(P00FortressShield.class.getClassLoader(), name);
    }

    private static Class<?> tryLoadFromLoadedApkRef(Object ref, String className) {
        if (ref == null) return null;
        try {
            Object loadedApk = (ref instanceof WeakReference) ? ((WeakReference<?>) ref).get() : ref;
            if (loadedApk == null) return null;
            Method mGetCl = loadedApk.getClass().getMethod("getClassLoader");
            Object cl = mGetCl.invoke(loadedApk);
            if (cl instanceof ClassLoader) {
                return tryLoadClass((ClassLoader) cl, className);
            }
        } catch (Throwable ignored) {}
        return null;
    }

    private static Class<?> tryLoadClass(ClassLoader cl, String name) {
        if (cl == null) return null;
        try {
            return Class.forName(name, false, cl);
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

    /** Convenience overload preserved for external callers/tests. */
    public static synchronized void applyP00IdentityIfNeeded() {
        applyP00IdentityIfNeeded(System.currentTimeMillis());
    }

    /**
     * Reads active slot profile from `humanizer_vault.properties` and applies coherent `Build.*`
     * + Android 8–16 `Settings.Secure.ANDROID_ID` proxy/cache spoofing + Miniclip GAID isolation.
     */
    public static synchronized void applyP00IdentityIfNeeded(long nowMs) {
        File vf = new File(StealthConfig.getBaseDir(), "humanizer_vault.properties");
        if (!vf.exists()) {
            activeFakeAndroidId = null;
            activeFakeGaid = null;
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
            activeFakeGaid = null;
            androidIdVerified = false;
            gaidVerified = false;
            identityStatus = "REAL";
            return;
        }
        if (seed.length() == 0 || model.length() == 0) {
            identityStatus = "WAIT";
            return;
        }

        boolean sameSlot = (appliedIdentitySlot == activeSlot && seed.equals(appliedIdentitySeed));
        String fakeAndroidId = deriveSlotAndroidId(seed, model);
        String fakeGaid = deriveSlotGaid(seed, model);
        activeFakeGaid = fakeGaid;

        if (!sameSlot) {
            String rel = runtimeAndroidRelease();
            String bid = buildIdForRelease(rel);
            String fakeFp = buildCoherentFingerprintForRelease(brand, codename, model, rel);
            String mTok = sanitizeToken(model, "SM-A546E");
            setStaticStringField("android.os.Build", "MODEL", model);
            setStaticStringField("android.os.Build", "BRAND", brand);
            setStaticStringField("android.os.Build", "MANUFACTURER", brand);
            setStaticStringField("android.os.Build", "DEVICE", codename);
            setStaticStringField("android.os.Build", "PRODUCT", codename);
            setStaticStringField("android.os.Build", "BOARD", board);
            setStaticStringField("android.os.Build", "HARDWARE", board);
            setStaticStringField("android.os.Build", "ID", bid);
            setStaticStringField("android.os.Build", "DISPLAY", bid + "." + mTok + "XXU6B");
            setStaticStringField("android.os.Build", "BOOTLOADER", mTok + "XXU6B");
            setStaticStringField("android.os.Build", "TAGS", "release-keys");
            setStaticStringField("android.os.Build", "TYPE", "user");
            setStaticStringField("android.os.Build", "FINGERPRINT", fakeFp);
            appliedIdentitySlot = activeSlot;
            appliedIdentitySeed = seed;
            androidIdVerified = false;
            gaidVerified = false;
        }

        int aidState = androidIdVerified ? 2 : injectAndVerifySettingsSecureAndroidId(fakeAndroidId);
        if (aidState == 2) {
            androidIdVerified = true;
        }

        // Continuously keep Miniclip's Charon GAID isolated per slot (re-asserts if SystemUtils$2 finished late)
        enforceCharonGaidSpoof(nowMs, fakeGaid, null);

        if (androidIdVerified && gaidVerified) {
            identityStatus = "A" + activeSlot + "+AID+GAID";
        } else if (androidIdVerified) {
            identityStatus = "A" + activeSlot + "+AID";
        } else if (gaidVerified) {
            identityStatus = "A" + activeSlot + "+GAID";
        } else if (aidState == 1) {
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
            return "a1b2c3d4e5f607189a0b1c2d3e4f5a6b";
        }
    }
}
