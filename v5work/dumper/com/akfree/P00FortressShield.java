package com.akfree;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.lang.ref.WeakReference;
import java.lang.reflect.Field;
import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.Collection;
import java.util.Iterator;
import java.util.List;
import java.util.Map;
import java.util.Random;
import java.util.concurrent.CountDownLatch;

/**
 * v24 Fortress Anti-Ban Shield running exclusively inside 8 Ball Pool's virtual process
 * (:platform.gameplugin.P00).
 *
 * Verified against 8 Ball Pool 56.36.3 (versionCode=4100) binaries & OPPO CPH2637 Android 16 (API 36):
 *  1. Early Process-Birth Initialization + 100ms Fast-Boot Watchdog (`onProcessInit` via `MemDumper.start()`):
 *     - Executes from `MainApp.<clinit>()` BEFORE 8BP's `Application.onCreate()` and login SDK read
 *       `Build.*`, `Settings.Secure.ANDROID_ID`, or GAID (`SystemUtils`, `cocojava`, `MCGoliathWrapper`).
 *     - Fast-polls every 100ms during the first 15s of `P00` boot across 8BP's guest `LoadedApk`
 *       ClassLoader (`ActivityThread.mPackages["com.miniclip.eightballpool"]`), then drops to a
 *       low-power 1.5s loop (remains active even when AutoQueue is OFF).
 *  2. Anybrain AI Biometrics Pre-Init Kill-Switch & Touch Mute (`com.miniclip.mcanybrain.Anybrain`):
 *     - Pre-init path: pre-marks `initialized = true`, `loadedLibrary = false`, `shouldRegisterTouches = false`,
 *       and releases `loadLibraryCountDown` so `libanybrainSDK.so` NEVER loads — stopping BOTH synthetic
 *       touch capture AND NDK `ASensorManager` Accelerometer/Gyroscope streaming to `deeep-storage.anybrain.gg`.
 *     - Post-init fallback: continuously enforces `shouldRegisterTouches(false)`.
 *  3. Digital.ai / Arxan Java Overlay-Detector Shield (`8BP 56.36.3 / versionCode=4100, classes14.dex`):
 *     - Neutralizes `hfa4g2.lMWC27.mSAxU1` (`sent_overlay_event = true`, `registered = true`) and strips any
 *       registered `mSAxU1` listener from `hfa4g2.s8JwB5.eG2Tj5$gfLgM9.INSTANCE.motionEventsCallbackList` so
 *       Android's `MotionEvent.FLAG_WINDOW_IS_PARTIALLY_OBSCURED` (caused by AimKing's floating overlay)
 *       NEVER fires `miPwr7.nGxDk4()` into native `libloader.so`.
 *     - Touches ZERO bytes of `libgame-*.so`, `libanybrainSDK.so`, or `libloader.so` (Arxan checksums 100% intact).
 *  4. Full Per-Slot P00 Device Identity Spoofer (Build.* + Android 8–16 ANDROID_ID + 3-Channel GAID + Goliath):
 *     - Spoofs ALL coherent `android.os.Build.*` fields matched to runtime `Build.VERSION.RELEASE`.
 *     - Primes `Settings$Secure.sNameValueCache.mProviderHolder.mContentProvider` via public `"default_input_method"`
 *       lookup (never caching real `android_id`!), wraps `mContentProvider` under `mLock` with a dynamic
 *       `IContentProvider` `Proxy`, updates `mValues` + clears `mGenerationTrackers`/`mGenerationTracker`,
 *       and verifies via honest `Settings.Secure.getString()` read-back.
 *     - Isolates ALL 3 verified GAID channels in 8BP `56.36.3` (`com.miniclip.charon.utils.SystemUtils`,
 *       `com.miniclip.nativeJNI.cocojava`, `com.miniclip.mcgoliath.MCGoliathWrapper`) plus per-slot
 *       `MCGoliathWrapper.goliathFile` cache isolation.
 */
public final class P00FortressShield {
    private static final String TARGET_PKG = "com.miniclip.eightballpool";
    private static final String ANYBRAIN_CLASS = "com.miniclip.mcanybrain.Anybrain";
    private static final String CHARON_SYSUTILS_CLASS = "com.miniclip.charon.utils.SystemUtils";
    private static final String COCOJAVA_CLASS = "com.miniclip.nativeJNI.cocojava";
    private static final String GOLIATH_CLASS = "com.miniclip.mcgoliath.MCGoliathWrapper";

    // Build-specific obfuscated Arxan Java overlay detector (verified on 8BP 56.36.3 / versionCode=4100, classes14.dex)
    private static final String ARXAN_OVERLAY_CLASS_56363 = "hfa4g2.lMWC27.mSAxU1";
    private static final String ARXAN_MOTION_HOLDER_56363 = "hfa4g2.s8JwB5.eG2Tj5$gfLgM9";

