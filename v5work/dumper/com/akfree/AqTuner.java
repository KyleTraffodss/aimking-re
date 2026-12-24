package com.akfree;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.util.Random;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Adaptive AutoQueue tuner (v20 Smart Brain + Stealth Pro):
 *  - Integrates SmartAutoQueueBrain (23-table 8-Ball / 9-table 9-Ball Bayesian Break-Cycle +
 *    UCB1/EV bandit + dynamic Fractional-Kelly bankroll sizing) with GameMemoryProbe (verified
 *    GameManager +0x740/+0x744 turn counters for exact break & denial detection).
 *  - Detects losses IMMEDIATELY upon returning to the lobby via GameMemoryProbe (eliminating the
 *    1-match-late loss bug where the next match started before break parity updated).
 *  - Fixes native JSON command semantics verified via ARM64 disassembly (0x2294f8 & 0x230864): sets
 *    tables8BallMask=(1<<tier), tableSelection=1 (Random Tables), maximumTable8Ball=0, lowerSteps8BallMin/Max=0.
 *  - Enforces Session Limit Break, Daily Match Cap, Daily Profit Cap, Bankroll Stop-Loss,
 *    Anti-Streak Cooling, Tilt & Walk-Away, and Cheater-Hour Shield via "enabled":false.
 *  - Never mutates out[3] or out[14] (preserving native 20ms AutoPlay / 50ms lobby tick cadence).
 */
public final class AqTuner {
    private static final Random R = new Random();
    private static final int NUM_TIERS = 6;        // legacy safe-mode table count
    private static final int SAFE_MASK_8BALL = 63; // bits 0..5
    private static final int ULTRA_SAFE_MASK = 7;  // bits 0..2 (100, 200, 1K)
    private static final int SAFE_MASK_9BALL = 15; // bits 0..3

    private static final double EMA_ALPHA = 0.25;
    private static final double QUARANTINE_THRESH = 0.35;
    private static final long LOBBY_LOSS_GRACE_MS = 1200L;

    private static final long TABLE_VETO_COOLDOWN_MS = 30_000L;
    private static final Pattern PAT_8BALL_MASK = Pattern.compile("(\"tables8BallMask\"\\s*:\\s*)(\\d+)");
    private static final Pattern PAT_9BALL_MASK = Pattern.compile("(\"tables9BallMask\"\\s*:\\s*)(\\d+)");
    private static final Pattern PAT_MAX_8BALL = Pattern.compile("(\"maximumTable8Ball\"\\s*:\\s*)(\\d+)");
    private static final Pattern PAT_COIN_TGT = Pattern.compile("(\"coinTargetMillions\"\\s*:\\s*)(\\d+)");
    private static final Pattern PAT_TBL_SEL = Pattern.compile("(\"tableSelection\"\\s*:\\s*)(\\d+)");
    private static final Pattern PAT_ENABLED = Pattern.compile("(\"enabled\"\\s*:\\s*)(true|false)");
    private static final Pattern PAT_GAME_TYPE = Pattern.compile("\"gameType\"\\s*:\\s*(\\d+)");
    private static final Pattern PAT_COIN_PCT = Pattern.compile("\"coinPercentage\"\\s*:\\s*(\\d+)");
    private static final Pattern PAT_LOW_MIN = Pattern.compile("(\"lowerSteps8BallMin\"\\s*:\\s*)(\\d+)");
    private static final Pattern PAT_LOW_MAX = Pattern.compile("(\"lowerSteps8BallMax\"\\s*:\\s*)(\\d+)");

    private static boolean loaded = false;
    private static int loadedSlot = 1;
    private static int matchesPlayed = 0;
    private static int winStreak = 0;
    private static int lossStreak = 0;
    private static int lastTier = -1;
    private static int prevTier = -1;
    private static final double[] emaWin = new double[] {0.55, 0.55, 0.55, 0.55, 0.55, 0.55};
    private static final double[] emaCheat = new double[] {0.05, 0.05, 0.05, 0.05, 0.05, 0.05};
    private static final int[] quarantineUntil = new int[] {0, 0, 0, 0, 0, 0};

    // Pin target tier across rapid ~50ms lobby ticks so the table carousel never flickers
    private static int pinnedTier = -1;
    private static int pinnedMode = SmartAutoQueueBrain.MODE_PROBE;
    private static int pinnedGameType = SmartAutoQueueBrain.GAME_8BALL;
    private static int pinnedMask = 0;
    private static long pinnedAtMs = 0L;

    // Zero-alloc O(1) memoization for tuneAt() across repeated ~50ms polls with identical JSON & state
    private static String memoRawCfg = null;
    private static String memoOutCfg = null;
    private static boolean memoPaused = false;
    private static boolean memoHotHour = false;
    private static boolean memoForceSafe = false;
    private static boolean memoBigMode = false;
    private static boolean memoSmartOn = false;
    private static boolean memoBreakTrick = false;
    private static boolean memoBurnCheap = false;
    private static int memoRiskPct = 0;
    private static boolean memoWrGov = false;
    private static boolean memoWarmup = false;
    private static boolean memoHumanAp = false;
    private static boolean memoLobbyBreather = false;
    private static int memoTier = -2;

    // Tracks emitted JSON changes so effectiveConfigVersion(baseVer) busts libcrashlytics.so @ 0x2298e0
    // cache ONLY when AqTuner actually changes target table or enabled state (zero re-parse on steady ticks)
    private static String lastEmittedCfg = null;
    private static long emittedCfgEpoch = 0L;

    // v22 natural inter-match human lobby breather timer (3.2s-13.5s)
    private static long humanLobbyUntilMs = 0L;

    // Live match & coin-balance state machine
    private static double lastKnownCoin = -1.0;
    private static int currentGameType = SmartAutoQueueBrain.GAME_8BALL;
    private static boolean inMatch = false;
    private static long matchStartMs = 0L;
    private static long lobbyLockAtMs = 0L;
    private static boolean activeSlowQueue = false;
    private static int activeMatchGameType = SmartAutoQueueBrain.GAME_8BALL;
    private static int activeMatchTier = -1;
    private static long activeMatchFee = 0L;
    private static int activeMatchMode = SmartAutoQueueBrain.MODE_PROBE;
    private static int activeMatchLatchedBreak = GameMemoryProbe.BREAK_UNKNOWN;

    // Delayed-payout reconciliation guard after lobby-return loss detection
    private static long lastLobbyLossAtMs = 0L;
    private static long lastLobbyLossFee = 0L;
    private static int lastLobbyLossTier = -1;
    private static int lastLobbyLossGameType = SmartAutoQueueBrain.GAME_8BALL;

    private static volatile boolean cachedBigMode = false;
    private static volatile long lastModeCheckMs = 0L;

    private AqTuner() {}

