package com.akfree;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.util.Random;

/**
 * Self-improving Adaptive AutoQueue Intelligence Engine (v20 Smart Brain).
 *
 * Grounded in ARM64-verified nativeAutoQueueTick tables (libcrashlytics.so @ 0x104394 / 0x1043f0)
 * and verified GameManager turn/break telemetry (libgame_dump.so +0x740 / +0x744):
 *
 *  1. Full 23-table 8-Ball & 9-table 9-Ball awareness with exact entry-fee/pot tier detection.
 *  2. Online Bayesian Break-Cycle Predictor (exponentially decayed Beta posteriors per game type):
 *     learns in real time whether 8BP is alternating breaks for this account/mode, predicts
 *     P(Next = My Break), and automatically adapts if server stops alternating.
 *  3. Break-Cycle Table Steering:
 *     - STRIKE mode (high P(My Break)): plays the highest risk-adjusted positive-EV table inside
 *       user's mask & dynamic Fractional-Kelly bankroll cap.
 *     - SHIELD/BURN mode (low P(My Break)): drops to a cheap burn table (100..5K or mask min)
 *       to absorb Opponent's Break for pennies instead of losing millions to denial runouts.
 *     - PROBE mode (uncertain break): bets cautiously (<= 35% of risk cap) to re-lock the cycle.
 *  4. Per-tier conditional Win-Rate (P(Win|MyBreak) vs P(Win|OppBreak)), exact Denial/Cheater
 *     tracking, Discounted UCB1 exploration, and automatic quarantine of toxic/bleeding tiers.
 *  5. Self-healing meta-controller: dynamically scales Kelly risk down on Strike drawdowns or
 *     hot cheater hours, and scales back up when Strike win rate is proven positive.
 */
public final class SmartAutoQueueBrain {
    public static final int GAME_8BALL = 0;
    public static final int GAME_9BALL = 1;

    public static final int MODE_STRIKE = 1;
    public static final int MODE_SHIELD = 2;
    public static final int MODE_PROBE = 3;

    public static final int NUM_8BALL = 23;
    public static final int NUM_9BALL = 9;
    public static final int SAFE_MASK_8BALL = 63; // bits 0..5 (100..20K)
    public static final int CHEAP_BURN_MASK_8BALL = 15; // bits 0..3 (100, 200, 1K, 5K -> fees 50..2.5K)
    public static final int CHEAP_BURN_MASK_9BALL = 3;  // bits 0..1 (100, 500)

    // Verified prize pools from libcrashlytics.so @ 0x104394 (23 uint32s); 8-Ball entry fee = prize / 2
    public static final long[] PRIZES_8BALL = new long[] {
        100L, 200L, 1_000L, 5_000L, 15_000L, 20_000L,
        100_000L, 150_000L, 200_000L, 500_000L, 1_000_000L, 1_500_000L,
        2_000_000L, 5_000_000L, 8_000_000L, 10_000_000L, 15_000_000L, 20_000_000L,
        30_000_000L, 50_000_000L, 150_000_000L, 200_000_000L, 2_000_000_000L
    };

    public static final String[] LABELS_8BALL = new String[] {
        "100", "200", "1K", "5K", "15K", "20K",
        "100K", "150K", "200K", "500K", "1M", "1.5M",
        "2M", "5M", "8M", "10M", "15M", "20M",
        "30M", "50M", "150M", "200M", "2B"
    };

    // Verified 9-Ball entry fees from libcrashlytics.so @ 0x1043f0 (9 uint32s, NOT divided by 2)
    public static final long[] ENTRY_9BALL = new long[] {
        100L, 500L, 2_500L, 10_000L, 50_000L, 100_000L, 500_000L, 2_500_000L, 10_000_000L
    };

    public static final String[] LABELS_9BALL = new String[] {
        "9B-100", "9B-500", "9B-2.5K", "9B-10K", "9B-50K", "9B-100K", "9B-500K", "9B-2.5M", "9B-10M"
    };

    private static final double BREAK_DECAY = 0.94;
    private static final double TIER_DECAY = 0.92;
    private static final double DENIAL_EMA_ALPHA = 0.30;
    private static final double STRIKE_EMA_ALPHA = 0.25;
    private static final double DENIAL_QUARANTINE_THRESH = 0.38;

    private static final Random RNG = new Random();

    /** Output of a single table-steering decision. */
    public static final class Decision {
        public final int gameType;
        public final int tier;
        public final int mode;
        public final double pMyBreak;
        public final double expectedRoi;
        public final double effectiveRiskPct;
        public final String tierLabel;

        public Decision(int gameType, int tier, int mode, double pMyBreak,
                        double expectedRoi, double effectiveRiskPct, String tierLabel) {
            this.gameType = gameType;
            this.tier = tier;
            this.mode = mode;
            this.pMyBreak = pMyBreak;
            this.expectedRoi = expectedRoi;
            this.effectiveRiskPct = effectiveRiskPct;
            this.tierLabel = tierLabel;
        }
    }

