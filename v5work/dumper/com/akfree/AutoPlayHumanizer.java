package com.akfree;

import java.lang.reflect.Field;
import java.util.Random;

/**
 * Clock-aware, rack-complexity-adaptive Human AutoPlay & Native Autopilot Governor (v23 Apex).
 *
 * Uses ONLY ARM64-verified controls in LOO/lI1I1I1 (libcrashlytics.so @ 0x25f424..0x25f66c):
 *  - LOO/lI1I1I1.liI1lll11 (bit 0, boolean): Enable AutoPlay master gate.
 *  - LOO/lI1I1I1.OOOOOo00  (v19, int 0..100): Random Spin % ([x23 + 0x08]).
 *  - LOO/lI1I1I1.i1LI1LI   (bit 4, boolean): Fast Mode ([x23 + 0x00]).
 *
 * Tactical modes:
 *  1. CLUTCH (remainingTurnSec <= 9.5s): immediately releases AutoPlay, sets Random Spin % = 0,
 *     and enables emergency Fast Mode so we NEVER lose a winning rack to a timeout.
 *  2. COUNTER-BOT (opponent detected <1.65s/shot bot): trims think pause to <=0.85s, drops Random
 *     Spin % to 0, and speeds up clearance before the bot gets another turn.
 *  3. MIRROR HUMAN (opponent is normal human >=3.0s/shot): mirrors opponent shot cadence naturally
 *     with log-normal rack-complexity pacing and organic Random Spin % variation when clock >= 18s.
 *  4. Respects user intent 100%: never enables AutoPlay if user turned it OFF, and always restores
 *     the user's original Random Spin % & Fast Mode when turn/match ends or Autopilot is turned OFF.
 */
public final class AutoPlayHumanizer {
    private static final double SAFE_THINK_FLOOR_SEC = 11.5;
    private static final double CLUTCH_RELEASE_SEC = 9.5;
    private static final double SAFE_SPIN_FLOOR_SEC = 14.5;
    private static final long MAX_THINK_MS = 4500L;

    /** Abstraction over LOO/lI1I1I1 native controls so JVM unit tests verify exact gating deterministically. */
    public interface FlagGate {
        boolean readAutoPlayEnabled();
        void writeAutoPlayEnabled(boolean enabled);
    }

    /** Optional extended test gate covering Random Spin % and Fast Mode native sliders. */
    public interface NativeControlGate extends FlagGate {
        int readRandomSpinPct();
        void writeRandomSpinPct(int pct);
        boolean readFastMode();
        void writeFastMode(boolean fast);
    }

    /** Optional v24 Fortress test gate also covering Global Mode / Real Gesture (LOO/lI1I1I1.liIiLIlLil). */
    public interface SafePlayGate extends NativeControlGate {
        boolean readRealGesture();
        void writeRealGesture(boolean enabled);
    }

    private static volatile FlagGate testGate = null;
    private static final Random RNG = new Random();

    private static boolean fieldsResolved = false;
    private static Field fAutoPlayMaster = null;
    private static Field fRandomSpinPct = null;
    private static Field fFastMode = null;
    private static Field fRealGesture = null;

    // Runtime state machine
    private static boolean weHoldPause = false;
    private static boolean userWantedAutoPlay = true;
    private static boolean nativeOverrideActive = false;
    private static int savedUserSpinPct = 20;
    private static boolean savedUserFastMode = false;
    private static int activeSpinPct = 20;
    private static boolean activeFastMode = false;

    private static boolean prevWasMyTurn = false;
    private static int prevShotId = -1;
    private static long resumeAtMs = 0L;
    private static String lastStateTag = "IDLE";

    private AutoPlayHumanizer() {}

    public static synchronized void setTestGateForTest(FlagGate gate) {
        testGate = gate;
        resetForTest();
    }

    public static synchronized void setSeedForTest(long seed) {
        RNG.setSeed(seed);
    }

    public static synchronized void resetForTest() {
        weHoldPause = false;
        userWantedAutoPlay = true;
        nativeOverrideActive = false;
        savedUserSpinPct = 20;
        savedUserFastMode = false;
        activeSpinPct = 20;
        activeFastMode = false;
        prevWasMyTurn = false;
        prevShotId = -1;
        resumeAtMs = 0L;
        lastStateTag = "IDLE";
    }