    /** Allows unit tests to reset all in-memory state cleanly. */
    public static synchronized void resetForTest() {
        loaded = false;
        loadedSlot = StealthConfig.getActiveSlot();
        matchesPlayed = 0;
        winStreak = 0;
        lossStreak = 0;
        lastTier = -1;
        prevTier = -1;
        for (int i = 0; i < NUM_TIERS; i++) {
            emaWin[i] = 0.55;
            emaCheat[i] = 0.05;
            quarantineUntil[i] = 0;
        }
        pinnedTier = -1;
        pinnedMode = SmartAutoQueueBrain.MODE_PROBE;
        pinnedGameType = SmartAutoQueueBrain.GAME_8BALL;
        pinnedMask = 0;
        pinnedAtMs = 0L;
        memoRawCfg = null;
        memoOutCfg = null;
        memoPaused = false;
        memoLobbyBreather = false;
        memoHumanAp = false;
        memoTier = -2;
        lastEmittedCfg = null;
        emittedCfgEpoch = 0L;
        humanLobbyUntilMs = 0L;
        lastKnownCoin = -1.0;
        currentGameType = SmartAutoQueueBrain.GAME_8BALL;
        inMatch = false;
        matchStartMs = 0L;
        lobbyLockAtMs = 0L;
        activeSlowQueue = false;
        activeMatchGameType = SmartAutoQueueBrain.GAME_8BALL;
        activeMatchTier = -1;
        activeMatchFee = 0L;
        activeMatchMode = SmartAutoQueueBrain.MODE_PROBE;
        activeMatchLatchedBreak = GameMemoryProbe.BREAK_UNKNOWN;
        lastLobbyLossAtMs = 0L;
        lastLobbyLossFee = 0L;
        lastLobbyLossTier = -1;
        cachedBigMode = false;
        lastModeCheckMs = 0L;
        SmartAutoQueueBrain.resetForTest();
        GameMemoryProbe.resetForTest();
        AutoPlayHumanizer.resetForTest();
    }

    /** Cleanly swaps legacy stats & timers when the user switches Account Vault slot (Acc 1/2/3). */
    public static synchronized void onAccountSlotChanged() {
        AutoPlayHumanizer.onMatchEnded();
        loaded = false;
        loadedSlot = StealthConfig.getActiveSlot();
        matchesPlayed = 0;
        winStreak = 0;
        lossStreak = 0;
        lastTier = -1;
        prevTier = -1;
        for (int i = 0; i < NUM_TIERS; i++) {
            emaWin[i] = 0.55;
            emaCheat[i] = 0.05;
            quarantineUntil[i] = 0;
        }
        pinnedTier = -1;
        memoTier = -2;
        memoPaused = false;
        memoLobbyBreather = false;
        humanLobbyUntilMs = 0L;
        inMatch = false;
        lobbyLockAtMs = 0L;
        ensureLoaded();
    }

    private static File modeFile() {
        return new File(StealthConfig.getBaseDir(), "aq_mode.txt");
    }

    private static File statsFile() {
        return new File(StealthConfig.getBaseDir(), "aq_stats_s" + StealthConfig.getActiveSlot() + ".txt");
    }

    private static File legacyStatsFile() {
        return new File(StealthConfig.getBaseDir(), "aq_stats.txt");
    }

    private static boolean bigMode(long now) {
        if (lastModeCheckMs > 0L && (now - lastModeCheckMs) < 60000L && (now - lastModeCheckMs) >= 0L) {
            return cachedBigMode;
        }
        lastModeCheckMs = now;
        FileInputStream in = null;
        try {
            File f = modeFile();
            if (!f.exists()) {
                cachedBigMode = false;
                return false;
            }
            in = new FileInputStream(f);
            byte[] b = new byte[16];
            int n = in.read(b);
            if (n <= 0) {
                cachedBigMode = false;
                return false;
            }
            String s = new String(b, 0, n, "UTF-8").trim().toLowerCase();
            cachedBigMode = s.startsWith("big");
            return cachedBigMode;
        } catch (Throwable t) {
            return cachedBigMode;
        } finally {
            try { if (in != null) in.close(); } catch (Throwable ignored) {}
        }
    }

    private static synchronized void ensureLoaded() {
        int curSlot = StealthConfig.getActiveSlot();
        if (loaded && curSlot == loadedSlot) return;
        loaded = true;
        loadedSlot = curSlot;
        matchesPlayed = 0;
        winStreak = 0;
        lossStreak = 0;
        lastTier = -1;
        prevTier = -1;
        for (int i = 0; i < NUM_TIERS; i++) {
            emaWin[i] = 0.55;
            emaCheat[i] = 0.05;
            quarantineUntil[i] = 0;
        }
        BufferedReader br = null;
        try {
            File f = statsFile();
            if (!f.exists() && curSlot == 1) {
                File legacy = legacyStatsFile();
                if (legacy.exists()) f = legacy;
            }
            if (!f.exists()) return;
            br = new BufferedReader(new FileReader(f));
            String line;
            while ((line = br.readLine()) != null) {
                String[] p = line.trim().split("=");
                if (p.length != 2) continue;
                String k = p[0], v = p[1];
                if ("matches".equals(k)) matchesPlayed = Integer.parseInt(v);
                else if ("winStreak".equals(k)) winStreak = Integer.parseInt(v);
                else if ("lossStreak".equals(k)) lossStreak = Integer.parseInt(v);
                else if ("lastTier".equals(k)) lastTier = Integer.parseInt(v);
                else if ("prevTier".equals(k)) prevTier = Integer.parseInt(v);
                else if (k.startsWith("win_")) {
                    int idx = Integer.parseInt(k.substring(4));
                    if (idx >= 0 && idx < NUM_TIERS) emaWin[idx] = Double.parseDouble(v);
                } else if (k.startsWith("cheat_")) {
                    int idx = Integer.parseInt(k.substring(6));
                    if (idx >= 0 && idx < NUM_TIERS) emaCheat[idx] = Double.parseDouble(v);
                } else if (k.startsWith("quar_")) {
                    int idx = Integer.parseInt(k.substring(5));
                    if (idx >= 0 && idx < NUM_TIERS) quarantineUntil[idx] = Integer.parseInt(v);
                }
            }
        } catch (Throwable t) {
            StealthConfig.recordError("aq.loadStats", t);
        } finally {
            try { if (br != null) br.close(); } catch (Throwable ignored) {}
        }
    }

    private static synchronized void saveStats() {
        FileOutputStream o = null;
        try {
            new File(StealthConfig.getBaseDir()).mkdirs();
            StringBuilder sb = new StringBuilder(320);
            sb.append("matches=").append(matchesPlayed).append('\n');
            sb.append("winStreak=").append(winStreak).append('\n');
            sb.append("lossStreak=").append(lossStreak).append('\n');
            sb.append("lastTier=").append(lastTier).append('\n');
            sb.append("prevTier=").append(prevTier).append('\n');
            for (int i = 0; i < NUM_TIERS; i++) {
                sb.append("win_").append(i).append('=').append(emaWin[i]).append('\n');
                sb.append("cheat_").append(i).append('=').append(emaCheat[i]).append('\n');
                sb.append("quar_").append(i).append('=').append(quarantineUntil[i]).append('\n');
            }
            o = new FileOutputStream(statsFile(), false);
            o.write(sb.toString().getBytes("UTF-8"));
        } catch (Throwable t) {
            StealthConfig.recordError("aq.saveStats", t);
        } finally {
            try { if (o != null) o.close(); } catch (Throwable ignored) {}
        }
    }

    private static long randomBreakMs(int loMin, int hiMin) {
        int lo = Math.max(1, loMin);
        int hi = Math.max(lo, hiMin);
        int spanSec = (hi - lo) * 60;
        long sec = (lo * 60L) + (spanSec > 0 ? R.nextInt(spanSec + 1) : 0);
        return sec * 1000L;
    }