    /** Per-game-type (8-Ball vs 9-Ball) online state. */
    private static final class ModeState {
        final int numTiers;
        // Bayesian alternation posteriors: prior (4.0, 1.0) -> P(alternate) = 0.80
        double altAfterMyA = 4.0;
        double altAfterMyB = 1.0;
        double altAfterOppA = 4.0;
        double altAfterOppB = 1.0;
        int breakTransitions = 0;

        int lastBreak = GameMemoryProbe.BREAK_UNKNOWN;
        int provisionalBreak = GameMemoryProbe.BREAK_UNKNOWN;
        int totalMatches = 0;
        int lastTier = -1;
        int prevTier = -1;
        int lastDecisionMode = MODE_PROBE;
        int consecutiveBurns = 0;

        // Meta-adaptation: tracks how well our Strike bets are performing
        double strikeWinEma = 0.65;
        int strikeMatches = 0;
        int denialsObserved = 0;

        // Per-tier conditional win posteriors & toxicity tracking
        final double[] winMyA;
        final double[] winMyB;
        final double[] winOppA;
        final double[] winOppB;
        final double[] denialEma;
        final int[] tierPlays;
        final int[] quarantineUntil;

        ModeState(int n) {
            this.numTiers = n;
            this.winMyA = new double[n];
            this.winMyB = new double[n];
            this.winOppA = new double[n];
            this.winOppB = new double[n];
            this.denialEma = new double[n];
            this.tierPlays = new int[n];
            this.quarantineUntil = new int[n];
            initPriors();
        }

        void initPriors() {
            altAfterMyA = 4.0;
            altAfterMyB = 1.0;
            altAfterOppA = 4.0;
            altAfterOppB = 1.0;
            breakTransitions = 0;
            lastBreak = GameMemoryProbe.BREAK_UNKNOWN;
            provisionalBreak = GameMemoryProbe.BREAK_UNKNOWN;
            totalMatches = 0;
            lastTier = -1;
            prevTier = -1;
            lastDecisionMode = MODE_PROBE;
            consecutiveBurns = 0;
            strikeWinEma = 0.65;
            strikeMatches = 0;
            denialsObserved = 0;

            for (int i = 0; i < numTiers; i++) {
                // Realistic weak priors: AimKing + our break ~72%; opp break harder at higher tiers
                winMyA[i] = 2.9;
                winMyB[i] = 1.1;
                double oppPriorWin = (numTiers == NUM_8BALL && i >= 12) ? 0.25 : 0.36;
                winOppA[i] = 4.0 * oppPriorWin;
                winOppB[i] = 4.0 * (1.0 - oppPriorWin);
                denialEma[i] = (numTiers == NUM_8BALL && i >= 13) ? 0.14 : 0.05;
                tierPlays[i] = 0;
                quarantineUntil[i] = 0;
            }
        }
    }

    private static final ModeState STATE_8BALL = new ModeState(NUM_8BALL);
    private static final ModeState STATE_9BALL = new ModeState(NUM_9BALL);
    private static boolean loaded = false;
    private static volatile long cachedMtime = -1L;
    private static volatile long lastStatMs = 0L;
    private static volatile Decision lastDecision = null;
    private static volatile int hudGameType = GAME_8BALL;
    private static volatile int hudMode = MODE_PROBE;
    private static volatile int hudTier = -1;
    private static volatile double hudPBreak = 0.50;
    private static volatile double hudRiskPct = 12.0;

    private SmartAutoQueueBrain() {}

    public static synchronized void setSeedForTest(long seed) {
        RNG.setSeed(seed);
    }

    public static synchronized void resetForTest() {
        loaded = false;
        cachedMtime = -1L;
        lastStatMs = 0L;
        STATE_8BALL.initPriors();
        STATE_9BALL.initPriors();
        lastDecision = null;
        hudGameType = GAME_8BALL;
        hudMode = MODE_PROBE;
        hudTier = -1;
        hudPBreak = 0.50;
        hudRiskPct = 12.0;
    }

    /** Clears all learned statistics and persists fresh priors. */
    public static synchronized void resetBrain() {
        loaded = true;
        STATE_8BALL.initPriors();
        STATE_9BALL.initPriors();
        lastDecision = null;
        hudMode = MODE_PROBE;
        hudTier = -1;
        hudPBreak = 0.50;
        hudRiskPct = 12.0;
        save();
    }

    /** Resets only short-term break-cycle state (e.g. when switching accounts). */
    public static synchronized void resetBreakCycle() {
        ensureLoaded();
        STATE_8BALL.lastBreak = GameMemoryProbe.BREAK_UNKNOWN;
        STATE_8BALL.provisionalBreak = GameMemoryProbe.BREAK_UNKNOWN;
        STATE_8BALL.consecutiveBurns = 0;
        STATE_9BALL.lastBreak = GameMemoryProbe.BREAK_UNKNOWN;
        STATE_9BALL.provisionalBreak = GameMemoryProbe.BREAK_UNKNOWN;
        STATE_9BALL.consecutiveBurns = 0;
        save();
    }

    private static ModeState stateOf(int gameType) {
        return (gameType == GAME_9BALL) ? STATE_9BALL : STATE_8BALL;
    }

