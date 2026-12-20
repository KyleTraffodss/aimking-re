package com.akfree;

import java.lang.reflect.Field;
import java.util.Random;

/**
 * Clock-aware, rack-complexity-adaptive Human AutoPlay & AutoQueue Pacing Governor (v22).
 *
 * Uses ONLY verified controls:
 *  - LOO/lI1I1I1.liI1lll11 (public static volatile boolean, bit 0 of nativeAutoQueueTick mask):
 *    verified master Enable AutoPlay gate (OoOOoOooo.liIllLL & libcrashlytics.so @ 0x25f464).
 *  - Verified GameManager turn clock (+0x680 mCurrentTurnDuration, +0x698 _playerGameTime.remaining),
 *    shot counter (+0x6b4 mCurrentShotId), and potted ball count (+0x598 _numberOfpottedBalls).
 *
 * Design guarantees:
 *  1. Never fights the user: if the user turns AutoPlay OFF natively, we leave it OFF.
 *  2. Analytical human pacing: pauses AutoPlay briefly (log-normal 1.0s-4.2s) on each turn/shot
 *     so shots reflect real table reading (longer on complex crowded racks & critical 8-ball shots,
 *     never robotic fixed intervals).
 *  3. Hard anti-timeout clutch safety: if remainingTurnSec <= 11.5s, applies ZERO pause; if
 *     remainingTurnSec drops <= 9.5s while paused, immediately releases AutoPlay so we NEVER
 *     run out of time or lose a winning rack to a timeout.
 */
public final class AutoPlayHumanizer {
    private static final double SAFE_THINK_FLOOR_SEC = 11.5;
    private static final double CLUTCH_RELEASE_SEC = 9.5;
    private static final long MAX_THINK_MS = 4500L;

    /** Abstraction over LOO/lI1I1I1.liI1lll11 so JVM unit tests verify exact gating deterministically. */
    public interface FlagGate {
        boolean readAutoPlayEnabled();
        void writeAutoPlayEnabled(boolean enabled);
    }

    private static volatile FlagGate testGate = null;
    private static final Random RNG = new Random();

    private static boolean fieldResolved = false;
    private static Field fAutoPlayMaster = null;