    /** Legacy API preserved for compatibility: records an 8-Ball outcome with unknown break. */
    public static synchronized void recordOutcome(int tier, boolean won, boolean suspectedCheater) {
        recordOutcomeAt(tier, won, suspectedCheater, System.currentTimeMillis());
    }

    /** Legacy clock-injectable overload preserved for tests. */
    public static synchronized void recordOutcomeAt(int tier, boolean won, boolean suspectedCheater, long nowMs) {
        recordFullOutcomeAt(
                SmartAutoQueueBrain.GAME_8BALL,
                tier,
                won,
                GameMemoryProbe.BREAK_UNKNOWN,
                false,
                suspectedCheater,
                SmartAutoQueueBrain.MODE_PROBE,
                nowMs);
    }

    /** Full v20 outcome pipeline: updates SmartAutoQueueBrain, legacy stats, hourly buckets & Stealth guards. */
    public static synchronized void recordFullOutcomeAt(
            int gameType,
            int tier,
            boolean won,
            int gotBreak,
            boolean wasDenial,
            boolean suspectedCheater,
            int decisionMode,
            long nowMs) {
        ensureLoaded();
        // Pull any cross-process Reset Break / Reset AI Brain / UI toggle from :lbcore immediately before recording!
        StealthConfig.reloadIfDiskChanged(nowMs);
        SmartAutoQueueBrain.reloadIfDiskChanged(nowMs);
        StealthConfig.rolloverDayIfNeeded(nowMs);
        winStreak = StealthConfig.curWinStreak;
        lossStreak = StealthConfig.curLossStreak;

        if (won) {
            winStreak++;
            lossStreak = 0;
            StealthConfig.totalWins++;
        } else {
            // Intentional cheap SHIELD burn losses (100..5K) do not inflate Tilt / Kelly lossStreak
            if (decisionMode != SmartAutoQueueBrain.MODE_SHIELD) {
                lossStreak++;
            }
            winStreak = 0;
            StealthConfig.totalLosses++;
        }
        StealthConfig.curWinStreak = winStreak;
        StealthConfig.curLossStreak = lossStreak;

        // Update legacy 0..5 tier arrays only when tier is in 0..5 (skip deliberate cheap SHIELD burn toxicity!)
        boolean isCheapShieldBurn = (decisionMode == SmartAutoQueueBrain.MODE_SHIELD)
                && ((gameType == SmartAutoQueueBrain.GAME_8BALL && tier <= 3)
                    || (gameType == SmartAutoQueueBrain.GAME_9BALL && tier <= 1));
        if (gameType == SmartAutoQueueBrain.GAME_8BALL && tier >= 0 && tier < NUM_TIERS) {
            emaWin[tier] = (1.0 - EMA_ALPHA) * emaWin[tier] + EMA_ALPHA * (won ? 1.0 : 0.0);
            if (!isCheapShieldBurn) {
                emaCheat[tier] = (1.0 - EMA_ALPHA) * emaCheat[tier] + EMA_ALPHA * ((suspectedCheater || wasDenial) ? 1.0 : 0.0);
                if (emaCheat[tier] >= QUARANTINE_THRESH) {
                    int q = matchesPlayed + 6;
                    if (q > quarantineUntil[tier]) quarantineUntil[tier] = q;
                }
            }
        }

        // Update full 23-table / 9-table SmartAutoQueueBrain online Bayesian, UEBA & 24x23 heatmap models
        int hr = StealthConfig.currentHour(nowMs);
        boolean ownRunout = (won && gotBreak == GameMemoryProbe.BREAK_OURS && GameMemoryProbe.getMaxOppTurns() == 0);
        boolean fastOppLoss = (!won && (nowMs - matchStartMs) > 0L && (nowMs - matchStartMs) < 42000L);
        SmartAutoQueueBrain.recordMatchV21(
                gameType,
                Math.max(0, tier),
                won,
                gotBreak,
                wasDenial,
                suspectedCheater,
                ownRunout,
                fastOppLoss,
                activeSlowQueue,
                hr,
                StealthConfig.sessionMatches,
                StealthConfig.dailyMatches,
                StealthConfig.dayStartCoins,
                StealthConfig.lastCoins,
                decisionMode);

        StealthConfig.hourMatches[hr]++;
        if ((suspectedCheater || wasDenial) && !isCheapShieldBurn) {
            StealthConfig.hourCheats[hr]++;
        }

        matchesPlayed++;
        StealthConfig.sessionMatches++;
        StealthConfig.dailyMatches++;
        pinnedTier = -1; // Force fresh Strike/Shield/EV decision immediately for next match
        memoTier = -2;

        int shadowScore = SmartAutoQueueBrain.computeShadowPoolScore(gameType);

        int effDailyCap = StealthConfig.effectiveDailyCap();
        // Evaluate Stealth Pro & v21 Shadow-Pool guards in priority order
        if (StealthConfig.shadowPoolGuard && shadowScore >= 75) {
            StealthConfig.cooldownUntilMs = Math.max(StealthConfig.cooldownUntilMs, nowMs + 45L * 60L * 1000L);
            StealthConfig.pauseReason = "SHADOW POOL";
        } else if (effDailyCap > 0 && StealthConfig.dailyMatches >= effDailyCap) {
            StealthConfig.cooldownUntilMs = Math.max(StealthConfig.cooldownUntilMs, nowMs + 3600L * 1000L);
            StealthConfig.pauseReason = "DAILY CAP";
        } else if (StealthConfig.isDailyProfitCapReached(nowMs)) {
            StealthConfig.cooldownUntilMs = Math.max(StealthConfig.cooldownUntilMs, nowMs + 3600L * 1000L);
            StealthConfig.pauseReason = "PROFIT CAP";
        } else if (isStopLossTriggered()) {
            StealthConfig.cooldownUntilMs = nowMs + randomBreakMs(20, 35);
            StealthConfig.pauseReason = "STOP-LOSS";
            StealthConfig.sessionPeakCoins = StealthConfig.lastCoins;
            StealthConfig.sessionMatches = 0;
        } else if (StealthConfig.tiltWalkAwayEnabled && lossStreak >= 2 && decisionMode != SmartAutoQueueBrain.MODE_SHIELD) {
            // Note: deliberate cheap Shield/Burn losses on 100..5K don't trigger a 30m Tilt Break!
            StealthConfig.cooldownUntilMs = nowMs + randomBreakMs(25, 40);
            StealthConfig.pauseReason = "TILT BREAK";
            lossStreak = 0;
            StealthConfig.curLossStreak = 0;
        } else if (StealthConfig.antiStreakMax > 0 && winStreak >= StealthConfig.antiStreakMax) {
            StealthConfig.cooldownUntilMs = nowMs + randomBreakMs(8, 15);
            StealthConfig.pauseReason = "STREAK COOL";
            winStreak = 0;
            StealthConfig.curWinStreak = 0;
        } else if (StealthConfig.sessionLimitEnabled
                && StealthConfig.sessionMaxMatches > 0
                && StealthConfig.cooldownMinMinutes > 0
                && StealthConfig.sessionMatches >= StealthConfig.sessionMaxMatches) {
            StealthConfig.cooldownUntilMs = nowMs + randomBreakMs(
                    StealthConfig.cooldownMinMinutes, StealthConfig.cooldownMaxMinutes);
            StealthConfig.pauseReason = "BREAK";
            StealthConfig.sessionMatches = 0;
        }

        // v22/v23: Do NOT force enabled:false inter-match lobby breather because toggling enabled mid-lobby
        // resets nativeAutoQueueTick's state machine and makes table scrolling look jerky/unnatural.
        humanLobbyUntilMs = 0L;

        StealthConfig.save();
        saveStats();
    }