    public static long entryFee(int gameType, int tier) {
        if (gameType == GAME_9BALL) {
            if (tier < 0 || tier >= NUM_9BALL) return ENTRY_9BALL[0];
            return ENTRY_9BALL[tier];
        }
        if (tier < 0 || tier >= NUM_8BALL) return PRIZES_8BALL[0] / 2L;
        return PRIZES_8BALL[tier] / 2L;
    }

    public static String tierLabel(int gameType, int tier) {
        if (gameType == GAME_9BALL) {
            if (tier < 0 || tier >= NUM_9BALL) return "9B-?";
            return LABELS_9BALL[tier];
        }
        if (tier < 0 || tier >= NUM_8BALL) return "?";
        return LABELS_8BALL[tier];
    }

    /** Maps observed |coinDelta| on match entry to the exact verified table index (-1 if no match). */
    public static int identifyTierFromFee(long absDelta, int gameType) {
        if (absDelta <= 0L) return -1;
        int n = (gameType == GAME_9BALL) ? NUM_9BALL : NUM_8BALL;
        int bestIdx = -1;
        double bestRelErr = 0.035; // allow up to 3.5% tolerance for VIP/club rounding
        for (int i = 0; i < n; i++) {
            long fee = entryFee(gameType, i);
            if (absDelta == fee) return i;
            double rel = Math.abs((double) absDelta - (double) fee) / (double) fee;
            if (rel < bestRelErr) {
                bestRelErr = rel;
                bestIdx = i;
            }
        }
        return bestIdx;
    }

    /** Maps GameManager->_serverPot (+0x670) directly to exact verified table index (-1 if unknown). */
    public static int identifyTierFromServerPot(int serverPot, int gameType) {
        if (serverPot <= 0) return -1;
        long pot = (long) serverPot;
        int n = (gameType == GAME_9BALL) ? NUM_9BALL : NUM_8BALL;
        for (int i = 0; i < n; i++) {
            long expectedPot = (gameType == GAME_9BALL) ? (ENTRY_9BALL[i] * 2L) : PRIZES_8BALL[i];
            if (pot == expectedPot) return i;
        }
        return -1;
    }

    /** Sets provisional break observed live during an active match so lobby steering reacts immediately. */
    public static synchronized void setProvisionalBreak(int gameType, int breakSide) {
        ensureLoaded();
        if (breakSide == GameMemoryProbe.BREAK_OURS || breakSide == GameMemoryProbe.BREAK_OPPONENT) {
            stateOf(gameType).provisionalBreak = breakSide;
        }
    }

    /** Computes Bayesian posterior P(next match is OUR break) using observed alternation accuracy. */
    public static synchronized double predictNextMyBreakProb(int gameType) {
        ensureLoaded();
        ModeState st = stateOf(gameType);
        int refBreak = (st.provisionalBreak != GameMemoryProbe.BREAK_UNKNOWN)
                ? st.provisionalBreak : st.lastBreak;
        if (refBreak == GameMemoryProbe.BREAK_OPPONENT) {
            return clamp(st.altAfterOppA / (st.altAfterOppA + st.altAfterOppB), 0.03, 0.97);
        }
        if (refBreak == GameMemoryProbe.BREAK_OURS) {
            double pOppNext = st.altAfterMyA / (st.altAfterMyA + st.altAfterMyB);
            return clamp(1.0 - pOppNext, 0.03, 0.97);
        }
        return 0.50;
    }

    /** Returns combined empirical alternation probability (0..100%) for UI HUD. */
    public static synchronized int getBreakAltPct(int gameType) {
        reload(false);
        ModeState st = stateOf(gameType);
        double a = st.altAfterMyA + st.altAfterOppA;
        double b = st.altAfterMyB + st.altAfterOppB;
        return (int) Math.round(100.0 * a / (a + b));
    }

    public static synchronized int getDenialsObserved(int gameType) {
        reload(false);
        return stateOf(gameType).denialsObserved;
    }

    public static synchronized int getQuarantinedCount(int gameType) {
        reload(false);
        ModeState st = stateOf(gameType);
        int c = 0;
        for (int i = 0; i < st.numTiers; i++) {
            if (st.quarantineUntil[i] > st.totalMatches) c++;
        }
        return c;
    }

    public static synchronized Decision getLastDecision() {
        return lastDecision;
    }

    public static synchronized String getHudSummary(int gameType) {
        reload(false);
        int gt = (hudTier >= 0) ? hudGameType : gameType;
        int altPct = getBreakAltPct(gt);
        int denials = stateOf(gt).denialsObserved;
        if (hudTier < 0) {
            double pBrk = predictNextMyBreakProb(gt);
            return "AI Ready  |  NextBrk: " + Math.round(pBrk * 100.0) + "%  |  Alt: " + altPct + "%";
        }
        String modeTag = (hudMode == MODE_STRIKE) ? "STRIKE"
                : ((hudMode == MODE_SHIELD) ? "SHIELD" : "PROBE");
        return modeTag + " -> " + tierLabel(gt, hudTier)
                + "  |  Brk: " + Math.round(hudPBreak * 100.0) + "%"
                + "  |  Alt: " + altPct + "%"
                + "  |  Den: " + denials;
    }