    // Runtime state machine
    private static boolean weHoldPause = false;
    private static boolean userWantedAutoPlay = true;
    private static boolean prevWasMyTurn = false;
    private static int prevShotId = -1;
    private static long resumeAtMs = 0L;
    private static double lastRemainingSec = 30.0;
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
        prevWasMyTurn = false;
        prevShotId = -1;
        resumeAtMs = 0L;
        lastRemainingSec = 30.0;
        lastStateTag = "IDLE";
    }

    private static boolean readMasterFlag() {
        FlagGate g = testGate;
        if (g != null) return g.readAutoPlayEnabled();
        ensureField();
        if (fAutoPlayMaster == null) return false;
        try {
            return fAutoPlayMaster.getBoolean(null);
        } catch (Throwable ignored) {
            return false;
        }
    }

    private static void writeMasterFlag(boolean on) {
        FlagGate g = testGate;
        if (g != null) {
            g.writeAutoPlayEnabled(on);
            return;
        }
        ensureField();
        if (fAutoPlayMaster == null) return;
        try {
            fAutoPlayMaster.setBoolean(null, on);
        } catch (Throwable ignored) {}
    }

    private static void ensureField() {
        if (fieldResolved) return;
        fieldResolved = true;
        try {
            Class<?> c = Class.forName("OO.lI1I1I1");
            Field f = c.getField("liI1lll11");
            f.setAccessible(true);
            fAutoPlayMaster = f;
        } catch (Throwable ignored) {
            fAutoPlayMaster = null;
        }
    }

    public static synchronized boolean isHoldingPause() {
        return weHoldPause;
    }

    public static synchronized String getStatusTag() {
        return lastStateTag;
    }

    /** Restores AutoPlay flag cleanly whenever match ends, resets, or feature is disabled. */
    public static synchronized void onMatchEnded() {
        if (weHoldPause) {
            if (userWantedAutoPlay) {
                writeMasterFlag(true);
            }
            weHoldPause = false;
        }
        prevWasMyTurn = false;
        prevShotId = -1;
        resumeAtMs = 0L;
        lastStateTag = "IDLE";
    }

    /**
     * Called during active match ticks (~50-250ms cadence) to orchestrate natural analytical
     * pauses while strictly guaranteeing we never time out.
     */
    public static synchronized void onMatchTick(
            long nowMs,
            boolean featureEnabled,
            boolean isMyTurn,
            int shotId,
            int pottedBalls,
            int oppTurns,
            double remainingTurnSec,
            int stealthHeat) {
        lastRemainingSec = remainingTurnSec;

        if (!featureEnabled) {
            if (weHoldPause) {
                if (userWantedAutoPlay) writeMasterFlag(true);
                weHoldPause = false;
            }
            lastStateTag = "OFF";
            return;
        }

        // Observe real user intent whenever WE are not holding a temporary think pause
        if (!weHoldPause) {
            boolean cur = readMasterFlag();
            userWantedAutoPlay = cur;
            if (!userWantedAutoPlay) {
                prevWasMyTurn = isMyTurn;
                prevShotId = shotId;
                lastStateTag = "MANUAL";
                return;
            }
        }

        // Not our turn: release any held pause so AutoPlay wakes cleanly on next turn
        if (!isMyTurn) {
            if (weHoldPause) {
                writeMasterFlag(true);
                weHoldPause = false;
            }
            prevWasMyTurn = false;
            prevShotId = shotId;
            lastStateTag = "OPP TURN";
            return;
        }

        // HARD CLUTCH ANTI-TIMEOUT SAFETY: if clock <= 9.5s, release AutoPlay IMMEDIATELY!
        if (remainingTurnSec <= CLUTCH_RELEASE_SEC) {
            if (weHoldPause) {
                writeMasterFlag(true);
                weHoldPause = false;
            }
            prevWasMyTurn = true;
            prevShotId = shotId;
            lastStateTag = "CLUTCH " + String.format("%.1fs", remainingTurnSec);
            return;
        }

        // Detect fresh turn start OR fresh shot inside our runout
        boolean newTurn = !prevWasMyTurn;
        boolean newShot = (prevWasMyTurn && shotId >= 0 && prevShotId >= 0 && shotId > prevShotId);
        prevWasMyTurn = true;
        prevShotId = shotId;

        if (newTurn || newShot) {
            boolean isBreak = (shotId == 0 && oppTurns == 0);
            long thinkMs = sampleHumanThinkMs(isBreak, newTurn, pottedBalls, remainingTurnSec, stealthHeat);
            if (thinkMs >= 350L) {
                resumeAtMs = nowMs + thinkMs;
                if (!weHoldPause) {
                    writeMasterFlag(false);
                    weHoldPause = true;
                }
                lastStateTag = "THINK " + String.format("%.1fs (%.0fs left)", thinkMs / 1000.0, remainingTurnSec);
                return;
            }
        }

        // Release pause once human analysis window finishes
        if (weHoldPause) {
            if (nowMs >= resumeAtMs) {
                writeMasterFlag(true);
                weHoldPause = false;
                lastStateTag = "AIMING (" + Math.round(remainingTurnSec) + "s)";
            } else {
                long remPause = resumeAtMs - nowMs;
                lastStateTag = "THINK " + String.format("%.1fs (%.0fs left)", remPause / 1000.0, remainingTurnSec);
            }
        } else {
            lastStateTag = "AIMING (" + Math.round(remainingTurnSec) + "s)";
        }
    }

    /**
     * Samples a realistic right-skewed log-normal human table-analysis duration (ms),
     * strictly clamped by remaining turn time so we ALWAYS retain >= 11.5s to aim & shoot.
     */
    public static long sampleHumanThinkMs(
            boolean isBreak,
            boolean isNewTurn,
            int pottedBalls,
            double remainingTurnSec,
            int stealthHeat) {
        if (Double.isNaN(remainingTurnSec) || remainingTurnSec <= SAFE_THINK_FLOOR_SEC) {
            return 0L;
        }

        double medianSec;
        if (isBreak) {
            medianSec = 1.45; // Break setup: brief natural check
        } else if (pottedBalls <= 4) {
            medianSec = isNewTurn ? 2.55 : 1.75; // Crowded early rack: longer analytical scan
        } else if (pottedBalls <= 10) {
            medianSec = isNewTurn ? 1.90 : 1.35; // Midgame flow
        } else {
            medianSec = isNewTurn ? 2.25 : 1.65; // Critical endgame / 8-ball care (anti-report!)
        }

        if (stealthHeat >= 50) {
            medianSec *= 1.18;
        }

        // Log-normal human reaction distribution (right-skewed, never uniform robot intervals)
        double g = RNG.nextGaussian();
        if (g < -1.8) g = -1.8;
        if (g > 2.0) g = 2.0;
        double sampledSec = medianSec * Math.exp(0.28 * g);

        // Hard safety clamp: use at most 42% of surplus above 11.5s reserve, capped at 4.5s
        double surplusSec = remainingTurnSec - SAFE_THINK_FLOOR_SEC;
        double maxSafeSec = Math.min(MAX_THINK_MS / 1000.0, surplusSec * 0.42);
        if (maxSafeSec < 0.35) return 0L;

        double clampedSec = Math.max(0.55, Math.min(maxSafeSec, sampledSec));
        return Math.round(clampedSec * 1000.0);
    }

    /**
     * Samples a natural human inter-match lobby breather (ms) between finishing a match and
     * tapping the next table in AutoQueue (3.2s-9.5s normal, 5.5s-13.5s after loss/high heat).
     */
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