    // Exact 16 coherent real-world {model, board, codename, brand} tuples matching Humanizer.PROFILES
    // Used to auto-bootstrap humanizer_vault.properties on cold boot immediately after Clear Data!
    private static final String[][] BOOTSTRAP_PROFILES = {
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

    private static final String[] BUILD_FIELD_NAMES = {
        "MODEL", "BRAND", "MANUFACTURER", "DEVICE", "PRODUCT",
        "BOARD", "HARDWARE", "ID", "DISPLAY", "BOOTLOADER",
        "TAGS", "TYPE", "FINGERPRINT"
    };
    private static volatile boolean realBuildSaved = false;
    private static final String[] savedRealBuildValues = new String[BUILD_FIELD_NAMES.length];

    // Original physical identifiers captured before the first spoof so REAL restores do not retain fake IDs.
    private static volatile boolean charonRealSaved = false;
    private static String savedCharonUniqueId = null;
    private static Boolean savedCharonInitialized = null;
    private static volatile boolean cocoRealSaved = false;
    private static String savedCocoGaid = null;
    private static volatile boolean goliathRealSaved = false;
    private static String savedGoliathGaid = null;
    private static Boolean savedGoliathLimitAd = null;
    private static String savedGoliathFile = null;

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

    // Cached reflection handles for Digital.ai / Arxan overlay detector (8BP 56.36.3)
    private static volatile boolean arxanOverlayLookupDone = false;
    private static volatile long lastArxanOverlayLookupMs = 0L;
    private static Class<?> arxanOverlayClass = null;
    private static Field fArxanSentOverlay = null;
    private static Field fArxanRegistered = null;
    private static Class<?> arxanMotionHolderClass = null;
    private static volatile String arxanOverlayStatus = "WAIT";

    // Cached reflection handles for ALL 3 Miniclip GAID channels (SystemUtils, cocojava, MCGoliathWrapper)
    private static volatile boolean charonLookupDone = false;
    private static volatile long lastCharonLookupMs = 0L;
    private static Class<?> charonClass = null;
    private static Field fCharonInit = null;
    private static Field fCharonUniqueId = null;
    private static volatile boolean charonGaidVerified = false;

    private static volatile boolean cocoLookupDone = false;
    private static volatile long lastCocoLookupMs = 0L;
    private static Class<?> cocoClass = null;
    private static Field fCocoAdvId = null;
    private static volatile boolean cocoGaidVerified = false;

    private static volatile boolean goliathLookupDone = false;
    private static volatile long lastGoliathLookupMs = 0L;
    private static Class<?> goliathClass = null;
    private static Field fGoliathInstance = null;
    private static Field fGoliathAdvId = null;
    private static Field fGoliathLimitAd = null;
    private static Field fGoliathFile = null;
    private static volatile boolean goliathGaidVerified = false;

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
        realBuildSaved = false;
        for (int i = 0; i < savedRealBuildValues.length; i++) savedRealBuildValues[i] = null;
        charonRealSaved = false;
        savedCharonUniqueId = null;
        savedCharonInitialized = null;
        cocoRealSaved = false;
        savedCocoGaid = null;
        goliathRealSaved = false;
        savedGoliathGaid = null;
        savedGoliathLimitAd = null;
        savedGoliathFile = null;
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
        arxanOverlayLookupDone = false;
        lastArxanOverlayLookupMs = 0L;
        arxanOverlayClass = null;
        fArxanSentOverlay = null;
        fArxanRegistered = null;
        arxanMotionHolderClass = null;
        arxanOverlayStatus = "WAIT";
        charonLookupDone = false;
        lastCharonLookupMs = 0L;
        charonClass = null;
        fCharonInit = null;
        fCharonUniqueId = null;
        charonGaidVerified = false;
        cocoLookupDone = false;
        lastCocoLookupMs = 0L;
        cocoClass = null;
        fCocoAdvId = null;
        cocoGaidVerified = false;
        goliathLookupDone = false;
        lastGoliathLookupMs = 0L;
        goliathClass = null;
        fGoliathInstance = null;
        fGoliathAdvId = null;
        fGoliathLimitAd = null;
        fGoliathFile = null;
        goliathGaidVerified = false;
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

    public static String getArxanOverlayStatus() {
        return arxanOverlayStatus;
    }

    public static String getIdentityStatus() {
        return identityStatus;
    }

    public static boolean isGaidVerified() {
        return charonGaidVerified || cocoGaidVerified || goliathGaidVerified;
    }

    public static int getVerifiedGaidChannelCount() {
        return (charonGaidVerified ? 1 : 0) + (cocoGaidVerified ? 1 : 0) + (goliathGaidVerified ? 1 : 0);
    }

    public static String getCompactHudTag() {
        return "AB:" + anybrainStatus + " | OV:" + arxanOverlayStatus + " | ID:" + identityStatus;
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
     * (GAID) unique to a Vault slot's seed + model for all 3 Miniclip GAID channels.
     */
    public static String deriveSlotGaid(String seedHex, String model) {
        String s = (seedHex == null || seedHex.length() == 0) ? "1" : seedHex.trim();
        String m = (model == null || model.length() == 0) ? "unknown" : model.trim();
        String h = sha256Hex(s + ":p00_gaid_v24:" + m);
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
     * {brand, codename, model} tuple AND the exact runtime `Build.VERSION.RELEASE`.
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
     * Matches any `call` overload where `"GET_secure"` is immediately followed by `"android_id"`.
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

    private static boolean isInFastBootWindow(long nowMs) {
        return bootStartedMs > 0L
                && (nowMs - bootStartedMs) < 15_000L
                && (!anybrainLookupDone || !arxanOverlayLookupDone || !charonLookupDone
                        || !cocoLookupDone || !goliathLookupDone);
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
                restoreRealBuildIfSaved();
                activeFakeAndroidId = null;
                activeFakeGaid = null;
                identityStatus = "OFF";
            }
            if (StealthConfig.anybrainShieldEnabled) {
                enforceAnybrainShield(now, null);
                enforceArxanOverlayShield(now, null, null);
            } else {
                anybrainStatus = "OFF";
                arxanOverlayStatus = "OFF";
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
                            boolean fastBoot = isInFastBootWindow(nowLoop);
                            Thread.sleep(fastBoot ? 100L : 1500L);
                            onTick(System.currentTimeMillis(), fastBoot);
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
        boolean fastBoot = isInFastBootWindow(nowMs);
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
            restoreRealBuildIfSaved();
            appliedIdentitySlot = -1;
            appliedIdentitySeed = "";
            activeFakeAndroidId = null;
            activeFakeGaid = null;
            androidIdVerified = false;
            charonGaidVerified = false;
            cocoGaidVerified = false;
            goliathGaidVerified = false;
            identityStatus = "OFF";
        }

        if (StealthConfig.anybrainShieldEnabled) {
            enforceAnybrainShield(nowMs, null);
            enforceArxanOverlayShield(nowMs, null, null);
        } else {
            anybrainStatus = "OFF";
            arxanOverlayStatus = "OFF";
        }

        if (shouldPublishTelemetry(StealthConfig.anybrainShieldEnabled, StealthConfig.p00IdentitySpoofEnabled)) {
            StealthConfig.recordFortressStatus(anybrainStatus, identityStatus, arxanOverlayStatus);
        }
    }

    /**
     * Prevents secondary helper processes (e.g. `:platform.gameplugin.P01` or WebView child processes
     * that never load 8BP's classes) from overwriting the main 8BP process's `BLOCKED`/`SAFE`
     * telemetry on disk with `WAIT`.
     */
    public static boolean shouldPublishTelemetry(boolean abEnabled, boolean idEnabled) {
        boolean hasGuestTargets = anybrainLookupDone || arxanOverlayLookupDone
                || charonLookupDone || cocoLookupDone || goliathLookupDone;
        if (hasGuestTargets) {
            return true;
        }
        // Always publish explicit OFF states or initial empty-disk status
        if (!abEnabled && !idEnabled) {
            return true;
        }
        String diskAb = StealthConfig.fortressAnybrainStatus;
        String diskOv = StealthConfig.fortressOverlayStatus;
        if ("BLOCKED".equals(diskAb) || "MUTED".equals(diskAb) || "SAFE".equals(diskOv)) {
            return false;
        }
        return diskAb == null || diskAb.length() == 0;
    }

    /**
     * Neutralizes Digital.ai / Arxan's Java overlay detector (`hfa4g2.lMWC27.mSAxU1` + `eG2Tj5` in
     * 8BP `56.36.3` `classes14.dex`):
     *  - Sets `mSAxU1.sent_overlay_event = true` and `mSAxU1.registered = true` so `miPwr7.nGxDk4()`
     *    never fires when `MotionEvent.FLAG_WINDOW_IS_PARTIALLY_OBSCURED` (2) is present.
     *  - Removes any already-registered `mSAxU1` callback from `eG2Tj5$gfLgM9.INSTANCE.motionEventsCallbackList`.
     * Gracefully no-ops if future 8BP builds rename the obfuscated classes.
     */
    public static synchronized boolean enforceArxanOverlayShield(
            long nowMs, Class<?> overrideOverlayCls, Class<?> overrideMotionHolderCls) {
        try {
            Class<?> ovCls = overrideOverlayCls;
            Class<?> mhCls = overrideMotionHolderCls;
            if (ovCls == null) {
                long cooldown = (bootStartedMs > 0L && (nowMs - bootStartedMs) < 15_000L) ? 80L : 1500L;
                if (!arxanOverlayLookupDone && (nowMs - lastArxanOverlayLookupMs) >= cooldown) {
                    lastArxanOverlayLookupMs = nowMs;
                    arxanOverlayClass = resolveGuestClass(ARXAN_OVERLAY_CLASS_56363);
                    arxanMotionHolderClass = resolveGuestClass(ARXAN_MOTION_HOLDER_56363);
                    if (arxanOverlayClass != null) {
                        arxanOverlayLookupDone = true;
                        fArxanSentOverlay = findDeclaredField(arxanOverlayClass, "sent_overlay_event");
                        fArxanRegistered = findDeclaredField(arxanOverlayClass, "registered");
                    }
                }
                ovCls = arxanOverlayClass;
                mhCls = arxanMotionHolderClass;
            } else {
                if (ovCls != arxanOverlayClass) {
                    arxanOverlayClass = ovCls;
                    arxanOverlayLookupDone = true;
                    fArxanSentOverlay = findDeclaredField(ovCls, "sent_overlay_event");
                    fArxanRegistered = findDeclaredField(ovCls, "registered");
                }
                if (mhCls != null) {
                    arxanMotionHolderClass = mhCls;
                }
            }

            if (ovCls == null) {
                arxanOverlayStatus = "WAIT";
                return false;
            }

            boolean ok = false;
            if (fArxanSentOverlay != null) {
                fArxanSentOverlay.setBoolean(null, true);
                ok = true;
            }
            if (fArxanRegistered != null) {
                fArxanRegistered.setBoolean(null, true);
                ok = true;
            }

            // Also strip any already-registered mSAxU1 listener from eG2Tj5.motionEventsCallbackList
            if (mhCls != null) {
                try {
                    Field fInst = findDeclaredField(mhCls, "INSTANCE");
                    Object hub = (fInst != null) ? fInst.get(null) : null;
                    if (hub != null) {
                        Field fList = findDeclaredField(hub.getClass(), "motionEventsCallbackList");
                        Object listObj = (fList != null) ? fList.get(hub) : null;
                        if (listObj instanceof List) {
                            List<?> list = (List<?>) listObj;
                            synchronized (list) {
                                Iterator<?> it = list.iterator();
                                while (it.hasNext()) {
                                    Object cb = it.next();
                                    if (cb != null) {
                                        String cn = cb.getClass().getName();
                                        if (cn.contains("mSAxU1") || cn.startsWith(ovCls.getName())) {
                                            it.remove();
                                        }
                                    }
                                }
                            }
                        }
                    }
                } catch (Throwable ignored) {}
            }

            if (ok) {
                arxanOverlayStatus = "SAFE";
                return true;
            }
        } catch (Throwable t) {
            StealthConfig.recordError("fortress.ov", t);
        }
        return false;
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
     * GAID Channel 1: Spoofs `com.miniclip.charon.utils.SystemUtils` (`initialized = true`, `uniqueID = fakeGaid`).
     */
    public static synchronized boolean enforceCharonGaidSpoof(
            long nowMs, String fakeGaid, Class<?> overrideClassForTest) {
        if (fakeGaid == null || fakeGaid.length() == 0) {
            charonGaidVerified = false;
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
            snapshotCharonRealIdentity();
            if (fCharonInit != null) {
                try { fCharonInit.setBoolean(null, true); } catch (Throwable ignored) {}
            }
            Object cur = fCharonUniqueId.get(null);
            if (!fakeGaid.equals(cur)) {
                fCharonUniqueId.set(null, fakeGaid);
            }
            charonGaidVerified = fakeGaid.equals(fCharonUniqueId.get(null));
            return charonGaidVerified;
        } catch (Throwable t) {
            StealthConfig.recordError("fortress.gaid", t);
            return false;
        }
    }

    /**
     * GAID Channel 2: Spoofs `com.miniclip.nativeJNI.cocojava.mAdvertisingID` (core JNI bridge into `libgame-*.so`).
     */
    public static synchronized boolean enforceCocojavaGaidSpoof(
            long nowMs, String fakeGaid, Class<?> overrideClassForTest) {
        if (fakeGaid == null || fakeGaid.length() == 0) {
            cocoGaidVerified = false;
            return false;
        }
        try {
            Class<?> cls = overrideClassForTest;
            if (cls == null) {
                long lookupCooldown = (bootStartedMs > 0L && (nowMs - bootStartedMs) < 15_000L) ? 80L : 1200L;
                if (!cocoLookupDone && (nowMs - lastCocoLookupMs) >= lookupCooldown) {
                    lastCocoLookupMs = nowMs;
                    cocoClass = resolveGuestClass(COCOJAVA_CLASS);
                    if (cocoClass != null) {
                        cocoLookupDone = true;
                        fCocoAdvId = findDeclaredField(cocoClass, "mAdvertisingID");
                    }
                }
                cls = cocoClass;
            } else if (cls != cocoClass) {
                cocoClass = cls;
                cocoLookupDone = true;
                fCocoAdvId = findDeclaredField(cls, "mAdvertisingID");
            }

            if (cls == null || fCocoAdvId == null) {
                return false;
            }
            snapshotCocoRealIdentity();
            Object cur = fCocoAdvId.get(null);
            if (!fakeGaid.equals(cur)) {
                fCocoAdvId.set(null, fakeGaid);
            }
            cocoGaidVerified = fakeGaid.equals(fCocoAdvId.get(null));
            return cocoGaidVerified;
        } catch (Throwable t) {
            StealthConfig.recordError("fortress.coco", t);
            return false;
        }
    }

    /**
     * GAID Channel 3 + Cache Isolation: Spoofs `com.miniclip.mcgoliath.MCGoliathWrapper` singleton's
     * `advertisingID`, sets `isLimitAdTrackingEnabled = false`, and isolates `goliathFile` per Vault slot.
     */
    public static synchronized boolean enforceGoliathSpoof(
            long nowMs, String fakeGaid, int activeSlot, Class<?> overrideClassForTest) {
        if (fakeGaid == null || fakeGaid.length() == 0) {
            goliathGaidVerified = false;
            return false;
        }
        try {
            Class<?> cls = overrideClassForTest;
            if (cls == null) {
                long lookupCooldown = (bootStartedMs > 0L && (nowMs - bootStartedMs) < 15_000L) ? 80L : 1200L;
                if (!goliathLookupDone && (nowMs - lastGoliathLookupMs) >= lookupCooldown) {
                    lastGoliathLookupMs = nowMs;
                    goliathClass = resolveGuestClass(GOLIATH_CLASS);
                    if (goliathClass != null) {
                        goliathLookupDone = true;
                        fGoliathInstance = findDeclaredField(goliathClass, "instance");
                        fGoliathAdvId = findDeclaredField(goliathClass, "advertisingID");
                        fGoliathLimitAd = findDeclaredField(goliathClass, "isLimitAdTrackingEnabled");
                        fGoliathFile = findDeclaredField(goliathClass, "goliathFile");
                    }
                }
                cls = goliathClass;
            } else if (cls != goliathClass) {
                goliathClass = cls;
                goliathLookupDone = true;
                fGoliathInstance = findDeclaredField(cls, "instance");
                fGoliathAdvId = findDeclaredField(cls, "advertisingID");
                fGoliathLimitAd = findDeclaredField(cls, "isLimitAdTrackingEnabled");
                fGoliathFile = findDeclaredField(cls, "goliathFile");
            }

            if (cls == null || fGoliathInstance == null || fGoliathAdvId == null) {
                return false;
            }
            snapshotGoliathRealIdentity();
            Object inst = fGoliathInstance.get(null);
            if (inst == null || !goliathRealSaved || savedGoliathGaid == null) {
                return false;
            }
            if (fGoliathFile != null && activeSlot >= 1 && activeSlot <= 3) {
                String slotFile = "mcgoliath_info_s" + activeSlot + ".goliath";
                if (!slotFile.equals(fGoliathFile.get(null))) {
                    fGoliathFile.set(null, slotFile);
                }
            }
            if (!fakeGaid.equals(fGoliathAdvId.get(inst))) {
                fGoliathAdvId.set(inst, fakeGaid);
            }
            if (fGoliathLimitAd != null) {
                try { fGoliathLimitAd.setBoolean(inst, false); } catch (Throwable ignored) {}
            }
            goliathGaidVerified = fakeGaid.equals(fGoliathAdvId.get(inst));
            return goliathGaidVerified;
        } catch (Throwable t) {
            StealthConfig.recordError("fortress.gol", t);
            return false;
        }
    }

    private static void snapshotCharonRealIdentity() {
        if (charonRealSaved || fCharonUniqueId == null) return;
        try {
            Object cur = fCharonUniqueId.get(null);
            savedCharonUniqueId = (cur instanceof String) ? (String) cur : null;
        } catch (Throwable ignored) {}
        if (fCharonInit != null) {
            try { savedCharonInitialized = fCharonInit.getBoolean(null); } catch (Throwable ignored) {}
        }
        charonRealSaved = true;
    }

    private static void snapshotCocoRealIdentity() {
        if (cocoRealSaved || fCocoAdvId == null) return;
        try {
            Object cur = fCocoAdvId.get(null);
            savedCocoGaid = (cur instanceof String) ? (String) cur : null;
        } catch (Throwable ignored) {}
        cocoRealSaved = true;
    }

    private static void snapshotGoliathRealIdentity() {
        if (goliathRealSaved || fGoliathInstance == null || fGoliathAdvId == null) return;
        try {
            Object inst = fGoliathInstance.get(null);
            if (inst == null) return;
            Object cur = fGoliathAdvId.get(inst);
            if (!(cur instanceof String)) return;
            savedGoliathGaid = (String) cur;
            if (fGoliathLimitAd != null) {
                savedGoliathLimitAd = fGoliathLimitAd.getBoolean(inst);
            }
        } catch (Throwable ignored) {}
        if (fGoliathFile != null) {
            try {
                Object cur = fGoliathFile.get(null);
                savedGoliathFile = (cur instanceof String) ? (String) cur : null;
            } catch (Throwable ignored) {}
        }
        goliathRealSaved = true;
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
     * `mActivities`, `currentApplication`, thread context, and self).
     */
    private static Class<?> resolveGuestClass(String name) {
        try {
            Class<?> atCls = Class.forName("android.app.ActivityThread");
            Object at = atCls.getMethod("currentActivityThread").invoke(null);
            if (at != null) {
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

        try {
            Object app = getCurrentApplication();
            if (app != null) {
                Class<?> found = tryLoadClass(app.getClass().getClassLoader(), name);
                if (found != null) return found;
            }
        } catch (Throwable ignored) {}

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

    private static String readSettingsSecureKey(Object cr, String key) {
        if (cr == null) return null;
        try {
            Class<?> sec = Class.forName("android.provider.Settings$Secure");
            Class<?> crCls = Class.forName("android.content.ContentResolver");
            Method mGet = sec.getMethod("getString", crCls, String.class);
            Object v = mGet.invoke(null, cr, key);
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
     * + Android 8–16 `Settings.Secure.ANDROID_ID` proxy/cache spoofing + 3-channel GAID isolation.
     */
    public static synchronized void applyP00IdentityIfNeeded(long nowMs) {
        File vf = new File(StealthConfig.getBaseDir(), "humanizer_vault.properties");
        if (!vf.exists()) {
            bootstrapVaultIfMissing(vf);
        }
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
            restoreRealBuildIfSaved();
            appliedIdentitySlot = activeSlot;
            appliedIdentitySeed = "REAL";
            activeFakeAndroidId = null;
            activeFakeGaid = null;
            androidIdVerified = false;
            charonGaidVerified = false;
            cocoGaidVerified = false;
            goliathGaidVerified = false;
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
            snapshotRealBuildOnce();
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
            charonGaidVerified = false;
            cocoGaidVerified = false;
            goliathGaidVerified = false;
        }

        int aidState = androidIdVerified ? 2 : injectAndVerifySettingsSecureAndroidId(fakeAndroidId);
        if (aidState == 2) {
            androidIdVerified = true;
        }

        // Continuously keep ALL 3 Miniclip GAID channels + Goliath cache isolated per slot
        enforceCharonGaidSpoof(nowMs, fakeGaid, null);
        enforceCocojavaGaidSpoof(nowMs, fakeGaid, null);
        enforceGoliathSpoof(nowMs, fakeGaid, activeSlot, null);

        int gCount = getVerifiedGaidChannelCount();
        String gTag = (gCount > 0) ? ("+" + gCount + "GAID") : "";
        if (androidIdVerified) {
            identityStatus = "A" + activeSlot + "+AID" + gTag;
        } else if (gCount > 0) {
            identityStatus = "A" + activeSlot + gTag;
        } else if (aidState == 1) {
            identityStatus = "A" + activeSlot + "+BOOT";
        } else {
            identityStatus = "A" + activeSlot + "+BUILD";
        }
    }

    private static void bootstrapVaultIfMissing(File vf) {
        // 1. Ask Humanizer (in classes.dex) to initialize its standard 3-slot vault if loaded
        try {
            Class<?> humCls = Class.forName("com.akfree.Humanizer");
            Class<?> ctxCls = Class.forName("android.content.Context");
            humCls.getMethod("getCurrentSummary", ctxCls).invoke(null, new Object[] { null });
            if (vf.exists()) return;
        } catch (Throwable ignored) {}

        // 2. Standalone atomic fallback: create coherent Slot 1 immediately so post-Clear-Data cold boot never leaks real IDs
        FileOutputStream o = null;
        try {
            File parent = vf.getParentFile();
            if (parent != null && !parent.exists()) parent.mkdirs();
            long s = new SecureRandom().nextLong();
            if (s == 0L) s = 1L;
            int idx = new Random(s).nextInt(BOOTSTRAP_PROFILES.length);
            String[] p = BOOTSTRAP_PROFILES[idx];
            StringBuilder sb = new StringBuilder(256);
            sb.append("# AimKing v24 Auto-Bootstrapped Coherent Device Vault\n");
            sb.append("activeSlot=1\n");
            sb.append("slot1_seed=").append(Long.toHexString(s)).append('\n');
            sb.append("slot1_profile=").append(idx).append('\n');
            sb.append("slot1_model=").append(p[0]).append('\n');
            sb.append("slot1_board=").append(p[1]).append('\n');
            sb.append("slot1_codename=").append(p[2]).append('\n');
            sb.append("slot1_brand=").append(p[3]).append('\n');
            sb.append("updated_ms=").append(System.currentTimeMillis()).append('\n');
            File tmp = new File(parent, vf.getName() + ".tmp");
            o = new FileOutputStream(tmp, false);
            o.write(sb.toString().getBytes("UTF-8"));
            o.flush();
            o.close();
            o = null;
            if (!tmp.renameTo(vf)) {
                o = new FileOutputStream(vf, false);
                o.write(sb.toString().getBytes("UTF-8"));
                o.flush();
                o.close();
                o = null;
                tmp.delete();
            }
        } catch (Throwable t) {
            StealthConfig.recordError("fortress.boot", t);
        } finally {
            try { if (o != null) o.close(); } catch (Throwable ignored) {}
        }
    }

    private static void snapshotRealBuildOnce() {
        if (realBuildSaved) return;
        try {
            Class<?> c = Class.forName("android.os.Build");
            for (int i = 0; i < BUILD_FIELD_NAMES.length; i++) {
                try {
                    Field f = c.getDeclaredField(BUILD_FIELD_NAMES[i]);
                    f.setAccessible(true);
                    Object v = f.get(null);
                    savedRealBuildValues[i] = (v instanceof String) ? (String) v : null;
                } catch (Throwable ignored) {}
            }
            realBuildSaved = true;
        } catch (Throwable ignored) {}
    }

    private static void restoreRealBuildIfSaved() {
        // REAL must also clear spoofed provider/cache values, not just Build.* fields.
        activeFakeAndroidId = null;
        activeFakeGaid = null;
        clearInjectedSettingsSecureAndroidId();

        if (realBuildSaved) {
            for (int i = 0; i < BUILD_FIELD_NAMES.length; i++) {
                if (savedRealBuildValues[i] != null) {
                    setStaticStringField("android.os.Build", BUILD_FIELD_NAMES[i], savedRealBuildValues[i]);
                }
            }
        }
        if (charonRealSaved) {
            try { fCharonUniqueId.set(null, savedCharonUniqueId); } catch (Throwable ignored) {}
            if (fCharonInit != null && savedCharonInitialized != null) {
                try { fCharonInit.setBoolean(null, savedCharonInitialized.booleanValue()); } catch (Throwable ignored) {}
            }
        }
        if (cocoRealSaved) {
            try { fCocoAdvId.set(null, savedCocoGaid); } catch (Throwable ignored) {}
        }
        if (goliathRealSaved && savedGoliathGaid != null) {
            try {
                Object inst = (fGoliathInstance != null) ? fGoliathInstance.get(null) : null;
                if (inst != null) {
                    fGoliathAdvId.set(inst, savedGoliathGaid);
                    if (fGoliathLimitAd != null && savedGoliathLimitAd != null) {
                        fGoliathLimitAd.setBoolean(inst, savedGoliathLimitAd.booleanValue());
                    }
                }
            } catch (Throwable ignored) {}
            if (fGoliathFile != null) {
                try { fGoliathFile.set(null, savedGoliathFile); } catch (Throwable ignored) {}
            }
        } else if (fGoliathFile != null) {
            try { fGoliathFile.set(null, "mcgoliath_info.goliath"); } catch (Throwable ignored) {}
        }
        androidIdVerified = false;
        charonGaidVerified = false;
        cocoGaidVerified = false;
        goliathGaidVerified = false;
    }

    private static void clearInjectedSettingsSecureAndroidId() {
        try {
            Class<?> sec = Class.forName("android.provider.Settings$Secure");
            Field fCache = findDeclaredField(sec, "sNameValueCache");
            if (fCache != null) {
                clearSettingsSecureAndroidIdCache(fCache.get(null));
            }
        } catch (Throwable ignored) {}
    }

    @SuppressWarnings("unchecked")
    private static boolean clearSettingsSecureAndroidIdCache(Object cache) {
        if (cache == null) return false;
        boolean removed = false;
        try {
            Field fValues = findDeclaredField(cache.getClass(), "mValues");
            if (fValues != null) {
                Object mapObj = fValues.get(cache);
                if (mapObj instanceof Map) {
                    synchronized (cache) {
                        removed = ((Map<Object, Object>) mapObj).remove("android_id") != null;
                    }
                }
            }
            if (evictAndroidIdGenerationTrackers(cache)) {
                removed = true;
            }
        } catch (Throwable ignored) {}
        return removed;
    }

    /**
     * Evicts `"android_id"` from the API 34+ `mGenerationTrackers` map and destroys the
     * removed tracker; also clears the API 31-33 singular `mGenerationTracker` object.
     */
    private static boolean evictAndroidIdGenerationTrackers(Object cache) {
        if (cache == null) return false;
        boolean removed = false;
        try {
            Field fGenMap = findDeclaredField(cache.getClass(), "mGenerationTrackers");
            if (fGenMap != null) {
                Object genObj = fGenMap.get(cache);
                if (genObj instanceof Map) {
                    synchronized (cache) {
                        Object old = ((Map<?, ?>) genObj).remove("android_id");
                        if (old != null) {
                            destroyGenerationTracker(old);
                            removed = true;
                        }
                    }
                }
            }
            Field fGen = findDeclaredField(cache.getClass(), "mGenerationTracker");
            if (fGen != null) {
                synchronized (cache) {
                    Object old = fGen.get(cache);
                    if (old != null) {
                        destroyGenerationTracker(old);
                        fGen.set(cache, null);
                        removed = true;
                    }
                }
            }
        } catch (Throwable ignored) {}
        return removed;
    }

    private static void destroyGenerationTracker(Object tracker) {
        if (tracker == null) return;
        try {
            Method m = tracker.getClass().getMethod("destroy");
            m.setAccessible(true);
            m.invoke(tracker);
        } catch (Throwable ignored) {}
    }

    /** JVM regression hook: verifies the same cache-clearing logic without Android framework stubs. */
    public static boolean clearSettingsSecureAndroidIdCacheForTest(Object cache) {
        return clearSettingsSecureAndroidIdCache(cache);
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
     * Android 8–16 verified `Settings.Secure.ANDROID_ID` hook (field names & hiddenapi flags verified
     * directly against OPPO CPH2637 Android 16 / API 36 `/system/framework/framework.jar`):
     *  - Primes `mProviderHolder.mContentProvider` via public `getString(cr, "default_input_method")`
     *    so `mContentProvider` (UNSUPPORTED) is populated WITHOUT caching the real `android_id` in `mValues`!
     *  - Installs dynamic `IContentProvider` `Proxy` under `mProviderHolder.mLock`.
     *  - Updates `mValues` and evicts `"android_id"` from `mGenerationTrackers` (API 35-36) / `mGenerationTracker`.
     *  - Performs honest read-back via `Settings.Secure.getString(cr, "android_id")`.
     */
    @SuppressWarnings("unchecked")
    private static int injectAndVerifySettingsSecureAndroidId(String fakeAndroidId) {
        activeFakeAndroidId = fakeAndroidId;
        Object cr = getCurrentContentResolver();
        try {
            // Prime mContentProvider via public API on a harmless key so real android_id is NEVER cached!
            if (cr != null && !providerProxyInstalled) {
                readSettingsSecureKey(cr, "default_input_method");
            }

            Class<?> sec = Class.forName("android.provider.Settings$Secure");
            Field fCache = findDeclaredField(sec, "sNameValueCache");
            if (fCache == null) return cr == null ? 1 : 0;
            Object cache = fCache.get(null);
            if (cache == null) return cr == null ? 1 : 0;

            // Layer 1: Wrap mProviderHolder.mContentProvider (both UNSUPPORTED on API 36!)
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
                                Object lockObj = holder;
                                Field fLock = findDeclaredField(holder.getClass(), "mLock");
                                if (fLock != null) {
                                    Object ml = fLock.get(holder);
                                    if (ml != null) lockObj = ml;
                                }
                                synchronized (lockObj) {
                                    fProvider.set(holder, proxy);
                                }
                                providerProxyInstalled = true;
                            }
                        }
                    }
                }
            }

            // Layer 2: Update mValues & evict stale generation tracker entry (if accessible via HiddenApiBypass)
            Field fValues = findDeclaredField(cache.getClass(), "mValues");
            if (fValues != null) {
                Object mapObj = fValues.get(cache);
                if (mapObj instanceof Map) {
                    synchronized (cache) {
                        ((Map<Object, Object>) mapObj).put("android_id", fakeAndroidId);
                    }
                }
            }
            evictAndroidIdGenerationTrackers(cache);

            // Layer 3: Honest read-back check once ContentResolver is attached
            if (cr == null) {
                return 1;
            }
            String observed = readSettingsSecureKey(cr, "android_id");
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