    /**
     * Records a completed match and updates all online Bayesian & EV estimators.
     *
     * @param gameType         GAME_8BALL or GAME_9BALL
     * @param tier             exact table index played (0..22 or 0..8)
     * @param won              whether local player won
     * @param gotBreak         BREAK_OURS (+1), BREAK_OPPONENT (-1), or BREAK_UNKNOWN (0)
     * @param wasDenial        true if opponent broke and ran out with myTurns == 0
     * @param suspectedCheater true if fast denial or rapid cheater loss
     * @param decisionMode     MODE_STRIKE / MODE_SHIELD / MODE_PROBE when this match was queued
     */
    public static synchronized void recordMatch(
            int gameType,
            int tier,
            boolean won,
            int gotBreak,
            boolean wasDenial,
            boolean suspectedCheater,
            int decisionMode) {
        ensureLoaded();
        ModeState st = stateOf(gameType);
        if (tier < 0 || tier >= st.numTiers) tier = 0;

        // 1. Update Bayesian break-cycle alternation model (exponentially decayed for non-stationarity)
        if (gotBreak != GameMemoryProbe.BREAK_UNKNOWN) {
            if (st.lastBreak == GameMemoryProbe.BREAK_OURS) {
                st.altAfterMyA = st.altAfterMyA * BREAK_DECAY + (gotBreak == GameMemoryProbe.BREAK_OPPONENT ? 1.0 : 0.0);
                st.altAfterMyB = st.altAfterMyB * BREAK_DECAY + (gotBreak == GameMemoryProbe.BREAK_OURS ? 1.0 : 0.0);
                st.breakTransitions++;
            } else if (st.lastBreak == GameMemoryProbe.BREAK_OPPONENT) {
                st.altAfterOppA = st.altAfterOppA * BREAK_DECAY + (gotBreak == GameMemoryProbe.BREAK_OURS ? 1.0 : 0.0);
                st.altAfterOppB = st.altAfterOppB * BREAK_DECAY + (gotBreak == GameMemoryProbe.BREAK_OPPONENT ? 1.0 : 0.0);
                st.breakTransitions++;
            }
            st.lastBreak = gotBreak;
        }
        st.provisionalBreak = GameMemoryProbe.BREAK_UNKNOWN;

        // 2. Update per-tier conditional win posteriors (separate P(Win|MyBreak) vs P(Win|OppBreak))
        if (gotBreak == GameMemoryProbe.BREAK_OURS) {
            st.winMyA[tier] = st.winMyA[tier] * TIER_DECAY + (won ? 1.0 : 0.0);
            st.winMyB[tier] = st.winMyB[tier] * TIER_DECAY + (won ? 0.0 : 1.0);
        } else if (gotBreak == GameMemoryProbe.BREAK_OPPONENT) {
            st.winOppA[tier] = st.winOppA[tier] * TIER_DECAY + (won ? 1.0 : 0.0);
            st.winOppB[tier] = st.winOppB[tier] * TIER_DECAY + (won ? 0.0 : 1.0);
        } else {
            // Unknown break: split weight gently across both conditionals
            st.winMyA[tier] = st.winMyA[tier] * 0.96 + (won ? 0.5 : 0.0);
            st.winMyB[tier] = st.winMyB[tier] * 0.96 + (won ? 0.0 : 0.5);
            st.winOppA[tier] = st.winOppA[tier] * 0.96 + (won ? 0.5 : 0.0);
            st.winOppB[tier] = st.winOppB[tier] * 0.96 + (won ? 0.0 : 0.5);
        }

        // 3. Update exact denial / cheater toxicity EMA
        boolean toxicEvent = wasDenial || suspectedCheater;
        if (wasDenial) {
            st.denialsObserved++;
        }
        st.denialEma[tier] = (1.0 - DENIAL_EMA_ALPHA) * st.denialEma[tier]
                + DENIAL_EMA_ALPHA * (toxicEvent ? 1.0 : 0.0);

        st.tierPlays[tier]++;
        st.totalMatches++;
        st.prevTier = st.lastTier;
        st.lastTier = tier;

        // 4. Update Strike meta-controller & burn counter
        if (decisionMode == MODE_SHIELD) {
            st.consecutiveBurns++;
        } else {
            st.consecutiveBurns = 0;
        }
        if (decisionMode == MODE_STRIKE) {
            st.strikeMatches++;
            st.strikeWinEma = (1.0 - STRIKE_EMA_ALPHA) * st.strikeWinEma
                    + STRIKE_EMA_ALPHA * (won ? 1.0 : 0.0);
        }

        // 5. Self-protecting quarantine: ban toxic/bleeding tiers for 6..10 matches
        double pWinMy = st.winMyA[tier] / (st.winMyA[tier] + st.winMyB[tier]);
        boolean heavyDenials = st.denialEma[tier] >= DENIAL_QUARANTINE_THRESH;
        boolean bleedingOwnBreak = st.tierPlays[tier] >= 3 && pWinMy < 0.42;
        if (heavyDenials || bleedingOwnBreak) {
            int duration = heavyDenials ? 8 : 6;
            int until = st.totalMatches + duration;
            if (until > st.quarantineUntil[tier]) {
                st.quarantineUntil[tier] = until;
            }
        }

        save();
    }