    private static boolean isStopLossTriggered() {
        if (StealthConfig.stopLossPct <= 0) return false;
        long peak = StealthConfig.sessionPeakCoins;
        long cur = StealthConfig.lastCoins;
        if (peak <= 0L || cur <= 0L || cur >= peak) return false;
        return (peak - cur) * 100L >= peak * (long) StealthConfig.stopLossPct;
    }

    /** Legacy safe-tier selector (bits 0..5) kept for backward compatibility when Smart AI is OFF. */
    public static synchronized int selectAdaptiveTierFromMask(int allowedMask) {
        ensureLoaded();
        int mask = allowedMask & SAFE_MASK_8BALL;
        if (mask == 0) mask = 15;

        boolean anyClean = false;
        for (int i = 0; i < NUM_TIERS; i++) {
            if ((mask & (1 << i)) != 0 && quarantineUntil[i] <= matchesPlayed) {
                anyClean = true;
                break;
            }
        }
        double[] weights = new double[NUM_TIERS];
        double total = 0.0;
        int highestAllowed = 0;
        for (int i = 0; i < NUM_TIERS; i++) {
            if ((mask & (1 << i)) != 0) highestAllowed = i;
        }
        int allowedCount = Integer.bitCount(mask);

        for (int i = 0; i < NUM_TIERS; i++) {
            if ((mask & (1 << i)) == 0) continue;
            if (anyClean && quarantineUntil[i] > matchesPlayed) continue;
            double safety = Math.max(0.05, 1.0 - 2.2 * emaCheat[i]);
            double winFactor = 0.6 + 0.8 * emaWin[i];
            double w = safety * winFactor;
            if (i == lastTier) w *= 0.45;
            if (i == lastTier && i == prevTier) w *= 0.15;
            if (allowedCount > 1 && i == highestAllowed) {
                if (lossStreak >= 2) w *= 0.35;
                else if (winStreak >= 3) w *= 0.40;
            }
            if (w < 0.01) w = 0.01;
            weights[i] = w;
            total += w;
        }

        int chosen = 0;
        if (total <= 0.0) {
            for (int i = 0; i < NUM_TIERS; i++) {
                if ((mask & (1 << i)) != 0) { chosen = i; break; }
            }
        } else {
            double pick = R.nextDouble() * total;
            double acc = 0.0;
            for (int i = 0; i < NUM_TIERS; i++) {
                if (weights[i] <= 0.0) continue;
                acc += weights[i];
                chosen = i;
                if (pick <= acc) break;
            }
        }
        prevTier = lastTier;
        lastTier = chosen;
        return chosen;
    }

    private static String pauseForTableVeto(String cfg, long nowMs) {
        long until = nowMs + TABLE_VETO_COOLDOWN_MS;
        if (StealthConfig.cooldownUntilMs < until
                || !"TABLE VETO".equals(StealthConfig.pauseReason)) {
            StealthConfig.cooldownUntilMs = until;
            StealthConfig.pauseReason = "TABLE VETO";
            StealthConfig.save();
        }
        pinnedTier = -1;
        memoTier = -2;
        String pausedOut = replaceJsonBool(cfg, PAT_ENABLED, false);
        if (memoPaused && cfg.equals(memoRawCfg) && memoOutCfg != null) {
            return trackEmitted(memoOutCfg);
        }
        memoRawCfg = cfg;
        memoOutCfg = pausedOut;
        memoPaused = true;
        return trackEmitted(pausedOut);
    }

    private static synchronized boolean isPausedForStealth(long nowMs) {
        StealthConfig.reload(false, nowMs);
        // Keep P00 streak counters in sync with :lbcore Reset Break / slot switches
        winStreak = StealthConfig.curWinStreak;
        lossStreak = StealthConfig.curLossStreak;
        if (StealthConfig.isDailyCapReached(nowMs)) {
            StealthConfig.pauseReason = "DAILY CAP";
            return true;
        }
        if (StealthConfig.isDailyProfitCapReached(nowMs)) {
            StealthConfig.pauseReason = "PROFIT CAP";
            return true;
        }
        long remSec = StealthConfig.remainingCooldownSec(nowMs);
        if (remSec > 0L) {
            return true;
        }
        if (StealthConfig.cooldownUntilMs > 0L && nowMs >= StealthConfig.cooldownUntilMs) {
            StealthConfig.cooldownUntilMs = 0L;
            StealthConfig.pauseReason = "";
            StealthConfig.save();
        }
        return false;
    }

    public static synchronized boolean isCurrentHourHot(long nowMs) {
        StealthConfig.reload(false, nowMs);
        return StealthConfig.cheaterHourShield && StealthConfig.isHourHot(StealthConfig.currentHour(nowMs));
    }

    /**
     * Called from com.engine.e.OoOOoOooo.liIllLL right after AqTuner.tune(cfg).
     * libcrashlytics.so @ 0x2298cc..0x229900 skips JSON parsing whenever configVersion == [x20+0x2ef0].
     * Mixing emittedCfgEpoch forces nativeAutoQueueTick to immediately reload every table switch or pause.
     */
    public static synchronized long effectiveConfigVersion(long baseVersion) {
        return baseVersion + (emittedCfgEpoch << 20);
    }

    private static String trackEmitted(String out) {
        if (out != null && !out.equals(lastEmittedCfg)) {
            lastEmittedCfg = out;
            emittedCfgEpoch++;
        }
        return out;
    }

    public static String tune(String cfg) {
        long nowMs = System.currentTimeMillis();
        P00FortressShield.onTick(nowMs, inMatch);
        return tuneAt(cfg, nowMs);
    }