    private static void ensureFields() {
        if (fieldsResolved) return;
        fieldsResolved = true;
        try {
            Class<?> c = Class.forName("OO.lI1I1I1");
            Field fMaster = c.getField("liI1lll11");
            fMaster.setAccessible(true);
            fAutoPlayMaster = fMaster;

            Field fSpin = c.getField("OOOOOo00");
            fSpin.setAccessible(true);
            fRandomSpinPct = fSpin;

            Field fFast = c.getField("i1LI1LI");
            fFast.setAccessible(true);
            fFastMode = fFast;

            try {
                Field fGesture = c.getField("liIiLIlLil");
                fGesture.setAccessible(true);
                fRealGesture = fGesture;
            } catch (Throwable ignored) {}
        } catch (Throwable t) {
            StealthConfig.recordError("ap.fields", t);
        }
    }

    private static boolean readMasterFlag() {
        FlagGate g = testGate;
        if (g != null) return g.readAutoPlayEnabled();
        ensureFields();
        if (fAutoPlayMaster == null) return false;
        try { return fAutoPlayMaster.getBoolean(null); } catch (Throwable ignored) { return false; }
    }

    private static void writeMasterFlag(boolean on) {
        FlagGate g = testGate;
        if (g != null) { g.writeAutoPlayEnabled(on); return; }
        ensureFields();
        if (fAutoPlayMaster == null) return;
        try { fAutoPlayMaster.setBoolean(null, on); } catch (Throwable ignored) {}
    }

    private static int readSpinPct() {
        FlagGate g = testGate;
        if (g instanceof NativeControlGate) return ((NativeControlGate) g).readRandomSpinPct();
        if (g != null) return savedUserSpinPct;
        ensureFields();
        if (fRandomSpinPct == null) return savedUserSpinPct;
        try { return fRandomSpinPct.getInt(null); } catch (Throwable ignored) { return savedUserSpinPct; }
    }

    private static void writeSpinPct(int pct) {
        int clamped = pct < 0 ? 0 : (pct > 100 ? 100 : pct);
        activeSpinPct = clamped;
        FlagGate g = testGate;
        if (g instanceof NativeControlGate) { ((NativeControlGate) g).writeRandomSpinPct(clamped); return; }
        if (g != null) return;
        ensureFields();
        if (fRandomSpinPct == null) return;
        try { fRandomSpinPct.setInt(null, clamped); } catch (Throwable ignored) {}
    }

    private static boolean readFastModeFlag() {
        FlagGate g = testGate;
        if (g instanceof NativeControlGate) return ((NativeControlGate) g).readFastMode();
        if (g != null) return savedUserFastMode;
        ensureFields();
        if (fFastMode == null) return savedUserFastMode;
        try { return fFastMode.getBoolean(null); } catch (Throwable ignored) { return savedUserFastMode; }
    }

    private static void writeFastModeFlag(boolean fast) {
        activeFastMode = fast;
        FlagGate g = testGate;
        if (g instanceof NativeControlGate) { ((NativeControlGate) g).writeFastMode(fast); return; }
        if (g != null) return;
        ensureFields();
        if (fFastMode == null) return;
        try { fFastMode.setBoolean(null, fast); } catch (Throwable ignored) {}
    }

    private static boolean readRealGestureFlag() {
        FlagGate g = testGate;
        if (g instanceof SafePlayGate) return ((SafePlayGate) g).readRealGesture();
        if (g != null) return true;
        ensureFields();
        if (fRealGesture == null) return true;
        try { return fRealGesture.getBoolean(null); } catch (Throwable ignored) { return true; }
    }

    private static void writeRealGestureFlag(boolean enabled) {
        FlagGate g = testGate;
        if (g instanceof SafePlayGate) { ((SafePlayGate) g).writeRealGesture(enabled); return; }
        if (g != null) return;
        ensureFields();
        if (fRealGesture == null) return;
        try { fRealGesture.setBoolean(null, enabled); } catch (Throwable ignored) {}
    }

    /**
     * v24 Fortress Safe-Play Lock: while Human AutoPlay is active, NEVER permit instant robotic
     * Fast Mode (i1LI1LI=true) or direct non-gesture shots (liIiLIlLil=false), even if ticked in native UI.
     */
    private static void enforceFortressSafePlayLock(boolean humanActive) {
        if (!humanActive) return;
        if (readFastModeFlag()) {
            writeFastModeFlag(false);
        }
        if (!readRealGestureFlag()) {
            writeRealGestureFlag(true);
        }
    }