    /**
     * Computes the optimal next table decision given current bankroll, break probability,
     * per-tier learned win/denial posteriors, user mask, and stealth state.
     */
    public static synchronized Decision decide(
            int gameType,
            int userMask,
            long coins,
            int userCoinPct,
            boolean safeLowMid,
            boolean hotHour,
            boolean breakTrickOn,
            boolean burnCheapOn,
            int baseRiskPct,
            long sessionPeakCoins,
            int winStreak,
            int lossStreak) {
        ensureLoaded();
        ModeState st = stateOf(gameType);
        int n = st.numTiers;
        int fullMask = (1 << n) - 1;

        int allowedMask = userMask & fullMask;
        if (allowedMask == 0) allowedMask = fullMask;
        if (safeLowMid && gameType == GAME_8BALL) {
            int clamped = allowedMask & SAFE_MASK_8BALL;
            allowedMask = (clamped != 0) ? clamped : SAFE_MASK_8BALL;
        }
        if (userCoinPct <= 0 || userCoinPct > 100) userCoinPct = 100;
        if (baseRiskPct < 2) baseRiskPct = 6;
        if (baseRiskPct > 50) baseRiskPct = 50;

        double pMyBreak = predictNextMyBreakProb(gameType);

        // Self-healing dynamic risk multiplier (Fractional-Kelly adaptation)
        double riskMult = 1.0;
        if (lossStreak >= 2) riskMult *= 0.40;
        else if (lossStreak == 1) riskMult *= 0.65;

        if (sessionPeakCoins > 0L && coins > 0L && coins < sessionPeakCoins) {
            double dd = (double) (sessionPeakCoins - coins) / (double) sessionPeakCoins;
            if (dd >= 0.20) riskMult *= 0.45;
            else if (dd >= 0.10) riskMult *= 0.70;
        }

        if (st.strikeMatches >= 4) {
            if (st.strikeWinEma < 0.45) riskMult *= 0.50;
            else if (st.strikeWinEma < 0.55) riskMult *= 0.75;
            else if (st.strikeWinEma >= 0.72 && winStreak >= 1) riskMult *= 1.15;
        }

        if (hotHour) {
            riskMult *= 0.45;
        }

        double effectiveRiskPct = clamp(baseRiskPct * riskMult, 1.5, Math.min((double) userCoinPct, 40.0));

        // Choose tactical mode: SHIELD (absorb Opp Break cheaply) vs STRIKE (press Our Break) vs PROBE
        int mode;
        if (breakTrickOn && pMyBreak <= 0.38 && st.consecutiveBurns < 2) {
            mode = MODE_SHIELD;
        } else if ((breakTrickOn && pMyBreak >= 0.62) || (!breakTrickOn && pMyBreak >= 0.45)) {
            mode = MODE_STRIKE;
        } else {
            mode = MODE_PROBE;
            effectiveRiskPct = Math.min(effectiveRiskPct * 0.38, 4.5);
        }

        Decision out;
        if (mode == MODE_SHIELD) {
            out = pickShieldTier(gameType, st, allowedMask, coins, userCoinPct, burnCheapOn, pMyBreak, effectiveRiskPct);
        } else {
            out = pickEvTier(gameType, st, allowedMask, coins, userCoinPct, hotHour, mode, pMyBreak, effectiveRiskPct);
        }

        st.lastDecisionMode = out.mode;
        lastDecision = out;
        boolean hudChanged = (hudGameType != out.gameType || hudMode != out.mode || hudTier != out.tier);
        hudGameType = out.gameType;
        hudMode = out.mode;
        hudTier = out.tier;
        hudPBreak = out.pMyBreak;
        hudRiskPct = out.effectiveRiskPct;
        if (hudChanged) {
            save();
        }
        return out;
    }