    /** Clock-injectable overload for deterministic verification. */
    public static synchronized String tuneAt(String cfg, long nowMs) {
        try {
            if (cfg == null) return null;

            // 1. Enforce all Stealth Pro breaks / caps directly in nativeAutoQueueTick JSON
            if (isPausedForStealth(nowMs)) {
                if (memoPaused && cfg.equals(memoRawCfg) && memoOutCfg != null) {
                    return trackEmitted(memoOutCfg);
                }
                String pausedOut = replaceJsonBool(cfg, PAT_ENABLED, false);
                memoRawCfg = cfg;
                memoOutCfg = pausedOut;
                memoPaused = true;
                memoTier = -2;
                return trackEmitted(pausedOut);
            }

            // 1b. Post-match outcome-reconciliation barrier (fixes Stale-Mask Re-Queue Race):
            // Once GameManager vanishes or opponent win counter increments, hold native AutoQueue
            // ("enabled":false) briefly (<=1.2s) until recordFullOutcomeAt() records the result,
            // quarantines toxic tables, and computes a fresh mask — preventing native from re-entering
            // the stale/quarantined table before the loss is recorded!
            if (inMatch) {
                long vanishedAt = GameMemoryProbe.getGameVanishedAtMs();
                boolean awaitingPostMatchOutcome = GameMemoryProbe.didOpponentWinCounterIncrement()
                        || (vanishedAt > 0L && (nowMs - vanishedAt) <= 15000L);
                if (awaitingPostMatchOutcome) {
                    if (memoPaused && cfg.equals(memoRawCfg) && memoOutCfg != null) {
                        return trackEmitted(memoOutCfg);
                    }
                    String holdOut = replaceJsonBool(cfg, PAT_ENABLED, false);
                    memoRawCfg = cfg;
                    memoOutCfg = holdOut;
                    memoPaused = true;
                    memoTier = -2;
                    return trackEmitted(holdOut);
                }
            }

            // isPausedForStealth already reloaded StealthConfig; avoid duplicate reload on hot path
            boolean hotHour = StealthConfig.cheaterHourShield
                    && StealthConfig.isHourHot(StealthConfig.currentHour(nowMs));
            boolean bm = bigMode(nowMs);
            boolean forceSafe = StealthConfig.forceSafeTables;
            boolean smartOn = StealthConfig.smartAutoQueueEnabled;
            boolean breakTrick = StealthConfig.smartBreakSteering;
            boolean burnCheap = StealthConfig.smartBurnCheap;
            int riskPct = StealthConfig.smartRiskPct;
            boolean wrGov = StealthConfig.winRateGovernor;
            boolean warmup = StealthConfig.sessionWarmupEnabled;
            boolean humanAp = StealthConfig.humanAutoPlayEnabled;
            boolean inBreather = false;
            humanLobbyUntilMs = 0L;

            // Detect external Reset AI Brain or Account Slot switch from :lbcore via mtime check
            boolean brainReloaded = smartOn && SmartAutoQueueBrain.reloadAt(false, nowMs);

            boolean flagsChanged = (hotHour != memoHotHour
                    || forceSafe != memoForceSafe
                    || bm != memoBigMode
                    || smartOn != memoSmartOn
                    || breakTrick != memoBreakTrick
                    || burnCheap != memoBurnCheap
                    || riskPct != memoRiskPct
                    || wrGov != memoWrGov
                    || warmup != memoWarmup
                    || humanAp != memoHumanAp
                    || brainReloaded);

            // 2. O(1) zero-regex fast path when JSON, Stealth/Smart flags, breather state, and pinned tier are unchanged
            if (!memoPaused
                    && !flagsChanged
                    && inBreather == memoLobbyBreather
                    && memoOutCfg != null
                    && cfg.equals(memoRawCfg)
                    && pinnedTier >= 0
                    && pinnedTier == memoTier
                    && (nowMs - pinnedAtMs) <= 180000L) {
                return trackEmitted(memoOutCfg);
            }

            if (flagsChanged || memoPaused) {
                pinnedTier = -1;
            }

            int gameType = extractJsonInt(cfg, PAT_GAME_TYPE, SmartAutoQueueBrain.GAME_8BALL);
            if (gameType == 2) {
                // Event tables: never override native mask
                memoPaused = false;
                memoTier = -2;
                return trackEmitted(cfg);
            }
            if (gameType != SmartAutoQueueBrain.GAME_9BALL) {
                gameType = SmartAutoQueueBrain.GAME_8BALL;
            }
            currentGameType = gameType;

            // 3. v20 Smart AutoQueue Brain (active for both big tables & safe low/mid tables!)
            if (smartOn) {
                int origMask = (gameType == SmartAutoQueueBrain.GAME_9BALL)
                        ? extractJsonInt(cfg, PAT_9BALL_MASK, 511)
                        : extractJsonInt(cfg, PAT_8BALL_MASK, 8388607);
                int userCoinPct = extractJsonInt(cfg, PAT_COIN_PCT, 100);
                long liveCoins = Math.max(
                        lastKnownCoin > 0.0 ? Math.round(lastKnownCoin) : 0L,
                        StealthConfig.lastCoins);

                int tier = pinnedTier;
                if (tier < 0
                        || pinnedGameType != gameType
                        || pinnedMask != origMask
                        || (nowMs - pinnedAtMs) > 180000L) {
                    SmartAutoQueueBrain.Decision d = SmartAutoQueueBrain.decideV21(
                            gameType,
                            origMask,
                            liveCoins,
                            userCoinPct,
                            forceSafe,
                            hotHour,
                            breakTrick,
                            burnCheap,
                            riskPct,
                            StealthConfig.sessionPeakCoins,
                            winStreak,
                            lossStreak,
                            StealthConfig.currentHour(nowMs),
                            StealthConfig.sessionMatches,
                            StealthConfig.dailyMatches,
                            StealthConfig.dayStartCoins,
                            wrGov,
                            warmup);
                    tier = d.tier;
                    if (tier == SmartAutoQueueBrain.TIER_VETO) {
                        if (!inMatch) return pauseForTableVeto(cfg, nowMs);
                        // Keep the manually/currently running game's native config untouched.
                        return trackEmitted(cfg);
                    }
                    pinnedTier = tier;
                    pinnedMode = d.mode;
                    pinnedGameType = gameType;
                    pinnedMask = origMask;
                    pinnedAtMs = nowMs;
                    if (!inMatch && !cfg.contains("\"enabled\":false")) {
                        lobbyLockAtMs = nowMs;
                    }
                }

                String s = cfg;
                int finalMask = 1 << tier;
                if (gameType == SmartAutoQueueBrain.GAME_9BALL) {
                    s = replaceJsonInt(s, PAT_9BALL_MASK, finalMask);
                } else {
                    s = replaceJsonInt(s, PAT_8BALL_MASK, finalMask);
                    // Verified from libcrashlytics.so @ 0x2294f8 & 0x230864:
                    // tableSelection=1 (Random Tables) MUST be set so nativeAutoQueueTick obeys
                    // tables8BallMask (tableSelection=0 is Highest Table and IGNORES tables8BallMask!).
                    // With a single bit (1 << tier) + maximumTable8Ball=0 + lowerSteps=0, native enters exact tier!
                    s = replaceJsonInt(s, PAT_MAX_8BALL, 0);
                    s = replaceJsonInt(s, PAT_LOW_MIN, 0);
                    s = replaceJsonInt(s, PAT_LOW_MAX, 0);
                }
                s = replaceJsonInt(s, PAT_TBL_SEL, 1);
                if (inBreather) {
                    s = replaceJsonBool(s, PAT_ENABLED, false);
                }

                memoRawCfg = cfg;
                memoOutCfg = s;
                memoPaused = false;
                memoHotHour = hotHour;
                memoForceSafe = forceSafe;
                memoBigMode = bm;
                memoSmartOn = smartOn;
                memoBreakTrick = breakTrick;
                memoBurnCheap = burnCheap;
                memoRiskPct = riskPct;
                memoWrGov = wrGov;
                memoWarmup = warmup;
                memoHumanAp = humanAp;
                memoLobbyBreather = inBreather;
                memoTier = tier;
                return trackEmitted(s);
            }

            // 4. Legacy mode when Smart AI is turned OFF
            if (!hotHour && (bm || !forceSafe)) {
                memoPaused = false;
                memoTier = -2;
                return trackEmitted(cfg);
            }

            int origMask = extractJsonInt(cfg, PAT_8BALL_MASK, -1);
            int capMask = (hotHour ? ULTRA_SAFE_MASK : SAFE_MASK_8BALL) & SmartAutoQueueBrain.REGULAR_MASK_8BALL;
            int defaultMask = (hotHour ? ULTRA_SAFE_MASK : 31) & SmartAutoQueueBrain.REGULAR_MASK_8BALL;
            int candidateMask;
            if (origMask == -1 || origMask == 8388607) {
                candidateMask = defaultMask;
            } else {
                candidateMask = origMask & capMask;
                if (candidateMask == 0) {
                    candidateMask = defaultMask;
                }
            }

            int tier = pinnedTier;
            if (tier < 0
                    || pinnedMask != candidateMask
                    || (candidateMask & (1 << tier)) == 0
                    || (nowMs - pinnedAtMs) > 180000L) {
                tier = selectAdaptiveTierFromMask(candidateMask);
                pinnedTier = tier;
                pinnedMode = SmartAutoQueueBrain.MODE_PROBE;
                pinnedGameType = SmartAutoQueueBrain.GAME_8BALL;
                pinnedMask = candidateMask;
                pinnedAtMs = nowMs;
            }
            int finalMask = 1 << tier;

            String s = cfg;
            s = replaceJsonInt(s, PAT_8BALL_MASK, finalMask);
            Matcher m9 = PAT_9BALL_MASK.matcher(s);
            if (m9.find()) {
                int m9Val = Integer.parseInt(m9.group(2));
                int safe9 = m9Val & SAFE_MASK_9BALL;
                if (safe9 == 0) safe9 = SAFE_MASK_9BALL;
                s = replaceJsonInt(s, PAT_9BALL_MASK, safe9);
            }
            s = replaceJsonInt(s, PAT_MAX_8BALL, 0);
            s = replaceJsonInt(s, PAT_LOW_MIN, 0);
            s = replaceJsonInt(s, PAT_LOW_MAX, 0);
            Matcher mc = PAT_COIN_TGT.matcher(s);
            if (mc.find()) {
                int coinVal = Integer.parseInt(mc.group(2));
                if (coinVal >= 10000) {
                    s = replaceJsonInt(s, PAT_COIN_TGT, 1);
                }
            }
            s = replaceJsonInt(s, PAT_TBL_SEL, 1);
            if (inBreather) {
                s = replaceJsonBool(s, PAT_ENABLED, false);
            }

            memoRawCfg = cfg;
            memoOutCfg = s;
            memoPaused = false;
            memoHotHour = hotHour;
            memoForceSafe = forceSafe;
            memoBigMode = bm;
            memoSmartOn = smartOn;
            memoBreakTrick = breakTrick;
            memoBurnCheap = burnCheap;
            memoRiskPct = riskPct;
            memoWrGov = wrGov;
            memoWarmup = warmup;
            memoHumanAp = humanAp;
            memoLobbyBreather = inBreather;
            memoTier = tier;
            return trackEmitted(s);
        } catch (Throwable t) {
            StealthConfig.recordError("aq.tune", t);
            return cfg;
        }
    }