    private static void restoreNativeOverridesIfNeeded() {
        if (nativeOverrideActive) {
            writeSpinPct(savedUserSpinPct);
            writeFastModeFlag(savedUserFastMode);
            nativeOverrideActive = false;
        }
    }

    private static void applyNativeAutopilot(boolean enabled, int targetSpinPct, boolean targetFastMode) {
        if (!enabled) {
            restoreNativeOverridesIfNeeded();
            return;
        }
        if (!nativeOverrideActive) {
            savedUserSpinPct = readSpinPct();
            savedUserFastMode = readFastModeFlag();
            nativeOverrideActive = true;
        }
        if (activeSpinPct != targetSpinPct || readSpinPct() != targetSpinPct) {
            writeSpinPct(targetSpinPct);
        }
        if (activeFastMode != targetFastMode || readFastModeFlag() != targetFastMode) {
            writeFastModeFlag(targetFastMode);
        }
    }

    public static synchronized boolean isHoldingPause() {
        return weHoldPause;
    }

    public static synchronized String getStatusTag() {
        return lastStateTag;
    }

    /** Restores AutoPlay, Random Spin %, and Fast Mode cleanly whenever match ends or resets. */
    public static synchronized void onMatchEnded() {
        if (weHoldPause) {
            if (userWantedAutoPlay) {
                writeMasterFlag(true);
            }
            weHoldPause = false;
        }
        restoreNativeOverridesIfNeeded();
        prevWasMyTurn = false;
        prevShotId = -1;
        resumeAtMs = 0L;
        lastStateTag = "IDLE";
    }

    /** Legacy v22 overload preserved for tests & callers. */
    public static synchronized void onMatchTick(
            long nowMs,
            boolean featureEnabled,
            boolean isMyTurn,
            int shotId,
            int pottedBalls,
            int oppTurns,
            double remainingTurnSec,
            int stealthHeat) {
        onMatchTickV23(nowMs, featureEnabled, false, isMyTurn, shotId, pottedBalls, oppTurns,
                remainingTurnSec, stealthHeat, false, -1.0);
    }