    private static Decision pickShieldTier(
            int gameType,
            ModeState st,
            int allowedMask,
            long coins,
            int userCoinPct,
            boolean burnCheapOn,
            double pMyBreak,
            double effectiveRiskPct) {
        int n = st.numTiers;
        int burnMask;
        if (burnCheapOn) {
            burnMask = (gameType == GAME_9BALL) ? CHEAP_BURN_MASK_9BALL : CHEAP_BURN_MASK_8BALL;
        } else {
            // Lowest 2 bits inside user's own selected mask
            burnMask = 0;
            int found = 0;
            for (int i = 0; i < n && found < 2; i++) {
                if ((allowedMask & (1 << i)) != 0) {
                    burnMask |= (1 << i);
                    found++;
                }
            }
            if (burnMask == 0) burnMask = 1;
        }

        long maxUserFee = (coins > 0L) ? Math.max(50L, (coins * (long) userCoinPct) / 100L) : Long.MAX_VALUE;
        int bestTier = -1;
        double bestScore = -1e18;
        int cheapestAffordable = -1;

        for (int i = 0; i < n; i++) {
            if ((burnMask & (1 << i)) == 0) continue;
            long fee = entryFee(gameType, i);
            if (coins > 0L && fee > maxUserFee) continue;
            if (cheapestAffordable < 0) cheapestAffordable = i;

            // Prefer ultra-cheap tables with light anti-repeat jitter so we don't spam 100 identically
            double costPenalty = Math.log10(Math.max(50.0, (double) fee));
            double score = 10.0 - 1.2 * costPenalty - 2.0 * st.denialEma[i];
            if (i == st.lastTier) score -= 1.8;
            if (i == st.prevTier) score -= 0.6;
            if (st.quarantineUntil[i] > st.totalMatches) score -= 2.5;
            score += RNG.nextDouble() * 0.65;
            if (score > bestScore) {
                bestScore = score;
                bestTier = i;
            }
        }

        if (bestTier < 0) {
            bestTier = (cheapestAffordable >= 0) ? cheapestAffordable : lowestSetBit(allowedMask, n);
        }
        double roi = computeExpectedRoi(st, bestTier, pMyBreak);
        return new Decision(gameType, bestTier, MODE_SHIELD, pMyBreak, roi, effectiveRiskPct,
                tierLabel(gameType, bestTier));
    }

    private static Decision pickEvTier(
            int gameType,
            ModeState st,
            int allowedMask,
            long coins,
            int userCoinPct,
            boolean hotHour,
            int mode,
            double pMyBreak,
            double effectiveRiskPct) {
        int n = st.numTiers;
        long maxUserFee = (coins > 0L) ? Math.max(50L, (coins * (long) userCoinPct) / 100L) : Long.MAX_VALUE;
        long maxSmartFee = (coins > 0L)
                ? Math.max(50L, Math.round((double) coins * (effectiveRiskPct / 100.0)))
                : Long.MAX_VALUE;
        long feeLimit = Math.min(maxUserFee, maxSmartFee);

        // During locally observed hot cheater hours, cap 8-Ball entry fee <= 250K (500K table)
        if (hotHour && gameType == GAME_8BALL && feeLimit > 250_000L) {
            feeLimit = 250_000L;
        }

        // First collect affordable clean candidates; fallback to cheapest affordable if bankroll is tiny
        boolean anyClean = false;
        int cheapestInMask = -1;
        for (int i = 0; i < n; i++) {
            if ((allowedMask & (1 << i)) == 0) continue;
            long fee = entryFee(gameType, i);
            if (coins > 0L && fee > maxUserFee) continue;
            if (cheapestInMask < 0) cheapestInMask = i;
            if (fee <= feeLimit && st.quarantineUntil[i] <= st.totalMatches) {
                anyClean = true;
            }
        }

        int best1 = -1, best2 = -1;
        double u1 = -1e18, u2 = -1e18;
        double roi1 = 0.0, roi2 = 0.0;

        for (int i = 0; i < n; i++) {
            if ((allowedMask & (1 << i)) == 0) continue;
            long fee = entryFee(gameType, i);
            if (coins > 0L && fee > feeLimit) continue;
            if (anyClean && st.quarantineUntil[i] > st.totalMatches) continue;

            double roi = computeExpectedRoi(st, i, pMyBreak);
            // Discounted UCB1 exploration bonus encourages re-testing unvisited/recovered tables
            double ucb = 0.07 * Math.sqrt(Math.log(st.totalMatches + 2.0) / (st.tierPlays[i] + 1.0));
            double adjRoi = roi + ucb;

            double util;
            if (adjRoi > 0.02) {
                // Concave CRRA risk-adjusted utility: strongly rewards larger positive-EV stakes
                // without recklessly jumping over a proven high-win-rate table.
                util = Math.pow((double) fee, 0.72) * adjRoi;
                // Natural anti-repetition damping (prevents hammering 1 identical table 10x in a row)
                if (i == st.lastTier) util *= 0.78;
                if (i == st.lastTier && i == st.prevTier) util *= 0.55;
            } else {
                // Negative-EV regime: minimize coin exposure (cheapest / least negative ROI wins)
                util = adjRoi - 0.15 * Math.log10(Math.max(50.0, (double) fee));
            }

            if (util > u1) {
                best2 = best1; u2 = u1; roi2 = roi1;
                best1 = i; u1 = util; roi1 = roi;
            } else if (util > u2) {
                best2 = i; u2 = util; roi2 = roi;
            }
        }

        int chosen = best1;
        double chosenRoi = roi1;
        if (chosen < 0) {
            chosen = (cheapestInMask >= 0) ? cheapestInMask : lowestSetBit(allowedMask, n);
            chosenRoi = computeExpectedRoi(st, chosen, pMyBreak);
        } else if (best2 >= 0 && u1 > 0.0 && u2 >= u1 * 0.68) {
            // Natural top-2 mixing (~75% best / ~25% close runner-up) for stealth & exploration
            if (RNG.nextDouble() < 0.25) {
                chosen = best2;
                chosenRoi = roi2;
            }
        }

        return new Decision(gameType, chosen, mode, pMyBreak, chosenRoi, effectiveRiskPct,
                tierLabel(gameType, chosen));
    }