    private static int extractJsonInt(String json, Pattern pat, int defVal) {
        Matcher m = pat.matcher(json);
        if (!m.find()) return defVal;
        int grp = m.groupCount();
        try {
            return Integer.parseInt(m.group(grp));
        } catch (Throwable ignored) {
            return defVal;
        }
    }

    private static String replaceJsonInt(String json, Pattern pat, int newVal) {
        Matcher m = pat.matcher(json);
        if (!m.find()) return json;
        return m.replaceFirst(Matcher.quoteReplacement(m.group(1) + newVal));
    }

    private static String replaceJsonBool(String json, Pattern pat, boolean newVal) {
        Matcher m = pat.matcher(json);
        if (!m.find()) return json;
        return m.replaceFirst(Matcher.quoteReplacement(m.group(1) + (newVal ? "true" : "false")));
    }

    private static void syncCoinBaselines(long coins, long nowMs, boolean saveNow) {
        StealthConfig.reload(false, nowMs);
        StealthConfig.rolloverDayIfNeeded(nowMs);
        boolean dirty = false;
        if (StealthConfig.dayStartCoins <= 0L) {
            StealthConfig.dayStartCoins = coins;
            dirty = true;
        }
        if (coins > StealthConfig.sessionPeakCoins) {
            StealthConfig.sessionPeakCoins = coins;
            dirty = true;
        }
        if (StealthConfig.lastCoins != coins) {
            StealthConfig.lastCoins = coins;
            dirty = true;
        }
        if (dirty && saveNow) {
            StealthConfig.save();
        }
    }