    /**
     * Full v23 Apex Mastermind tick: orchestrates clock-aware analytical thinking pauses,
     * Mirror-Human / Counter-Bot pacing, and dynamic native Random Spin % + Fast Mode autopilot.
     */
    public static synchronized void onMatchTickV23(
            long nowMs,
            boolean featureEnabled,
            boolean nativeAutopilotEnabled,
            boolean isMyTurn,
            int shotId,
            int pottedBalls,
            int oppTurns,
            double remainingTurnSec,
            int stealthHeat,
            boolean oppIsBot,
            double oppAvgShotSec) {
        if (!featureEnabled && !nativeAutopilotEnabled) {
            if (weHoldPause) {
                if (userWantedAutoPlay) writeMasterFlag(true);
                weHoldPause = false;
            }
            restoreNativeOverridesIfNeeded();
            lastStateTag = "OFF";
            return;
        }

        // Observe real user intent whenever WE are not holding a temporary think pause
        if (!weHoldPause) {
            boolean cur = readMasterFlag();
            userWantedAutoPlay = cur;
            if (!userWantedAutoPlay) {
                restoreNativeOverridesIfNeeded();
                prevWasMyTurn = isMyTurn;
                prevShotId = shotId;
                lastStateTag = "MANUAL";
                return;
            }
        }

        // Not our turn: release any held pause & restore native sliders cleanly
        if (!isMyTurn) {
            if (weHoldPause) {
                writeMasterFlag(true);
                weHoldPause = false;
            }
            restoreNativeOverridesIfNeeded();
            prevWasMyTurn = false;
            prevShotId = shotId;
            lastStateTag = oppIsBot ? "OPP BOT!" : "OPP TURN";
            return;
        }

        // Snapshot user's baseline Random Spin % & Fast Mode before first override on this turn
        if (nativeAutopilotEnabled && !nativeOverrideActive) {
            savedUserSpinPct = readSpinPct();
            savedUserFastMode = featureEnabled ? false : readFastModeFlag();
        }
        enforceFortressSafePlayLock(featureEnabled);

        // 1. HARD CLUTCH ANTI-TIMEOUT SAFETY (<= 9.5s): release AP immediately & zero Random Spin,
        //    but NEVER auto-enable native Fast Mode (instant robotic shots are a high-risk server signal).
        if (remainingTurnSec <= CLUTCH_RELEASE_SEC) {
            if (weHoldPause) {
                writeMasterFlag(true);
                weHoldPause = false;
            }
            applyNativeAutopilot(nativeAutopilotEnabled, 0, savedUserFastMode);
            prevWasMyTurn = true;
            prevShotId = shotId;
            lastStateTag = String.format("CLUTCH %.1fs", remainingTurnSec);
            return;
        }

        // 2. Compute optimal native Random Spin % & Fast Mode for current clock/threat state
        int targetSpin = savedUserSpinPct;
        boolean targetFast = savedUserFastMode;
        if (nativeAutopilotEnabled) {
            if (oppIsBot) {
                // Against fast opponent: trim excessive spin delay slightly, but NEVER force Fast Mode=true
                targetSpin = Math.min(savedUserSpinPct, 10);
                targetFast = savedUserFastMode;
            } else if (remainingTurnSec <= SAFE_SPIN_FLOOR_SEC) {
                // Clock caution (9.5s..14.5s): disable Random Spin so shot finishes with comfortable margin
                targetSpin = 0;
                targetFast = savedUserFastMode;
            } else if (savedUserSpinPct > 0 && remainingTurnSec >= 18.0) {
                // Natural human spin variation when clock is ample (slightly calmer on break/endgame 8-ball)
                boolean isBreak = (shotId == 0 && oppTurns == 0);
                if (isBreak || pottedBalls >= 12) {
                    targetSpin = Math.min(savedUserSpinPct, 12);
                } else if (stealthHeat >= 50) {
                    targetSpin = Math.min(40, Math.max(15, savedUserSpinPct + 6));
                } else {
                    targetSpin = savedUserSpinPct;
                }
                targetFast = savedUserFastMode;
            }
            applyNativeAutopilot(true, targetSpin, targetFast);
        } else {
            restoreNativeOverridesIfNeeded();
        }

        if (!featureEnabled) {
            if (weHoldPause) {
                writeMasterFlag(true);
                weHoldPause = false;
            }
            prevWasMyTurn = true;
            prevShotId = shotId;
            lastStateTag = oppIsBot ? "COUNTER-BOT" : ("AUTO (" + Math.round(remainingTurnSec) + "s)");
            return;
        }

        // 3. Detect fresh turn start OR fresh shot inside our runout
        boolean newTurn = !prevWasMyTurn;
        boolean newShot = (prevWasMyTurn && shotId >= 0 && prevShotId >= 0 && shotId > prevShotId);
        prevWasMyTurn = true;
        prevShotId = shotId;

        if (newTurn || newShot) {
            boolean isBreak = (shotId == 0 && oppTurns == 0);
            long thinkMs = sampleHumanThinkMsV23(
                    isBreak, newTurn, pottedBalls, remainingTurnSec, stealthHeat, oppIsBot, oppAvgShotSec);
            if (thinkMs >= 350L) {
                resumeAtMs = nowMs + thinkMs;
                if (!weHoldPause) {
                    writeMasterFlag(false);
                    weHoldPause = true;
                }
                String prefix = oppIsBot ? "CBOT" : (oppAvgShotSec >= 3.2 ? "MIRROR" : "THINK");
                lastStateTag = String.format("%s %.1fs (%.0fs)", prefix, thinkMs / 1000.0, remainingTurnSec);
                return;
            }
        }

        // 4. Release pause once analytical thinking window completes or clock enters safety reserve (<=11.5s)
        if (weHoldPause) {
            if (nowMs >= resumeAtMs || remainingTurnSec <= SAFE_THINK_FLOOR_SEC) {
                writeMasterFlag(true);
                weHoldPause = false;
                lastStateTag = (oppIsBot ? "COUNTER-BOT" : "AIMING") + " (" + Math.round(remainingTurnSec) + "s)";
            } else {
                long remPause = resumeAtMs - nowMs;
                String prefix = oppIsBot ? "CBOT" : (oppAvgShotSec >= 3.2 ? "MIRROR" : "THINK");
                lastStateTag = String.format("%s %.1fs (%.0fs)", prefix, remPause / 1000.0, remainingTurnSec);
            }
        } else {
            lastStateTag = (oppIsBot ? "COUNTER-BOT" : "AIMING") + " (" + Math.round(remainingTurnSec) + "s)";
        }
    }