    private static double computeExpectedRoi(ModeState st, int tier, double pMyBreak) {
        double pWinMy = st.winMyA[tier] / (st.winMyA[tier] + st.winMyB[tier]);
        double pWinOpp = st.winOppA[tier] / (st.winOppA[tier] + st.winOppB[tier]);
        double pWin = pMyBreak * pWinMy + (1.0 - pMyBreak) * pWinOpp;
        double denialPenalty = 0.35 * (1.0 - pMyBreak) * st.denialEma[tier];
        return (2.0 * pWin - 1.0) - denialPenalty;
    }

    private static int lowestSetBit(int mask, int n) {
        for (int i = 0; i < n; i++) {
            if ((mask & (1 << i)) != 0) return i;
        }
        return 0;
    }

    private static double clamp(double v, double lo, double hi) {
        return v < lo ? lo : (v > hi ? hi : v);
    }

    // --- Persistence (atomic .tmp -> rename in StealthConfig.getBaseDir()) ---

    private static File brainFile() {
        return new File(StealthConfig.getBaseDir(), "aq_brain_v20.properties");
    }

    private static synchronized void ensureLoaded() {
        if (!loaded) {
            reload(true);
        }
    }

    public static synchronized long getCachedMtime() {
        return cachedMtime;
    }

    /** Cross-process mtime-cached reload so :lbcore UI stays in sync with 8BP process. */
    public static synchronized boolean reload(boolean force) {
        return reloadAt(force, System.currentTimeMillis());
    }

    /** Clock-injectable cross-process mtime-cached reload; returns true if disk file changed. */
    public static synchronized boolean reloadAt(boolean force, long now) {
        if (!force && loaded && (now - lastStatMs) < 2500L && cachedMtime != -1L) {
            return false;
        }
        lastStatMs = now;
        loaded = true;
        File f = brainFile();
        if (!f.exists()) {
            cachedMtime = 0L;
            return false;
        }
        long mt = f.lastModified();
        if (!force && mt == cachedMtime) {
            return false;
        }
        BufferedReader br = null;
        try {
            br = new BufferedReader(new FileReader(f));
            String line;
            while ((line = br.readLine()) != null) {
                line = line.trim();
                if (line.length() == 0 || line.startsWith("#")) continue;
                int eq = line.indexOf('=');
                if (eq <= 0) continue;
                String k = line.substring(0, eq).trim();
                String v = line.substring(eq + 1).trim();
                if (k.startsWith("g8.")) {
                    applyKey(STATE_8BALL, k.substring(3), v);
                } else if (k.startsWith("g9.")) {
                    applyKey(STATE_9BALL, k.substring(3), v);
                } else if ("hud.gt".equals(k)) {
                    hudGameType = Integer.parseInt(v);
                } else if ("hud.mode".equals(k)) {
                    hudMode = Integer.parseInt(v);
                } else if ("hud.tier".equals(k)) {
                    hudTier = Integer.parseInt(v);
                } else if ("hud.pBrk".equals(k)) {
                    hudPBreak = clamp(Double.parseDouble(v), 0.0, 1.0);
                } else if ("hud.risk".equals(k)) {
                    hudRiskPct = clamp(Double.parseDouble(v), 1.0, 50.0);
                }
            }
            cachedMtime = mt;
            return true;
        } catch (Throwable ignored) {
            return false;
        } finally {
            try { if (br != null) br.close(); } catch (Throwable ignored) {}
        }
    }

    private static void applyKey(ModeState st, String k, String v) {
        try {
            if ("altMyA".equals(k)) st.altAfterMyA = Math.max(0.2, Double.parseDouble(v));
            else if ("altMyB".equals(k)) st.altAfterMyB = Math.max(0.2, Double.parseDouble(v));
            else if ("altOppA".equals(k)) st.altAfterOppA = Math.max(0.2, Double.parseDouble(v));
            else if ("altOppB".equals(k)) st.altAfterOppB = Math.max(0.2, Double.parseDouble(v));
            else if ("brkTr".equals(k)) st.breakTransitions = Integer.parseInt(v);
            else if ("lastBrk".equals(k)) st.lastBreak = Integer.parseInt(v);
            else if ("matches".equals(k)) st.totalMatches = Integer.parseInt(v);
            else if ("lastTier".equals(k)) st.lastTier = Integer.parseInt(v);
            else if ("prevTier".equals(k)) st.prevTier = Integer.parseInt(v);
            else if ("burns".equals(k)) st.consecutiveBurns = Integer.parseInt(v);
            else if ("stkEma".equals(k)) st.strikeWinEma = clamp(Double.parseDouble(v), 0.05, 0.99);
            else if ("stkN".equals(k)) st.strikeMatches = Integer.parseInt(v);
            else if ("denials".equals(k)) st.denialsObserved = Integer.parseInt(v);
            else if ("winMyA".equals(k)) parseDoubleCsv(v, st.winMyA, 0.1);
            else if ("winMyB".equals(k)) parseDoubleCsv(v, st.winMyB, 0.1);
            else if ("winOppA".equals(k)) parseDoubleCsv(v, st.winOppA, 0.1);
            else if ("winOppB".equals(k)) parseDoubleCsv(v, st.winOppB, 0.1);
            else if ("denEma".equals(k)) parseDoubleCsv(v, st.denialEma, 0.0);
            else if ("plays".equals(k)) parseIntCsv(v, st.tierPlays);
            else if ("quar".equals(k)) parseIntCsv(v, st.quarantineUntil);
        } catch (Throwable ignored) {}
    }