    private static synchronized void observeTickAt(double[] out, long nowMs) {
        if (out == null || out.length <= 6) return;
        double curCoin = out[6];
        if (Double.isNaN(curCoin) || Double.isInfinite(curCoin) || curCoin <= 0.0) {
            return;
        }
        long coinsLong = Math.round(curCoin);
        if (lastKnownCoin <= 0.0) {
            lastKnownCoin = curCoin;
            StealthConfig.reload(false, nowMs);
            boolean peakMismatch = StealthConfig.sessionPeakCoins > 0L
                    && (coinsLong * 5L < StealthConfig.sessionPeakCoins || coinsLong > StealthConfig.sessionPeakCoins * 5L);
            boolean startMismatch = StealthConfig.dayStartCoins > 0L
                    && (coinsLong * 5L < StealthConfig.dayStartCoins || coinsLong > StealthConfig.dayStartCoins * 5L);
            if (peakMismatch || startMismatch) {
                StealthConfig.dayStartCoins = coinsLong;
                StealthConfig.sessionPeakCoins = coinsLong;
                StealthConfig.lastCoins = coinsLong;
                StealthConfig.save();
            } else {
                syncCoinBaselines(coinsLong, nowMs, true);
            }
            // Invalidate any pre-coin startup tier pick so real balance immediately steers table selection
            pinnedTier = -1;
            memoTier = -2;
            return;
        }

        // Poll live GameManager memory & run clock-aware Human AutoPlay Governor ONLY while inside an active match
        if (inMatch) {
            if (GameMemoryProbe.pollIfDue(nowMs, false)) {
                int brk = GameMemoryProbe.getLatchedBreak();
                if (brk != GameMemoryProbe.BREAK_UNKNOWN) {
                    SmartAutoQueueBrain.setProvisionalBreak(activeMatchGameType, brk);
                    if (brk != activeMatchLatchedBreak) {
                        activeMatchLatchedBreak = brk;
                        // Pre-lobby pin invalidation: recompute next-match table early so native never re-queues
                        // onto a stale SHIELD tier and wastes our break if match ends quickly!
                        pinnedTier = -1;
                        memoTier = -2;
                    }
                }
                if (activeMatchTier < 0) {
                    int potTier = SmartAutoQueueBrain.identifyTierFromServerPot(
                            GameMemoryProbe.getLatchedServerPot(), activeMatchGameType);
                    if (potTier >= 0) activeMatchTier = potTier;
                }
            }
            if (GameMemoryProbe.sawActiveGameThisMatch()) {
                int liveHeat = SmartAutoQueueBrain.computeStealthHeat(
                        activeMatchGameType, StealthConfig.sessionMatches, StealthConfig.dailyMatches,
                        StealthConfig.dayStartCoins, coinsLong);
                AutoPlayHumanizer.onMatchTickV23(
                        nowMs,
                        StealthConfig.humanAutoPlayEnabled,
                        StealthConfig.smartNativeAutoPlay,
                        GameMemoryProbe.isMyTurnNow(),
                        GameMemoryProbe.getCurrentShotId(),
                        GameMemoryProbe.getCurrentPottedBalls(),
                        GameMemoryProbe.getMaxOppTurns(),
                        GameMemoryProbe.getRemainingTurnSec(nowMs),
                        liveHeat,
                        GameMemoryProbe.isOpponentBotProfile(),
                        GameMemoryProbe.getOpponentAvgShotSec());
            }
        }

        double delta = curCoin - lastKnownCoin;
        if (Math.abs(delta) <= 1.0) {
            // Immediate lobby-return LOSS detection (so break parity & next table update BEFORE next match!)
            if (inMatch && (nowMs - matchStartMs) >= 12000L && GameMemoryProbe.sawActiveGameThisMatch()) {
                boolean oppWonFlag = GameMemoryProbe.didOpponentWinCounterIncrement();
                long vanishedAt = GameMemoryProbe.getGameVanishedAtMs();
                boolean leftToLobby = vanishedAt > 0L && (nowMs - vanishedAt) >= LOBBY_LOSS_GRACE_MS;
                if (oppWonFlag || leftToLobby) {
                    int brk = GameMemoryProbe.getLatchedBreak();
                    int myTurns = GameMemoryProbe.getMaxMyTurns();
                    long durMs = nowMs - matchStartMs;
                    boolean wasDenial = (brk == GameMemoryProbe.BREAK_OPPONENT && myTurns == 0);
                    boolean oppBot = GameMemoryProbe.isOpponentBotProfile();
                    boolean suspectedCheat = oppBot
                            || (wasDenial && durMs < 60000L)
                            || (durMs < 48000L && myTurns <= 1);
                    int tier = resolveActiveTier();
                    lastLobbyLossAtMs = nowMs;
                    lastLobbyLossFee = activeMatchFee;
                    lastLobbyLossTier = tier;
                    lastLobbyLossGameType = activeMatchGameType;
                    inMatch = false;
                    AutoPlayHumanizer.onMatchEnded();
                    recordFullOutcomeAt(activeMatchGameType, tier, false, brk, wasDenial,
                            suspectedCheat, activeMatchMode, nowMs);
                }
            }
            return;
        }

        // Detect account switch in lobby (>5x sudden coin jump/drop while not in a match),
        // excluding valid high-stake table entry deductions (e.g. 25M Berlin on 29M coins with Risk Cap OFF!)
        boolean looksLikeTableEntry = (delta < -1.0)
                && SmartAutoQueueBrain.identifyTierFromFee(Math.round(-delta), currentGameType) >= 0;
        if (!inMatch && !looksLikeTableEntry && (curCoin > lastKnownCoin * 5.0 || curCoin < lastKnownCoin * 0.2)) {
            lastKnownCoin = curCoin;
            StealthConfig.reload(false, nowMs);
            StealthConfig.dayStartCoins = coinsLong;
            StealthConfig.sessionPeakCoins = coinsLong;
            StealthConfig.lastCoins = coinsLong;
            StealthConfig.save();
            SmartAutoQueueBrain.resetBreakCycle();
            pinnedTier = -1;
            memoTier = -2;
            return;
        }

        if (delta < -1.0) {
            long absFee = Math.round(-delta);
            int feeTier = SmartAutoQueueBrain.identifyTierFromFee(absFee, currentGameType);

            // Anti-Phantom Match Guard: ignore non-table lobby coin spends (e.g. cue recharge, shop item)
            // so they NEVER set inMatch=true, fallback to stale legacy lastTier (e.g. tier 4), or record fake fastLoss/hourCheats!
            if (!inMatch && feeTier < 0) {
                syncCoinBaselines(coinsLong, nowMs, true);
                if (absFee >= 50L) {
                    pinnedTier = -1;
                    memoTier = -2;
                }
                lastKnownCoin = curCoin;
                return;
            }

            // Fallback loss detector if probe was unavailable when previous match ended.
            // On real Android builds (probe available), require sawActiveGameThisMatch() so a lobby spend can never create a phantom loss.
            // Evaluate STOP-LOSS against pre-bet balance (coinsLong + absFee), NOT post-escrow balance!
            boolean hadRealPrevMatch = !GameMemoryProbe.isProbeAvailable() || GameMemoryProbe.sawActiveGameThisMatch();
            boolean completedPrevLoss = inMatch && hadRealPrevMatch && (nowMs - matchStartMs) >= 15000L;
            if (completedPrevLoss) {
                syncCoinBaselines(coinsLong + absFee, nowMs, false);
                int brk = GameMemoryProbe.getLatchedBreak();
                int myTurns = GameMemoryProbe.getMaxMyTurns();
                long durMs = nowMs - matchStartMs;
                boolean wasDenial = (brk == GameMemoryProbe.BREAK_OPPONENT && myTurns == 0);
                boolean fastCheaterLoss = GameMemoryProbe.isOpponentBotProfile()
                        || (wasDenial && durMs < 60000L)
                        || durMs < 65000L;
                AutoPlayHumanizer.onMatchEnded();
                recordFullOutcomeAt(activeMatchGameType, resolveActiveTier(), false, brk,
                        wasDenial, fastCheaterLoss, activeMatchMode, nowMs);
                // Store current escrowed coin balance cleanly without re-tripping stop-loss
                StealthConfig.lastCoins = coinsLong;
                StealthConfig.save();
                if (feeTier < 0) {
                    inMatch = false;
                    activeMatchLatchedBreak = GameMemoryProbe.BREAK_UNKNOWN;
                    lastKnownCoin = curCoin;
                    return;
                }
            } else {
                syncCoinBaselines(coinsLong, nowMs, true);
                if (feeTier < 0) {
                    // Non-table coin spend during/before match: do not clobber active match tracking
                    lastKnownCoin = curCoin;
                    return;
                }
            }

            inMatch = true;
            matchStartMs = nowMs;
            activeMatchLatchedBreak = GameMemoryProbe.BREAK_UNKNOWN;
            // Detect abnormally slow matchmaking queue (22s..65s) only when AutoQueue was actively pinning a table
            long qWaitMs = (pinnedTier >= 0 && lobbyLockAtMs > 0L && nowMs > lobbyLockAtMs) ? (nowMs - lobbyLockAtMs) : 0L;
            activeSlowQueue = (qWaitMs >= 22000L && qWaitMs <= 65000L);
            lobbyLockAtMs = 0L;
            activeMatchGameType = currentGameType;
            activeMatchTier = feeTier;
            activeMatchFee = absFee;
            activeMatchMode = (pinnedTier >= 0) ? pinnedMode : SmartAutoQueueBrain.MODE_PROBE;
            lastLobbyLossAtMs = 0L;
            GameMemoryProbe.beginMatch();
            lastKnownCoin = curCoin;
        } else {
            // Coins increased: distinguish real match WIN (~1.70x-2.00x entry fee) from
            // Legendary Cue / VIP cashback on LOSS (~5%-100% entry fee refund)!
            boolean completedMatch = inMatch && (nowMs - matchStartMs) >= 12000L;
            boolean isLegendaryLossCashback = completedMatch
                    && activeMatchFee > 0L
                    && delta < (double) activeMatchFee * 1.45;
            if (isLegendaryLossCashback) {
                GameMemoryProbe.pollIfDue(nowMs, true);
                boolean lossConfirmed = !GameMemoryProbe.isProbeAvailable()
                        || GameMemoryProbe.didOpponentWinCounterIncrement()
                        || GameMemoryProbe.getGameVanishedAtMs() > 0L
                        || (delta >= (double) activeMatchFee * 0.03 && delta <= (double) activeMatchFee * 1.08);
                syncCoinBaselines(coinsLong, nowMs, !lossConfirmed);
                if (lossConfirmed) {
                    int brk = GameMemoryProbe.getLatchedBreak();
                    int myTurns = GameMemoryProbe.getMaxMyTurns();
                    long durMs = nowMs - matchStartMs;
                    boolean wasDenial = (brk == GameMemoryProbe.BREAK_OPPONENT && myTurns == 0);
                    boolean suspectedCheat = GameMemoryProbe.isOpponentBotProfile()
                            || (wasDenial && durMs < 60000L)
                            || (durMs < 48000L && myTurns <= 1);
                    int tier = resolveActiveTier();
                    lastLobbyLossAtMs = nowMs;
                    lastLobbyLossFee = activeMatchFee;
                    lastLobbyLossTier = tier;
                    lastLobbyLossGameType = activeMatchGameType;
                    inMatch = false;
                    AutoPlayHumanizer.onMatchEnded();
                    recordFullOutcomeAt(activeMatchGameType, tier, false, brk, wasDenial,
                            suspectedCheat, activeMatchMode, nowMs);
                }
            } else {
                boolean completedWin = completedMatch;
                syncCoinBaselines(coinsLong, nowMs, !completedWin);
                if (completedWin) {
                    GameMemoryProbe.pollIfDue(nowMs, true);
                    int brk = GameMemoryProbe.getLatchedBreak();
                    int tier = resolveActiveTier();
                    // Even if we BEAT a Cheto bot, still record bot presence into the (Hour x Tier) heatmap!
                    boolean oppWasBot = GameMemoryProbe.isOpponentBotProfile();
                    inMatch = false;
                    AutoPlayHumanizer.onMatchEnded();
                    recordFullOutcomeAt(activeMatchGameType, tier, true, brk, false, oppWasBot,
                            activeMatchMode, nowMs);
                } else if (!inMatch && lastLobbyLossAtMs > 0L
                        && (nowMs - lastLobbyLossAtMs) <= 10000L
                        && lastLobbyLossFee > 0L
                        && delta >= (double) lastLobbyLossFee * 1.45) {
                    // Rare slow-network payout after lobby grace expired: record compensating win cleanly
                    lastLobbyLossAtMs = 0L;
                    int brk = GameMemoryProbe.getLatchedBreak();
                    recordFullOutcomeAt(lastLobbyLossGameType, lastLobbyLossTier, true, brk, false, false,
                            activeMatchMode, nowMs);
                } else if (!inMatch && delta >= 50.0) {
                    // Lobby coin gift / box / spin increased balance: re-evaluate table eligibility immediately
                    pinnedTier = -1;
                    memoTier = -2;
                }
            }
            lastKnownCoin = curCoin;
        }
    }