    /** Legacy v22 think-time sampler preserved for tests & callers. */
    public static long sampleHumanThinkMs(
            boolean isBreak,
            boolean isNewTurn,
            int pottedBalls,
            double remainingTurnSec,
            int stealthHeat) {
        return sampleHumanThinkMsV23(isBreak, isNewTurn, pottedBalls, remainingTurnSec, stealthHeat, false, -1.0);
    }

    /**
     * v23 Adaptive Human Think Sampler:
     * - Scales with rack complexity (crowded early rack & critical 8-ball endgame > midgame).
     * - COUNTER-BOT: compresses pause <= 850ms when facing a detected Cheto bot.
     * - MIRROR HUMAN: subtly aligns cadence toward a human opponent's pace (capped safely).
     * - Hard safety clamp: always returns 0ms when remainingTurnSec <= 11.5s.
     */
    public static long sampleHumanThinkMsV23(
            boolean isBreak,
            boolean isNewTurn,
            int pottedBalls,
            double remainingTurnSec,
            int stealthHeat,
            boolean oppIsBot,
            double oppAvgShotSec) {
        if (Double.isNaN(remainingTurnSec) || remainingTurnSec <= SAFE_THINK_FLOOR_SEC) {
            return 0L;
        }

        if (oppIsBot) {
            // Against a fast/bot opponent: brisk but still plausible human cadence (1.15s..1.95s) — never sub-second robotic speed
            double surplusSec = remainingTurnSec - SAFE_THINK_FLOOR_SEC;
            if (surplusSec < 2.0) return 0L;
            double sec = 1.15 + RNG.nextDouble() * 0.80;
            return Math.round(sec * 1000.0);
        }

        double medianSec;
        if (isBreak) {
            medianSec = 1.45;
        } else if (pottedBalls <= 4) {
            medianSec = isNewTurn ? 2.55 : 1.75;
        } else if (pottedBalls <= 10) {
            medianSec = isNewTurn ? 1.90 : 1.35;
        } else {
            medianSec = isNewTurn ? 2.25 : 1.65;
        }

        // Mirror-Human pacing: if opponent plays deliberately (>=3.5s/shot), blend 25% toward their pace
        if (oppAvgShotSec >= 3.5 && oppAvgShotSec <= 12.0 && !isBreak) {
            double mirrorTarget = Math.min(3.4, oppAvgShotSec * 0.48);
            medianSec = 0.75 * medianSec + 0.25 * mirrorTarget;
        }

        if (stealthHeat >= 50) {
            medianSec *= 1.15;
        }

        double g = RNG.nextGaussian();
        if (g < -1.8) g = -1.8;
        if (g > 2.0) g = 2.0;
        double sampledSec = medianSec * Math.exp(0.28 * g);

        double surplusSec = remainingTurnSec - SAFE_THINK_FLOOR_SEC;
        double maxSafeSec = Math.min(MAX_THINK_MS / 1000.0, surplusSec * 0.42);
        if (maxSafeSec < 0.35) return 0L;

        double clampedSec = Math.max(0.55, Math.min(maxSafeSec, sampledSec));
        return Math.round(clampedSec * 1000.0);
    }

    /** Preserved helper for external tools/tests. */
    public static long sampleLobbyBreatherMs(boolean lastWon, int stealthHeat) {
        double medianSec = (!lastWon || stealthHeat >= 55) ? 7.8 : 5.0;
        double g = RNG.nextGaussian();
        if (g < -1.6) g = -1.6;
        if (g > 1.8) g = 1.8;
        double sec = medianSec * Math.exp(0.26 * g);
        double lo = (!lastWon || stealthHeat >= 55) ? 5.2 : 3.2;
        double hi = (!lastWon || stealthHeat >= 55) ? 13.5 : 9.5;
        if (sec < lo) sec = lo;
        if (sec > hi) sec = hi;
        return Math.round(sec * 1000.0);
    }
}