    public static synchronized void save() {
        FileOutputStream o = null;
        try {
            File dir = new File(StealthConfig.getBaseDir());
            if (!dir.exists()) dir.mkdirs();
            StringBuilder sb = new StringBuilder(2048);
            sb.append("# AimKing v20 Smart AutoQueue Brain Persistent State\n");
            sb.append("hud.gt=").append(hudGameType).append('\n');
            sb.append("hud.mode=").append(hudMode).append('\n');
            sb.append("hud.tier=").append(hudTier).append('\n');
            sb.append("hud.pBrk=").append(r3(hudPBreak)).append('\n');
            sb.append("hud.risk=").append(r3(hudRiskPct)).append('\n');
            appendState(sb, "g8.", STATE_8BALL);
            appendState(sb, "g9.", STATE_9BALL);

            File target = brainFile();
            File tmp = new File(dir, "aq_brain_v20.properties.tmp");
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
            lastStatMs = System.currentTimeMillis();
        } catch (Throwable ignored) {
        } finally {
            try { if (o != null) o.close(); } catch (Throwable ignored) {}
        }
    }

    private static void appendState(StringBuilder sb, String p, ModeState st) {
        sb.append(p).append("altMyA=").append(r3(st.altAfterMyA)).append('\n');
        sb.append(p).append("altMyB=").append(r3(st.altAfterMyB)).append('\n');
        sb.append(p).append("altOppA=").append(r3(st.altAfterOppA)).append('\n');
        sb.append(p).append("altOppB=").append(r3(st.altAfterOppB)).append('\n');
        sb.append(p).append("brkTr=").append(st.breakTransitions).append('\n');
        sb.append(p).append("lastBrk=").append(st.lastBreak).append('\n');
        sb.append(p).append("matches=").append(st.totalMatches).append('\n');
        sb.append(p).append("lastTier=").append(st.lastTier).append('\n');
        sb.append(p).append("prevTier=").append(st.prevTier).append('\n');
        sb.append(p).append("burns=").append(st.consecutiveBurns).append('\n');
        sb.append(p).append("stkEma=").append(r3(st.strikeWinEma)).append('\n');
        sb.append(p).append("stkN=").append(st.strikeMatches).append('\n');
        sb.append(p).append("denials=").append(st.denialsObserved).append('\n');
        sb.append(p).append("winMyA=").append(fmtDoubles(st.winMyA)).append('\n');
        sb.append(p).append("winMyB=").append(fmtDoubles(st.winMyB)).append('\n');
        sb.append(p).append("winOppA=").append(fmtDoubles(st.winOppA)).append('\n');
        sb.append(p).append("winOppB=").append(fmtDoubles(st.winOppB)).append('\n');
        sb.append(p).append("denEma=").append(fmtDoubles(st.denialEma)).append('\n');
        sb.append(p).append("plays=").append(fmtInts(st.tierPlays)).append('\n');
        sb.append(p).append("quar=").append(fmtInts(st.quarantineUntil)).append('\n');
    }

    private static double r3(double v) {
        return Math.round(v * 1000.0) / 1000.0;
    }

    private static String fmtDoubles(double[] a) {
        StringBuilder sb = new StringBuilder(a.length * 7);
        for (int i = 0; i < a.length; i++) {
            if (i > 0) sb.append(',');
            sb.append(r3(a[i]));
        }
        return sb.toString();
    }

    private static String fmtInts(int[] a) {
        StringBuilder sb = new StringBuilder(a.length * 4);
        for (int i = 0; i < a.length; i++) {
            if (i > 0) sb.append(',');
            sb.append(a[i]);
        }
        return sb.toString();
    }

    private static void parseDoubleCsv(String csv, double[] dst, double minVal) {
        String[] parts = csv.split(",");
        int n = Math.min(dst.length, parts.length);
        for (int i = 0; i < n; i++) {
            double v = Double.parseDouble(parts[i].trim());
            if (!Double.isNaN(v) && !Double.isInfinite(v)) {
                dst[i] = Math.max(minVal, v);
            }
        }
    }

    private static void parseIntCsv(String csv, int[] dst) {
        String[] parts = csv.split(",");
        int n = Math.min(dst.length, parts.length);
        for (int i = 0; i < n; i++) {
            dst[i] = Math.max(0, Integer.parseInt(parts[i].trim()));
        }
    }
}