    private static int resolveActiveTier() {
        if (activeMatchTier >= 0) return activeMatchTier;
        int potTier = SmartAutoQueueBrain.identifyTierFromServerPot(
                GameMemoryProbe.getLatchedServerPot(), activeMatchGameType);
        if (potTier >= 0) return potTier;
        if (pinnedTier >= 0) return pinnedTier;
        SmartAutoQueueBrain.Decision d = SmartAutoQueueBrain.getLastDecision();
        if (d != null && d.tier >= 0) return d.tier;
        return 0;
    }

    public static void jitter(double[] out) {
        jitterAt(out, System.currentTimeMillis());
    }

    /**
     * Clock-injectable tick observer.
     *
     * IMPORTANT (verified via ARM64 disassembly of nativeAutoQueueTick 0x1661a8..0x16634c):
     *  - out[3] is Handler.postDelayed() tick interval in ms (20ms AutoPlay / 50ms lobby scroll).
     *  - out[14] is an internal signed int from [sp+0x214], NOT a delay.
     * Never mutate out[3] or out[14]; all breaks/caps are enforced via "enabled":false in tuneAt().
     */
    public static void jitterAt(double[] out, long nowMs) {
        try {
            if (out == null || out.length < 15) return;
            observeTickAt(out, nowMs);
        } catch (Throwable t) {
            StealthConfig.recordError("aq.jitter", t);
        }
    }

    public static synchronized void resetCooldownAndSession() {
        StealthConfig.resetSessionAndCooldown();
        SmartAutoQueueBrain.clearShadowCanary();
        AutoPlayHumanizer.onMatchEnded();
        winStreak = 0;
        lossStreak = 0;
        pinnedTier = -1;
        memoTier = -2;
        memoPaused = false;
        memoLobbyBreather = false;
        humanLobbyUntilMs = 0L;
        inMatch = false;
        lobbyLockAtMs = 0L;
        saveStats();
    }

    public static synchronized int getQuarantinedTierCount() {
        ensureLoaded();
        if (StealthConfig.smartAutoQueueEnabled) {
            return SmartAutoQueueBrain.getQuarantinedCount(currentGameType);
        }
        int c = 0;
        for (int i = 0; i < NUM_TIERS; i++) {
            if (quarantineUntil[i] > matchesPlayed) c++;
        }
        return c;
    }

    public static String getSmartHudLine() {
        return SmartAutoQueueBrain.getHudSummary(currentGameType);
    }

    public static String getUebaHudLine() {
        return SmartAutoQueueBrain.getUebaHudLine(currentGameType);
    }

    public static String getHumanApHudLine() {
        String ap = (StealthConfig.humanAutoPlayEnabled || StealthConfig.smartNativeAutoPlay)
                ? AutoPlayHumanizer.getStatusTag() : "OFF";
        return "AP: " + ap + "  |  " + GameMemoryProbe.getOpponentHudTag();
    }

    public static String getStatusText() {
        return getStatusTextAt(System.currentTimeMillis());
    }

    public static String getStatusTextAt(long now) {
        StealthConfig.reload(false, now);
        if (StealthConfig.isDailyCapReached(now)) {
            return "DAILY CAP";
        }
        if (StealthConfig.isDailyProfitCapReached(now)) {
            return "PROFIT CAP";
        }
        long rem = StealthConfig.remainingCooldownSec(now);
        if (rem > 0L) {
            long mins = rem / 60L;
            long secs = rem % 60L;
            String tag = (StealthConfig.pauseReason != null && StealthConfig.pauseReason.length() > 0)
                    ? StealthConfig.pauseReason : "BREAK";
            return tag + " " + mins + "m " + secs + "s";
        }
        if (StealthConfig.humanAutoPlayEnabled && humanLobbyUntilMs > now) {
            long remPace = (humanLobbyUntilMs - now + 999L) / 1000L;
            return "PACE " + remPace + "s";
        }
        if (isCurrentHourHot(now)) {
            return "CHEATER HR";
        }
        return "READY";
    }

    public static long getDailyProfitCoins() {
        if (StealthConfig.dayStartCoins <= 0L || StealthConfig.lastCoins <= 0L) return 0L;
        return StealthConfig.lastCoins - StealthConfig.dayStartCoins;
    }

    public static int getWinRatePct() {
        int tot = StealthConfig.totalWins + StealthConfig.totalLosses;
        if (tot <= 0) return -1;
        return (int) Math.round((StealthConfig.totalWins * 100.0) / tot);
    }
}
