package com.akfree;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.util.ArrayList;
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
    // Verified from libcrashlytics.so @ 0x585cc8: 16 standard unlocked 8-Ball tiers (M1..M17).
    // Excludes the 7 special/Pro/Event tiers (bit 4 M95/15K, bit 7 M28/150K, bit 11 M96/1.5M,
    // bit 16 M97/15M, bit 20 M29/150M, bit 21 M716/200M, bit 22 M717/2B) that trigger
    // "Selected tables are not unlocked for this account" when selected on standard accounts.
    public static final int REGULAR_MASK_8BALL = 0x000EF76F;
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
    private static final double BREAK_DECAY_FAST = 0.76;
    // Policy gate: four adjacent, observed break transitions before steering on a prediction.
    // This is not a Miniclip/server threshold; UNKNOWN observations break adjacency.
    private static final int MIN_BREAK_TRANSITIONS = 4;
    private static final double UNKNOWN_BREAK_PROB = 0.50;
    public static final int TIER_VETO = -1;
    private static final String NO_VALID_TABLE = "NO VALID TABLE";
    private static final double TIER_DECAY = 0.92;
    private static final double IDLE_DENIAL_RELAX = 0.04;
    private static final double IDLE_WIN_RELAX = 0.025;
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
        // Bayesian alternation posteriors: slow (0.94 decay) + fast short-window (0.76 decay) for rapid regime-switch detection
        double altAfterMyA = 4.0;
        double altAfterMyB = 1.0;
        double altAfterOppA = 4.0;
        double altAfterOppB = 1.0;
        double fastAltMyA = 2.0;
        double fastAltMyB = 0.5;
        double fastAltOppA = 2.0;
        double fastAltOppB = 0.5;
        int breakTransitions = 0;
        int breakChain = 0;

        int lastBreak = GameMemoryProbe.BREAK_UNKNOWN;
        int provisionalBreak = GameMemoryProbe.BREAK_UNKNOWN;
        int totalMatches = 0;
        int lastTier = -1;
        int prevTier = -1;
        int lastDecisionMode = MODE_PROBE;
        int lastRecordedMode = MODE_PROBE;
        int consecutiveBurns = 0;

        // Meta-adaptation: tracks how well our Strike bets are performing
        double strikeWinEma = 0.65;
        int strikeMatches = 0;
        int denialsObserved = 0;

        // v21 UEBA 20-match rolling bit-windows (bit 0 = most recent match)
        int ringCount20 = 0;
        int winRing20 = 0;
        int denialRing20 = 0;
        int ownRunoutRing20 = 0;
        int fastLossRing20 = 0;
        int slowQueueRing20 = 0;

        // v21 True 24xN (Hour x Tier) cheater-density heatmap
        final short[][] hrTierPlays;
        final short[][] hrTierCheats;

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
            this.hrTierPlays = new short[24][n];
            this.hrTierCheats = new short[24][n];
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
            fastAltMyA = 2.0;
            fastAltMyB = 0.5;
            fastAltOppA = 2.0;
            fastAltOppB = 0.5;
            breakTransitions = 0;
            breakChain = 0;
            lastBreak = GameMemoryProbe.BREAK_UNKNOWN;
            provisionalBreak = GameMemoryProbe.BREAK_UNKNOWN;
            totalMatches = 0;
            lastTier = -1;
            prevTier = -1;
            lastDecisionMode = MODE_PROBE;
            lastRecordedMode = MODE_PROBE;
            consecutiveBurns = 0;
            strikeWinEma = 0.65;
            strikeMatches = 0;
            denialsObserved = 0;
            ringCount20 = 0;
            winRing20 = 0;
            denialRing20 = 0;
            ownRunoutRing20 = 0;
            fastLossRing20 = 0;
            slowQueueRing20 = 0;
            for (int h = 0; h < 24; h++) {
                for (int i = 0; i < numTiers; i++) {
                    hrTierPlays[h][i] = 0;
                    hrTierCheats[h][i] = 0;
                }
            }

            for (int i = 0; i < numTiers; i++) {
                // Realistic weak priors: AimKing + our break ~72%; Berlin/50M+ (tier>=19) requires bank 8-ball & is Cheto-dense
                boolean bankEightTier = (numTiers == NUM_8BALL && i >= 19);
                winMyA[i] = bankEightTier ? 2.15 : 2.9;
                winMyB[i] = bankEightTier ? 1.85 : 1.1;
                double oppPriorWin = (numTiers == NUM_8BALL && i >= 12) ? (bankEightTier ? 0.18 : 0.25) : 0.36;
                winOppA[i] = 4.0 * oppPriorWin;
                winOppB[i] = 4.0 * (1.0 - oppPriorWin);
                denialEma[i] = bankEightTier ? 0.24 : ((numTiers == NUM_8BALL && i >= 13) ? 0.14 : 0.05);
                tierPlays[i] = 0;
                quarantineUntil[i] = 0;
            }
        }
    }

    private static final ModeState STATE_8BALL = new ModeState(NUM_8BALL);
    private static final ModeState STATE_9BALL = new ModeState(NUM_9BALL);
    private static boolean loaded = false;
    private static volatile int loadedSlot = 1;
    private static volatile long cachedMtime = -1L;
    private static volatile long lastStatMs = 0L;
    private static volatile Decision lastDecision = null;
    private static volatile int hudGameType = GAME_8BALL;
    private static volatile int hudMode = MODE_PROBE;
    private static volatile int hudTier = -1;
    private static volatile double hudPBreak = 0.50;
    private static volatile double hudRiskPct = 12.0;
    private static volatile int hudHeat = 0;
    private static volatile int hudShadowScore = 0;
    private static volatile int hudWr20 = -1;

    private SmartAutoQueueBrain() {}

    public static synchronized void setSeedForTest(long seed) {
        RNG.setSeed(seed);
    }

    public static synchronized void resetForTest() {
        loaded = false;
        loadedSlot = StealthConfig.getActiveSlot();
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
        hudHeat = 0;
        hudShadowScore = 0;
        hudWr20 = -1;
    }

    /** Cleanly switches in-memory brain state when the user changes Account Vault slot (Acc 1/2/3). */
    public static synchronized void onSlotChanged() {
        loaded = false;
        loadedSlot = StealthConfig.getActiveSlot();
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
        hudHeat = 0;
        hudShadowScore = 0;
        hudWr20 = -1;
        reloadAt(true, System.currentTimeMillis());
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
        hudHeat = 0;
        hudShadowScore = 0;
        hudWr20 = -1;
        save();
    }

    /** Resets only Shadow-Pool canary window (e.g. when user clears cooldown/break). */
    public static synchronized void clearShadowCanary() {
        ensureLoaded();
        STATE_8BALL.denialRing20 = 0;
        STATE_8BALL.fastLossRing20 = 0;
        STATE_8BALL.slowQueueRing20 = 0;
        STATE_9BALL.denialRing20 = 0;
        STATE_9BALL.fastLossRing20 = 0;
        STATE_9BALL.slowQueueRing20 = 0;
        hudShadowScore = 0;
        save();
    }

    /** Resets only short-term break-cycle state (e.g. when switching accounts). */
    public static synchronized void resetBreakCycle() {
        ensureLoaded();
        STATE_8BALL.lastBreak = GameMemoryProbe.BREAK_UNKNOWN;
        STATE_8BALL.provisionalBreak = GameMemoryProbe.BREAK_UNKNOWN;
        STATE_8BALL.breakChain = 0;
        STATE_8BALL.consecutiveBurns = 0;
        STATE_9BALL.lastBreak = GameMemoryProbe.BREAK_UNKNOWN;
        STATE_9BALL.provisionalBreak = GameMemoryProbe.BREAK_UNKNOWN;
        STATE_9BALL.breakChain = 0;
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

    private static double blendAltProb(double slowA, double slowB, double fastA, double fastB) {
        double pSlow = clamp(slowA / (slowA + slowB), 0.03, 0.97);
        double fastMass = fastA + fastB;
        if (fastMass < 2.2) return pSlow;
        double pFast = clamp(fastA / fastMass, 0.03, 0.97);
        double fastWeight = (Math.abs(pFast - pSlow) >= 0.12) ? 0.68 : 0.45;
        return clamp(fastWeight * pFast + (1.0 - fastWeight) * pSlow, 0.03, 0.97);
    }

    /** Computes Two-Speed Bayesian posterior P(next match is OUR break) using slow + fast alternation windows. */
    public static synchronized double predictNextMyBreakProb(int gameType) {
        ensureLoaded();
        if (!hasBreakPredictionEvidence(gameType)) return UNKNOWN_BREAK_PROB;
        ModeState st = stateOf(gameType);
        int refBreak = (st.provisionalBreak != GameMemoryProbe.BREAK_UNKNOWN)
                ? st.provisionalBreak : st.lastBreak;
        if (refBreak == GameMemoryProbe.BREAK_OPPONENT) {
            return blendAltProb(st.altAfterOppA, st.altAfterOppB, st.fastAltOppA, st.fastAltOppB);
        }
        if (refBreak == GameMemoryProbe.BREAK_OURS) {
            double pOppNext = blendAltProb(st.altAfterMyA, st.altAfterMyB, st.fastAltMyA, st.fastAltMyB);
            return clamp(1.0 - pOppNext, 0.03, 0.97);
        }
        return 0.50;
    }

    /** Returns combined empirical alternation probability (0..100%) for UI HUD. */
    public static synchronized int getBreakAltPct(int gameType) {
        reload(false);
        ModeState st = stateOf(gameType);
        if (!hasBreakPredictionEvidence(gameType)) return -1;
        double pMy = blendAltProb(st.altAfterMyA, st.altAfterMyB, st.fastAltMyA, st.fastAltMyB);
        double pOpp = blendAltProb(st.altAfterOppA, st.altAfterOppB, st.fastAltOppA, st.fastAltOppB);
        return (int) Math.round(50.0 * (pMy + pOpp));
    }

    /** Requires a known break anchor plus four consecutive observed adjacent pairs. */
    public static synchronized boolean hasBreakPredictionEvidence(int gameType) {
        ensureLoaded();
        ModeState st = stateOf(gameType);
        int refBreak = (st.provisionalBreak != GameMemoryProbe.BREAK_UNKNOWN)
                ? st.provisionalBreak : st.lastBreak;
        return st.breakChain >= MIN_BREAK_TRANSITIONS
                && (refBreak == GameMemoryProbe.BREAK_OURS || refBreak == GameMemoryProbe.BREAK_OPPONENT);
    }

    public static synchronized int getBreakTransitionCount(int gameType) {
        reload(false);
        return stateOf(gameType).breakTransitions;
    }

    public static synchronized int getBreakEvidenceCount(int gameType) {
        reload(false);
        return stateOf(gameType).breakChain;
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
        String altTag = (altPct >= 0) ? altPct + "%" : "UNKNOWN";
        int denials = stateOf(gt).denialsObserved;
        if (lastDecision != null && lastDecision.tier == TIER_VETO && StealthConfig.smartAutoQueueEnabled) {
            return "TABLE VETO  |  AutoQueue paused";
        }
        if (hudTier < 0) {
            return "AI Ready  |  NextBrk: " + breakDisplay(gt, predictNextMyBreakProb(gt)) + "  |  Alt: " + altTag;
        }
        String modeTag = (hudMode == MODE_STRIKE) ? "STRIKE"
                : ((hudMode == MODE_SHIELD) ? "SHIELD" : "PROBE");
        String tblTag = tierLabel(gt, hudTier);
        if (gt == GAME_8BALL) {
            tblTag = tblTag + " (Bet " + formatFeeShort(entryFee(gt, hudTier)) + ")";
        }
        return modeTag + " -> " + tblTag
                + "  |  Brk: " + breakDisplay(gt, hudPBreak)
                + "  |  Alt: " + altTag
                + "  |  Den: " + denials;
    }

    private static String breakDisplay(int gameType, double prob) {
        return getBreakAltPct(gameType) >= 0
                ? Math.round(prob * 100.0) + "%" : "UNKNOWN";
    }

    private static String formatFeeShort(long fee) {
        if (fee >= 1_000_000_000L) {
            return (fee % 1_000_000_000L == 0L) ? ((fee / 1_000_000_000L) + "B") : String.format("%.1fB", fee / 1e9);
        }
        if (fee >= 1_000_000L) {
            return (fee % 1_000_000L == 0L) ? ((fee / 1_000_000L) + "M") : String.format("%.1fM", fee / 1e6);
        }
        if (fee >= 1_000L) {
            return (fee % 1_000L == 0L) ? ((fee / 1_000L) + "K") : String.format("%.1fK", fee / 1e3);
        }
        return String.valueOf(fee);
    }

    /** Returns live UEBA Stealth Heat + Shadow-Pool Canary + 20G WR line for Stealth tab. */
    public static synchronized String getUebaHudLine(int gameType) {
        reload(false);
        int heat = hudHeat;
        int pool = hudShadowScore;
        int wr20 = hudWr20;
        String heatTag = (heat >= 68) ? "HIGH" : ((heat >= 42) ? "MED" : "LOW");
        boolean shadowKnown = stateOf(gameType).ringCount20 >= 4;
        String poolTag = !shadowKnown ? "UNKNOWN" : ((pool >= 75) ? "SHADOW" : ((pool >= 45) ? "WARN" : "CLEAN"));
        String poolValue = shadowKnown ? pool + "%" : "--";
        String wrStr = (wr20 >= 0) ? (wr20 + "%") : "--";
        return "Heat: " + heat + "/100 (" + heatTag + ")  |  Pool: " + poolTag
                + " (" + poolValue + ")  |  20G WR: " + wrStr;
    }

    public static synchronized int getRolling20WinRatePct(int gameType) {
        ensureLoaded();
        ModeState st = stateOf(gameType);
        int n = Math.min(20, st.ringCount20);
        if (n < 4) return -1;
        int mask = (n >= 20) ? 0xFFFFF : ((1 << n) - 1);
        int wins = Integer.bitCount(st.winRing20 & mask);
        return (int) Math.round((wins * 100.0) / n);
    }

    /** Computes Shadow-Pool Canary score (0..100) from the most recent 6 matches. */
    public static synchronized int computeShadowPoolScore(int gameType) {
        ensureLoaded();
        ModeState st = stateOf(gameType);
        int n = Math.min(6, st.ringCount20);
        if (n <= 0) return 0;
        int mask6 = (1 << n) - 1;
        int recentDenials = Integer.bitCount(st.denialRing20 & mask6);
        int recentFastLoss = Integer.bitCount(st.fastLossRing20 & mask6);
        int recentSlowQ = Integer.bitCount(st.slowQueueRing20 & mask6);
        int score = recentDenials * 26 + recentFastLoss * 14 + recentSlowQ * 8;
        return score > 100 ? 100 : score;
    }

    /** Computes local UEBA Stealth Heat heuristic (0..100) for self-pacing (not a Miniclip server replica). */
    public static synchronized int computeStealthHeat(
            int gameType,
            int sessionMatches,
            int dailyMatches,
            long dayStartCoins,
            long curCoins) {
        ensureLoaded();
        ModeState st = stateOf(gameType);
        double heat = 0.0;

        // 1. Rolling 20-match Win-Rate anomaly (0..35)
        int n = Math.min(20, st.ringCount20);
        if (n >= 6) {
            int mask = (n >= 20) ? 0xFFFFF : ((1 << n) - 1);
            double wr = (double) Integer.bitCount(st.winRing20 & mask) / (double) n;
            if (wr > 0.62) {
                heat += Math.min(35.0, (wr - 0.62) * 175.0);
            }
            // 2. Own 1-turn break-and-run anomaly (0..20)
            double runoutRate = (double) Integer.bitCount(st.ownRunoutRing20 & mask) / (double) n;
            if (runoutRate > 0.25) {
                heat += Math.min(20.0, (runoutRate - 0.25) * 55.0);
            }
        }

        // 3. Session & daily grind velocity (0..20)
        heat += Math.min(12.0, Math.max(0, sessionMatches) * 1.1);
        heat += Math.min(8.0, Math.max(0, dailyMatches) * 0.22);

        // 4. Daily coin multiplication velocity (0..15)
        if (dayStartCoins > 0L && curCoins > dayStartCoins) {
            double ratio = (double) curCoins / (double) dayStartCoins;
            if (ratio >= 4.0) heat += 15.0;
            else if (ratio >= 2.5) heat += 10.0;
            else if (ratio >= 1.5) heat += 5.0;
        }

        // 5. Recent cheater/denial exposure agitation (0..10)
        int m6 = Math.min(6, st.ringCount20);
        if (m6 > 0) {
            int den6 = Integer.bitCount(st.denialRing20 & ((1 << m6) - 1));
            heat += Math.min(10.0, den6 * 4.0);
        }

        int hInt = (int) Math.round(clamp(heat, 0.0, 100.0));
        return hInt;
    }

    /** Returns true if a specific (hour, tier) bucket is statistically observed as cheater-dense. */
    public static synchronized boolean isHourTierHot(int gameType, int hour, int tier) {
        ensureLoaded();
        ModeState st = stateOf(gameType);
        if (hour < 0 || hour >= 24 || tier < 0 || tier >= st.numTiers) return false;
        int plays = st.hrTierPlays[hour][tier];
        int cheats = st.hrTierCheats[hour][tier];
        return plays >= 4 && cheats >= 3 && (cheats * 100 >= plays * 45);
    }

    /** Legacy v20 recordMatch overload preserved for tests & callers. */
    public static synchronized void recordMatch(
            int gameType,
            int tier,
            boolean won,
            int gotBreak,
            boolean wasDenial,
            boolean suspectedCheater,
            int decisionMode) {
        recordMatchV21(gameType, tier, won, gotBreak, wasDenial, suspectedCheater,
                false, false, false, 12, 0, 0, 0L, 0L, decisionMode);
    }

    /**
     * Full v21 match recorder: updates Bayesian Break-Cycle, per-tier conditionals,
     * 20-match UEBA windows, Shadow-Pool canary, and 24x23 (Hour x Tier) heatmap.
     */
    public static synchronized void recordMatchV21(
            int gameType,
            int tier,
            boolean won,
            int gotBreak,
            boolean wasDenial,
            boolean suspectedCheater,
            boolean ownRunout,
            boolean fastOppLoss,
            boolean slowQueue,
            int hourOfDay,
            int sessionMatches,
            int dailyMatches,
            long dayStartCoins,
            long curCoins,
            int decisionMode) {
        ensureLoaded();
        ModeState st = stateOf(gameType);
        if (tier < 0 || tier >= st.numTiers) tier = 0;
        if (hourOfDay < 0 || hourOfDay >= 24) hourOfDay = 0;

        // 1. Update Two-Speed Bayesian break-cycle alternation model (slow 0.94 + fast 0.76 for instant regime shifts)
        if (gotBreak != GameMemoryProbe.BREAK_UNKNOWN) {
            if (st.lastBreak == GameMemoryProbe.BREAK_OURS) {
                double altHit = (gotBreak == GameMemoryProbe.BREAK_OPPONENT) ? 1.0 : 0.0;
                double altMiss = 1.0 - altHit;
                st.altAfterMyA = st.altAfterMyA * BREAK_DECAY + altHit;
                st.altAfterMyB = st.altAfterMyB * BREAK_DECAY + altMiss;
                st.fastAltMyA = st.fastAltMyA * BREAK_DECAY_FAST + altHit;
                st.fastAltMyB = st.fastAltMyB * BREAK_DECAY_FAST + altMiss;
                st.breakTransitions++;
                st.breakChain++;
            } else if (st.lastBreak == GameMemoryProbe.BREAK_OPPONENT) {
                double altHit = (gotBreak == GameMemoryProbe.BREAK_OURS) ? 1.0 : 0.0;
                double altMiss = 1.0 - altHit;
                st.altAfterOppA = st.altAfterOppA * BREAK_DECAY + altHit;
                st.altAfterOppB = st.altAfterOppB * BREAK_DECAY + altMiss;
                st.fastAltOppA = st.fastAltOppA * BREAK_DECAY_FAST + altHit;
                st.fastAltOppB = st.fastAltOppB * BREAK_DECAY_FAST + altMiss;
                st.breakTransitions++;
                st.breakChain++;
            }
            st.lastBreak = gotBreak;
        } else {
            // An unobserved match breaks adjacency. Never pretend the next known break follows the previous one.
            st.lastBreak = GameMemoryProbe.BREAK_UNKNOWN;
            st.breakChain = 0;
        }
        st.provisionalBreak = GameMemoryProbe.BREAK_UNKNOWN;

        // Conditional win posteriors require observed break ground truth.
        // Unknown results still update the general ring and hourly observations below, but not these models.
        if (gotBreak == GameMemoryProbe.BREAK_OURS) {
            st.winMyA[tier] = st.winMyA[tier] * TIER_DECAY + (won ? 1.0 : 0.0);
            st.winMyB[tier] = st.winMyB[tier] * TIER_DECAY + (won ? 0.0 : 1.0);
        } else if (gotBreak == GameMemoryProbe.BREAK_OPPONENT) {
            st.winOppA[tier] = st.winOppA[tier] * TIER_DECAY + (won ? 1.0 : 0.0);
            st.winOppB[tier] = st.winOppB[tier] * TIER_DECAY + (won ? 0.0 : 1.0);
        }

        // 2b. Idle-tier time decay: gently relax stale denialEma & win posteriors on unplayed, unquarantined tiers
        // so temporarily toxic tables (e.g. 20K after quarantine ends) recover instead of freezing permanently!
        for (int j = 0; j < st.numTiers; j++) {
            if (j == tier) continue;
            if (st.quarantineUntil[j] > st.totalMatches) continue;
            boolean bankEight = (st.numTiers == NUM_8BALL && j >= 19);
            double priorDen = bankEight ? 0.24 : ((st.numTiers == NUM_8BALL && j >= 13) ? 0.14 : 0.05);
            if (st.denialEma[j] > priorDen) {
                st.denialEma[j] += (priorDen - st.denialEma[j]) * IDLE_DENIAL_RELAX;
            }
            double priorMyA = bankEight ? 2.15 : 2.9;
            double priorMyB = bankEight ? 1.85 : 1.1;
            double oppPriorWin = (st.numTiers == NUM_8BALL && j >= 12) ? (bankEight ? 0.18 : 0.25) : 0.36;
            double priorOppA = 4.0 * oppPriorWin;
            double priorOppB = 4.0 * (1.0 - oppPriorWin);
            st.winMyA[j] += (priorMyA - st.winMyA[j]) * IDLE_WIN_RELAX;
            st.winMyB[j] += (priorMyB - st.winMyB[j]) * IDLE_WIN_RELAX;
            st.winOppA[j] += (priorOppA - st.winOppA[j]) * IDLE_WIN_RELAX;
            st.winOppB[j] += (priorOppB - st.winOppB[j]) * IDLE_WIN_RELAX;
        }

        // 3. Update exact denial / cheater toxicity EMA + 24xN (Hour x Tier) heatmap.
        // Deliberate cheap SHIELD burns (100/200/1K/5K in 8-Ball, 9B-100/500 in 9-Ball) absorb opponent's break by design,
        // so they must NOT quarantine the burn table or falsely inflate ShadowPool / hourCheats!
        boolean isCheapShieldBurn = (decisionMode == MODE_SHIELD)
                && ((gameType == GAME_8BALL && tier <= 3) || (gameType == GAME_9BALL && tier <= 1));
        boolean toxicEvent = wasDenial || suspectedCheater;
        if (wasDenial && !isCheapShieldBurn) {
            st.denialsObserved++;
        }
        double denAlpha = isCheapShieldBurn ? 0.10 : DENIAL_EMA_ALPHA;
        st.denialEma[tier] = (1.0 - denAlpha) * st.denialEma[tier]
                + denAlpha * (toxicEvent ? 1.0 : 0.0);

        if (st.hrTierPlays[hourOfDay][tier] < 30000) {
            st.hrTierPlays[hourOfDay][tier]++;
        }
        if (toxicEvent && !isCheapShieldBurn && st.hrTierCheats[hourOfDay][tier] < 30000) {
            st.hrTierCheats[hourOfDay][tier]++;
        }

        // 4. Push into 20-match UEBA rolling bit-windows (bit 0 = newest)
        st.ringCount20 = Math.min(20, st.ringCount20 + 1);
        st.winRing20 = ((st.winRing20 << 1) | (won ? 1 : 0)) & 0xFFFFF;
        st.denialRing20 = ((st.denialRing20 << 1) | ((wasDenial && !isCheapShieldBurn) ? 1 : 0)) & 0xFFFFF;
        st.ownRunoutRing20 = ((st.ownRunoutRing20 << 1) | (ownRunout ? 1 : 0)) & 0xFFFFF;
        st.fastLossRing20 = ((st.fastLossRing20 << 1) | ((!won && fastOppLoss && !isCheapShieldBurn) ? 1 : 0)) & 0xFFFFF;
        st.slowQueueRing20 = ((st.slowQueueRing20 << 1) | (slowQueue ? 1 : 0)) & 0xFFFFF;

        st.tierPlays[tier]++;
        st.totalMatches++;
        st.prevTier = st.lastTier;
        st.lastTier = tier;
        st.lastRecordedMode = decisionMode;

        // 5. Update Strike meta-controller & SHIELD Wait-for-Opp-Break burn counter
        if (decisionMode == MODE_SHIELD) {
            if (gotBreak == GameMemoryProbe.BREAK_OPPONENT) {
                // Opponent spent their break on our cheap SHIELD table -> clear burn count so next match fires STRIKE!
                st.consecutiveBurns = 0;
            } else if (gotBreak == GameMemoryProbe.BREAK_OURS) {
                // Only a real own break means the deliberate burn was spent before an opponent break arrived.
                st.consecutiveBurns++;
            }
        } else {
            st.consecutiveBurns = 0;
        }
        if (decisionMode == MODE_STRIKE) {
            st.strikeMatches++;
            st.strikeWinEma = (1.0 - STRIKE_EMA_ALPHA) * st.strikeWinEma
                    + STRIKE_EMA_ALPHA * (won ? 1.0 : 0.0);
        }

        // 6. Self-protecting quarantine: ban toxic/bleeding tiers for 6..8 matches (never self-quarantine cheap SHIELD burn tables!)
        double pWinMy = st.winMyA[tier] / (st.winMyA[tier] + st.winMyB[tier]);
        boolean heavyDenials = st.denialEma[tier] >= DENIAL_QUARANTINE_THRESH;
        boolean bleedingOwnBreak = gotBreak == GameMemoryProbe.BREAK_OURS
                && st.tierPlays[tier] >= 3 && pWinMy < 0.42;
        if (!isCheapShieldBurn && (heavyDenials || bleedingOwnBreak)) {
            int duration = heavyDenials ? 8 : 6;
            int until = st.totalMatches + duration;
            if (until > st.quarantineUntil[tier]) {
                st.quarantineUntil[tier] = until;
            }
        }

        // Refresh persisted UEBA HUD telemetry for :lbcore
        hudGameType = gameType;
        hudHeat = computeStealthHeat(gameType, sessionMatches + 1, dailyMatches + 1, dayStartCoins, curCoins);
        hudShadowScore = computeShadowPoolScore(gameType);
        hudWr20 = getRolling20WinRatePct(gameType);

        save();
    }

    /** Legacy v20 decide overload preserved for tests & callers. */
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
        return decideV21(gameType, userMask, coins, userCoinPct, safeLowMid, hotHour,
                breakTrickOn, burnCheapOn, baseRiskPct, sessionPeakCoins, winStreak, lossStreak,
                12, 1, 1, coins, false, false);
    }

    /**
     * Full v21 decision engine: adds UEBA Stealth Heat + Win-Rate Governor, Session Warmup,
     * and 24x23 (Hour x Tier) cheater-density avoidance on top of Bayesian Break-Cycle EV/Kelly.
     */
    public static synchronized Decision decideV21(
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
            int lossStreak,
            int hourOfDay,
            int sessionMatches,
            int dailyMatches,
            long dayStartCoins,
            boolean wrGovOn,
            boolean warmupOn) {
        ensureLoaded();
        ModeState st = stateOf(gameType);
        int n = st.numTiers;
        int fullMask = (1 << n) - 1;
        if (hourOfDay < 0 || hourOfDay >= 24) hourOfDay = 0;

        int allowedMask = userMask & fullMask;
        // Native caller supplies a full default when a mask key is absent; explicit zero means no valid table.
        if (gameType == GAME_8BALL) {
            // Filter out 7 special/locked tiers (15K, 150K, 1.5M, 15M, 150M, 200M, 2B) unless user ONLY checked special tiers
            int regularAllowed = allowedMask & REGULAR_MASK_8BALL;
            if (regularAllowed != 0) {
                allowedMask = regularAllowed;
            }
        }
        if (safeLowMid && gameType == GAME_8BALL) {
            int clamped = allowedMask & (SAFE_MASK_8BALL & REGULAR_MASK_8BALL);
            allowedMask = (clamped != 0) ? clamped : (allowedMask == 0 ? 0 : (SAFE_MASK_8BALL & REGULAR_MASK_8BALL));
        }
        if (userCoinPct <= 0 || userCoinPct > 100) userCoinPct = 100;
        boolean riskCapOff = (baseRiskPct == 0);
        boolean flatRiskCap = (baseRiskPct < 0);
        int flatCapPct = flatRiskCap ? Math.max(10, Math.min(95, -baseRiskPct)) : 0;
        boolean bypassDynamicRisk = riskCapOff || flatRiskCap;
        if (!bypassDynamicRisk) {
            if (baseRiskPct < 2) baseRiskPct = 6;
            if (baseRiskPct > 50) baseRiskPct = 50;
        }

        double pMyBreak = predictNextMyBreakProb(gameType);
        int heat = computeStealthHeat(gameType, sessionMatches, dailyMatches, dayStartCoins, coins);
        int wr20 = getRolling20WinRatePct(gameType);
        int shadowScore = computeShadowPoolScore(gameType);

        // Self-healing dynamic risk multiplier (v23 Smooth Kelly + UEBA Heat + Profit Compounding)
        double riskMult = 1.0;
        if (lossStreak >= 2) riskMult *= 0.45;
        else if (lossStreak == 1) riskMult *= 0.82;

        if (sessionPeakCoins > 0L && coins > 0L && coins < sessionPeakCoins) {
            double dd = (double) (sessionPeakCoins - coins) / (double) sessionPeakCoins;
            if (dd >= 0.22) riskMult *= 0.45;
            else if (dd >= 0.12) riskMult *= 0.75;
        }

        if (st.strikeMatches >= 3) {
            if (st.strikeWinEma < 0.45) riskMult *= 0.55;
            else if (st.strikeWinEma < 0.55) riskMult *= 0.78;
            else if (st.strikeWinEma >= 0.70 && winStreak >= 1 && shadowScore < 35 && heat < 65) riskMult *= 1.15;
        }

        if (hotHour) {
            riskMult *= 0.50;
        }
        if (wrGovOn && heat >= 65) {
            riskMult *= 0.80;
        }
        if (lossStreak <= 1 && riskMult < 0.48) {
            riskMult = 0.48;
        }

        double effectiveRiskPct;
        if (riskCapOff) {
            // Risk Cap OFF (0): obey AimKing's Coin Limit % directly with no Smart Kelly cap
            effectiveRiskPct = (double) userCoinPct;
        } else if (flatRiskCap) {
            // Flat Anti-All-In Ceiling (-50 / -65 / -75): fixed max bet % without Kelly/Warmup/PROBE slicing
            effectiveRiskPct = Math.min((double) flatCapPct, (double) userCoinPct);
        } else {
            effectiveRiskPct = clamp(baseRiskPct * riskMult, 1.8, Math.min((double) userCoinPct, 50.0));
        }

        // Choose tactical mode: Break-Preserving WR Governor + Warmup + SHIELD Wait-for-Opp-Break + STRIKE / PROBE
        int mode;
        double pAfterOpp = blendAltProb(st.altAfterOppA, st.altAfterOppB, st.fastAltOppA, st.fastAltOppB);
        int refBreak = (st.provisionalBreak != GameMemoryProbe.BREAK_UNKNOWN)
                ? st.provisionalBreak : st.lastBreak;
        boolean strongOurBreak = hasBreakPredictionEvidence(gameType) && breakTrickOn && pMyBreak >= 0.62;
        boolean waitForOppBreakInShield = hasBreakPredictionEvidence(gameType) && breakTrickOn
                && pAfterOpp >= 0.62
                && st.consecutiveBurns < 4
                && (pMyBreak <= 0.38 || (refBreak == GameMemoryProbe.BREAK_OURS && pMyBreak <= 0.48));
        // Never allow WR Gov to trap consecutive matches in SHIELD back-to-back after a completed SHIELD cool match!
        // When Account Aging / Fortress is active, keep rolling 20-game WR in realistic human zone (<= 62%).
        int wrGovCeiling = StealthConfig.accountAgingEnabled ? 62 : 72;
        boolean wrGovernorTriggered = wrGovOn
                && !strongOurBreak
                && st.lastRecordedMode != MODE_SHIELD
                && st.consecutiveBurns < 1
                && ((st.ringCount20 >= 10 && wr20 >= wrGovCeiling) || heat >= 72);

        if (wrGovernorTriggered) {
            // Cool down suspicious UEBA Win-Rate / Heat cheaply WITHOUT wasting our own high-EV break!
            mode = MODE_SHIELD;
        } else if (warmupOn && sessionMatches == 0) {
            // Natural cold-start warmup on Match #1 of a fresh session (bypassed for Risk Cap OFF / Flat)
            mode = MODE_PROBE;
            if (!bypassDynamicRisk) {
                effectiveRiskPct = Math.min(effectiveRiskPct * 0.35, 4.0);
            }
        } else if (waitForOppBreakInShield) {
            // Wait cheaply on SHIELD (100..5K) until opponent spends their break (max 4 burns safety cap)
            mode = MODE_SHIELD;
        } else if (strongOurBreak || (!breakTrickOn && pMyBreak >= 0.45)) {
            mode = MODE_STRIKE;
        } else {
            mode = MODE_PROBE;
            if (!bypassDynamicRisk) {
                effectiveRiskPct = Math.min(effectiveRiskPct * 0.55, Math.max(6.0, baseRiskPct * 0.50));
            }
        }

        Decision out;
        if (allowedMask == 0) {
            out = noValidTable(gameType, pMyBreak, effectiveRiskPct);
        } else if (mode == MODE_SHIELD) {
            out = pickShieldTier(gameType, st, allowedMask, coins, userCoinPct, hourOfDay, burnCheapOn, pMyBreak, effectiveRiskPct);
        } else {
            out = pickEvTier(gameType, st, allowedMask, coins, userCoinPct, hotHour, hourOfDay, mode,
                    pMyBreak, effectiveRiskPct, flatRiskCap);
        }

        if (out.tier == TIER_VETO) {
            lastDecision = out;
            hudGameType = gameType;
            hudMode = MODE_PROBE;
            hudTier = TIER_VETO;
            hudPBreak = pMyBreak;
            hudRiskPct = effectiveRiskPct;
            hudHeat = heat;
            hudShadowScore = shadowScore;
            hudWr20 = wr20;
            return out;
        }
        st.lastDecisionMode = out.mode;
        lastDecision = out;
        boolean hudChanged = (hudGameType != out.gameType || hudMode != out.mode || hudTier != out.tier
                || hudHeat != heat || hudShadowScore != shadowScore || hudWr20 != wr20);
        hudGameType = out.gameType;
        hudMode = out.mode;
        hudTier = out.tier;
        hudPBreak = out.pMyBreak;
        hudRiskPct = out.effectiveRiskPct;
        hudHeat = heat;
        hudShadowScore = shadowScore;
        hudWr20 = wr20;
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
            int hourOfDay,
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

        for (int i = 0; i < n; i++) {
            if ((burnMask & (1 << i)) == 0) continue;
            if (isTierBlocked(st, i, hourOfDay)) continue;
            long fee = entryFee(gameType, i);
            if (fee > maxUserFee) continue;

            // Prefer ultra-cheap tables with light anti-repeat jitter so we don't spam 100 identically
            double costPenalty = Math.log10(Math.max(50.0, (double) fee));
            double score = 10.0 - 1.2 * costPenalty - 2.0 * st.denialEma[i];
            if (i == st.lastTier) score -= 1.8;
            if (i == st.prevTier) score -= 0.6;
            score += RNG.nextDouble() * 0.65;
            if (score > bestScore) {
                bestScore = score;
                bestTier = i;
            }
        }

        if (bestTier < 0) {
            return noValidTable(gameType, pMyBreak, effectiveRiskPct);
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
            int hourOfDay,
            int mode,
            double pMyBreak,
            double effectiveRiskPct,
            boolean deterministicTop) {
        int n = st.numTiers;
        // Never use Long.MAX_VALUE when coins==0 (startup before first out[6] tick): stay on safe <=20K!
        long maxUserFee = (coins > 0L) ? Math.max(50L, (coins * (long) userCoinPct) / 100L) : 10_000L;
        long maxSmartFee = (coins > 0L)
                ? Math.max(50L, Math.round((double) coins * (effectiveRiskPct / 100.0)))
                : 10_000L;
        long feeLimit = Math.min(maxUserFee, maxSmartFee);

        // During locally observed hot cheater hours, cap 8-Ball entry fee <= 250K (500K table)
        if (hotHour && gameType == GAME_8BALL && feeLimit > 250_000L) {
            feeLimit = 250_000L;
        }

        // Evaluating actual stricter veto/no-candidate behavior; no all-clean fallback can bypass it.
        int best1 = -1, best2 = -1, best3 = -1;
        double u1 = -1e18, u2 = -1e18, u3 = -1e18;
        double roi1 = 0.0, roi2 = 0.0, roi3 = 0.0;

        for (int i = 0; i < n; i++) {
            if ((allowedMask & (1 << i)) == 0) continue;
            long fee = entryFee(gameType, i);
            if (fee > feeLimit) continue;
            boolean cellHot = (st.hrTierPlays[hourOfDay][i] >= 4
                    && st.hrTierCheats[hourOfDay][i] >= 3
                    && st.hrTierCheats[hourOfDay][i] * 100 >= st.hrTierPlays[hourOfDay][i] * 45);
            if (isTierBlocked(st, i, hourOfDay)) continue;

            double roi = computeExpectedRoi(st, i, pMyBreak);
            // Smooth bounded per-(hour, tier) heatmap penalty only after >= 3 plays at this hour
            int hp = st.hrTierPlays[hourOfDay][i];
            int hc = st.hrTierCheats[hourOfDay][i];
            if (hp >= 3 && hc >= 2) {
                roi -= Math.min(0.18, 0.25 * ((double) hc / (double) hp));
            }
            // Discounted UCB1 exploration bonus encourages re-testing unvisited/recovered tables
            double ucb = 0.07 * Math.sqrt(Math.log(st.totalMatches + 2.0) / (st.tierPlays[i] + 1.0));
            double adjRoi = roi + ucb;

            // Micro-Bankroll Ladder (<100K): prevents sub-100K accounts (e.g. 40K-45K Guest) from getting
            // trapped indefinitely in 1K/5K when a clean step-up tier (like 20K / Bet 10K) is affordable
            // and has solid own-break win potential!
            if (gameType == GAME_8BALL && coins > 0L && coins < 100_000L && fee >= coins / 6L
                    && st.quarantineUntil[i] <= st.totalMatches && !cellHot) {
                double pWinMyTier = st.winMyA[i] / (st.winMyA[i] + st.winMyB[i]);
                if (pWinMyTier >= 0.55 && adjRoi > -0.08) {
                    double ladderFloor = (mode == MODE_STRIKE) ? 0.24 : 0.14;
                    if (adjRoi < ladderFloor) {
                        adjRoi = ladderFloor;
                    }
                }
            }

            double util;
            if (adjRoi > 0.02) {
                // Smooth concave CRRA utility: slightly steeper in STRIKE (0.46) to climb into highest
                // profitable stakes on our break while preserving Top-3 multi-tier rotation!
                double feeExp = (mode == MODE_STRIKE) ? 0.46 : 0.38;
                util = Math.pow((double) fee, feeExp) * adjRoi;
                // Strong human anti-repetition damping: rotates naturally across top tiers instead of spamming 1 table
                if (i == st.lastTier) util *= 0.48;
                if (i == st.lastTier && i == st.prevTier) util *= 0.15;
                else if (i == st.prevTier) util *= 0.78;
            } else {
                // Negative-EV regime: minimize coin exposure (cheapest / least negative ROI wins)
                util = adjRoi - 0.15 * Math.log10(Math.max(50.0, (double) fee));
            }

            if (util > u1) {
                best3 = best2; u3 = u2; roi3 = roi2;
                best2 = best1; u2 = u1; roi2 = roi1;
                best1 = i; u1 = util; roi1 = roi;
            } else if (util > u2) {
                best3 = best2; u3 = u2; roi3 = roi2;
                best2 = i; u2 = util; roi2 = roi;
            } else if (util > u3) {
                best3 = i; u3 = util; roi3 = roi;
            }
        }

        int chosen = best1;
        double chosenRoi = roi1;
        if (chosen < 0) {
            return noValidTable(gameType, pMyBreak, effectiveRiskPct);
        } else if (!deterministicTop && u1 > 0.0 && best2 >= 0 && u2 >= u1 * 0.58) {
            // Weighted Top-3 portfolio rotation: blends top 2-3 profitable tiers naturally (~55%/30%/15%)
            // Flat caps (-50/-65/-75) stay deterministic on the best eligible EV tier and never lottery
            // a fixed-cap stake down onto a smaller prize table (e.g. 200K when 500K/1M is affordable).
            double w1 = u1 * u1;
            double w2 = u2 * u2;
            double w3 = (best3 >= 0 && u3 >= u1 * 0.58) ? (u3 * u3 * 0.85) : 0.0;
            double pick = RNG.nextDouble() * (w1 + w2 + w3);
            if (pick < w1) {
                chosen = best1;
                chosenRoi = roi1;
            } else if (pick < w1 + w2) {
                chosen = best2;
                chosenRoi = roi2;
            } else {
                chosen = best3;
                chosenRoi = roi3;
            }
        }

        return new Decision(gameType, chosen, mode, pMyBreak, chosenRoi, effectiveRiskPct,
                tierLabel(gameType, chosen));
    }

    private static boolean isHourTierHotCell(ModeState st, int tier, int hourOfDay) {
        return StealthConfig.cheaterHourShield
                && st.hrTierPlays[hourOfDay][tier] >= 4
                && st.hrTierCheats[hourOfDay][tier] >= 3
                && st.hrTierCheats[hourOfDay][tier] * 100 >= st.hrTierPlays[hourOfDay][tier] * 45;
    }

    private static boolean isTierBlocked(ModeState st, int tier, int hourOfDay) {
        return st.quarantineUntil[tier] > st.totalMatches || isHourTierHotCell(st, tier, hourOfDay);
    }

    private static Decision noValidTable(int gameType, double pMyBreak, double effectiveRiskPct) {
        return new Decision(gameType, TIER_VETO, MODE_PROBE, pMyBreak,
                Double.NaN, effectiveRiskPct, NO_VALID_TABLE);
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
        return new File(StealthConfig.getBaseDir(), "aq_brain_s" + StealthConfig.getActiveSlot() + ".properties");
    }

    private static File legacyBrainFile() {
        return new File(StealthConfig.getBaseDir(), "aq_brain_v20.properties");
    }

    private static synchronized void ensureLoaded() {
        int curSlot = StealthConfig.getActiveSlot();
        if (!loaded || curSlot != loadedSlot) {
            reloadAt(true, System.currentTimeMillis());
        }
    }

    public static synchronized long getCachedMtime() {
        return cachedMtime;
    }

    /** Cross-process mtime-cached reload so :lbcore UI stays in sync with 8BP process. */
    public static synchronized boolean reload(boolean force) {
        return reloadAt(force, System.currentTimeMillis());
    }

    /** Unthrottled single-stat mtime check: reads disk ONLY if another process (:lbcore) modified the file. */
    public static synchronized boolean reloadIfDiskChanged(long now) {
        int curSlot = StealthConfig.getActiveSlot();
        if (!loaded || curSlot != loadedSlot) {
            return reloadAt(true, now);
        }
        File f = brainFile();
        if (!f.exists() && curSlot == 1) {
            File legacy = legacyBrainFile();
            if (legacy.exists()) f = legacy;
        }
        if (!f.exists()) return false;
        if (f.lastModified() == cachedMtime) return false;
        return reloadAt(true, now);
    }

    /** Clock-injectable cross-process mtime-cached reload; returns true if disk file changed. */
    public static synchronized boolean reloadAt(boolean force, long now) {
        int curSlot = StealthConfig.getActiveSlot();
        boolean slotSwitched = (curSlot != loadedSlot);
        if (slotSwitched) {
            loadedSlot = curSlot;
            cachedMtime = -1L;
            STATE_8BALL.initPriors();
            STATE_9BALL.initPriors();
            lastDecision = null;
            hudGameType = GAME_8BALL;
            hudMode = MODE_PROBE;
            hudTier = -1;
            hudPBreak = 0.50;
            hudRiskPct = 12.0;
            hudHeat = 0;
            hudShadowScore = 0;
            hudWr20 = -1;
            force = true;
        }
        if (!force && loaded && (now - lastStatMs) < 2500L && cachedMtime != -1L) {
            return false;
        }
        lastStatMs = now;
        loaded = true;
        File f = brainFile();
        if (!f.exists() && curSlot == 1) {
            File legacy = legacyBrainFile();
            if (legacy.exists()) {
                f = legacy;
            }
        }
        if (!f.exists()) {
            cachedMtime = 0L;
            return slotSwitched;
        }
        long mt = f.lastModified();
        if (!force && mt == cachedMtime) {
            return false;
        }
        BufferedReader br = null;
        try {
            // Read the whole snapshot before mutating RAM: a failed read must preserve prior state.
            ArrayList<String[]> entries = new ArrayList<String[]>();
            br = new BufferedReader(new FileReader(f));
            String line;
            while ((line = br.readLine()) != null) {
                line = line.trim();
                if (line.length() == 0 || line.startsWith("#")) continue;
                int eq = line.indexOf('=');
                if (eq <= 0) continue;
                entries.add(new String[] {
                        line.substring(0, eq).trim(), line.substring(eq + 1).trim()
                });
            }

            int nextHudGameType = hudGameType;
            int nextHudMode = hudMode;
            int nextHudTier = hudTier;
            double nextHudPBreak = hudPBreak;
            double nextHudRiskPct = hudRiskPct;
            int nextHudHeat = hudHeat;
            int nextHudShadowScore = hudShadowScore;
            int nextHudWr20 = hudWr20;
            for (int i = 0; i < entries.size(); i++) {
                String k = entries.get(i)[0];
                String v = entries.get(i)[1];
                try {
                    if ("hud.gt".equals(k)) nextHudGameType = Integer.parseInt(v);
                    else if ("hud.mode".equals(k)) nextHudMode = Integer.parseInt(v);
                    else if ("hud.tier".equals(k)) nextHudTier = Integer.parseInt(v);
                    else if ("hud.pBrk".equals(k)) nextHudPBreak = clamp(Double.parseDouble(v), 0.0, 1.0);
                    else if ("hud.risk".equals(k)) nextHudRiskPct = clamp(Double.parseDouble(v), 1.0, 100.0);
                    else if ("hud.heat".equals(k)) nextHudHeat = Math.max(0, Math.min(100, Integer.parseInt(v)));
                    else if ("hud.pool".equals(k)) nextHudShadowScore = Math.max(0, Math.min(100, Integer.parseInt(v)));
                    else if ("hud.wr20".equals(k)) nextHudWr20 = Integer.parseInt(v);
                } catch (NumberFormatException ignored) {}
            }

            // Clear sparse heatmaps before loading so cross-process Reset AI Brain (which omits empty g8.hm=)
            // never leaves stale pre-reset cheater cells behind in P00 RAM!
            clearHeatmap(STATE_8BALL);
            clearHeatmap(STATE_9BALL);
            for (int i = 0; i < entries.size(); i++) {
                String k = entries.get(i)[0];
                String v = entries.get(i)[1];
                if (k.startsWith("g8.")) {
                    applyKey(STATE_8BALL, k.substring(3), v);
                } else if (k.startsWith("g9.")) {
                    applyKey(STATE_9BALL, k.substring(3), v);
                }
            }
            hudGameType = nextHudGameType;
            hudMode = nextHudMode;
            hudTier = nextHudTier;
            hudPBreak = nextHudPBreak;
            hudRiskPct = nextHudRiskPct;
            hudHeat = nextHudHeat;
            hudShadowScore = nextHudShadowScore;
            hudWr20 = nextHudWr20;
            if (STATE_8BALL.totalMatches == 0) STATE_8BALL.provisionalBreak = GameMemoryProbe.BREAK_UNKNOWN;
            if (STATE_9BALL.totalMatches == 0) STATE_9BALL.provisionalBreak = GameMemoryProbe.BREAK_UNKNOWN;
            cachedMtime = mt;
            return true;
        } catch (Throwable t) {
            StealthConfig.recordError("brain.reload", t);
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
            else if ("fAltMyA".equals(k)) st.fastAltMyA = Math.max(0.1, Double.parseDouble(v));
            else if ("fAltMyB".equals(k)) st.fastAltMyB = Math.max(0.1, Double.parseDouble(v));
            else if ("fAltOppA".equals(k)) st.fastAltOppA = Math.max(0.1, Double.parseDouble(v));
            else if ("fAltOppB".equals(k)) st.fastAltOppB = Math.max(0.1, Double.parseDouble(v));
            else if ("brkTr".equals(k)) st.breakTransitions = Integer.parseInt(v);
            else if ("brkChain".equals(k)) st.breakChain = Math.max(0, Integer.parseInt(v));
            else if ("lastBrk".equals(k)) st.lastBreak = Integer.parseInt(v);
            else if ("matches".equals(k)) st.totalMatches = Integer.parseInt(v);
            else if ("lastTier".equals(k)) st.lastTier = Integer.parseInt(v);
            else if ("prevTier".equals(k)) st.prevTier = Integer.parseInt(v);
            else if ("lastMode".equals(k)) st.lastRecordedMode = Integer.parseInt(v);
            else if ("burns".equals(k)) st.consecutiveBurns = Integer.parseInt(v);
            else if ("stkEma".equals(k)) st.strikeWinEma = clamp(Double.parseDouble(v), 0.05, 0.99);
            else if ("stkN".equals(k)) st.strikeMatches = Integer.parseInt(v);
            else if ("denials".equals(k)) st.denialsObserved = Integer.parseInt(v);
            else if ("rCnt".equals(k)) st.ringCount20 = Math.max(0, Math.min(20, Integer.parseInt(v)));
            else if ("rWin".equals(k)) st.winRing20 = Integer.parseInt(v) & 0xFFFFF;
            else if ("rDen".equals(k)) st.denialRing20 = Integer.parseInt(v) & 0xFFFFF;
            else if ("rRun".equals(k)) st.ownRunoutRing20 = Integer.parseInt(v) & 0xFFFFF;
            else if ("rFst".equals(k)) st.fastLossRing20 = Integer.parseInt(v) & 0xFFFFF;
            else if ("rSlq".equals(k)) st.slowQueueRing20 = Integer.parseInt(v) & 0xFFFFF;
            else if ("hm".equals(k)) parseSparseHeatmap(v, st);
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
            sb.append("# AimKing v23 Apex Mastermind Brain Persistent State (Slot ")
              .append(StealthConfig.getActiveSlot()).append(")\n");
            sb.append("hud.gt=").append(hudGameType).append('\n');
            sb.append("hud.mode=").append(hudMode).append('\n');
            sb.append("hud.tier=").append(hudTier).append('\n');
            sb.append("hud.pBrk=").append(r3(hudPBreak)).append('\n');
            sb.append("hud.risk=").append(r3(hudRiskPct)).append('\n');
            sb.append("hud.heat=").append(hudHeat).append('\n');
            sb.append("hud.pool=").append(hudShadowScore).append('\n');
            sb.append("hud.wr20=").append(hudWr20).append('\n');
            appendState(sb, "g8.", STATE_8BALL);
            appendState(sb, "g9.", STATE_9BALL);

            File target = brainFile();
            File tmp = new File(dir, target.getName() + ".tmp");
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
            loadedSlot = StealthConfig.getActiveSlot();
            cachedMtime = target.lastModified();
            lastStatMs = System.currentTimeMillis();
        } catch (Throwable t) {
            StealthConfig.recordError("brain.save", t);
        } finally {
            try { if (o != null) o.close(); } catch (Throwable ignored) {}
        }
    }

    private static void appendState(StringBuilder sb, String p, ModeState st) {
        sb.append(p).append("altMyA=").append(r3(st.altAfterMyA)).append('\n');
        sb.append(p).append("altMyB=").append(r3(st.altAfterMyB)).append('\n');
        sb.append(p).append("altOppA=").append(r3(st.altAfterOppA)).append('\n');
        sb.append(p).append("altOppB=").append(r3(st.altAfterOppB)).append('\n');
        sb.append(p).append("fAltMyA=").append(r3(st.fastAltMyA)).append('\n');
        sb.append(p).append("fAltMyB=").append(r3(st.fastAltMyB)).append('\n');
        sb.append(p).append("fAltOppA=").append(r3(st.fastAltOppA)).append('\n');
        sb.append(p).append("fAltOppB=").append(r3(st.fastAltOppB)).append('\n');
        sb.append(p).append("brkTr=").append(st.breakTransitions).append('\n');
        sb.append(p).append("brkChain=").append(st.breakChain).append('\n');
        sb.append(p).append("lastBrk=").append(st.lastBreak).append('\n');
        sb.append(p).append("matches=").append(st.totalMatches).append('\n');
        sb.append(p).append("lastTier=").append(st.lastTier).append('\n');
        sb.append(p).append("prevTier=").append(st.prevTier).append('\n');
        sb.append(p).append("lastMode=").append(st.lastRecordedMode).append('\n');
        sb.append(p).append("burns=").append(st.consecutiveBurns).append('\n');
        sb.append(p).append("stkEma=").append(r3(st.strikeWinEma)).append('\n');
        sb.append(p).append("stkN=").append(st.strikeMatches).append('\n');
        sb.append(p).append("denials=").append(st.denialsObserved).append('\n');
        sb.append(p).append("rCnt=").append(st.ringCount20).append('\n');
        sb.append(p).append("rWin=").append(st.winRing20).append('\n');
        sb.append(p).append("rDen=").append(st.denialRing20).append('\n');
        sb.append(p).append("rRun=").append(st.ownRunoutRing20).append('\n');
        sb.append(p).append("rFst=").append(st.fastLossRing20).append('\n');
        sb.append(p).append("rSlq=").append(st.slowQueueRing20).append('\n');
        String hm = formatSparseHeatmap(st);
        if (hm.length() > 0) sb.append(p).append("hm=").append(hm).append('\n');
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
        double[] parsed = dst.clone();
        for (int i = 0; i < n; i++) {
            double v = Double.parseDouble(parts[i].trim());
            if (!Double.isNaN(v) && !Double.isInfinite(v)) {
                parsed[i] = Math.max(minVal, v);
            }
        }
        System.arraycopy(parsed, 0, dst, 0, dst.length);
    }

    private static void parseIntCsv(String csv, int[] dst) {
        String[] parts = csv.split(",");
        int n = Math.min(dst.length, parts.length);
        int[] parsed = dst.clone();
        for (int i = 0; i < n; i++) {
            parsed[i] = Math.max(0, Integer.parseInt(parts[i].trim()));
        }
        System.arraycopy(parsed, 0, dst, 0, dst.length);
    }

    private static void clearHeatmap(ModeState st) {
        for (int h = 0; h < 24; h++) {
            for (int t = 0; t < st.numTiers; t++) {
                st.hrTierPlays[h][t] = 0;
                st.hrTierCheats[h][t] = 0;
            }
        }
    }

    private static String formatSparseHeatmap(ModeState st) {
        StringBuilder sb = new StringBuilder(128);
        for (int h = 0; h < 24; h++) {
            for (int t = 0; t < st.numTiers; t++) {
                if (st.hrTierPlays[h][t] > 0) {
                    if (sb.length() > 0) sb.append(',');
                    sb.append(h).append(':').append(t).append(':')
                      .append(st.hrTierPlays[h][t]).append(':').append(st.hrTierCheats[h][t]);
                }
            }
        }
        return sb.toString();
    }

    private static void parseSparseHeatmap(String csv, ModeState st) {
        if (csv == null || csv.length() == 0) return;
        String[] items = csv.split(",");
        int[][] parsed = new int[items.length][];
        int count = 0;
        for (int i = 0; i < items.length; i++) {
            String[] p = items[i].trim().split(":");
            if (p.length != 4) continue;
            int h = Integer.parseInt(p[0]);
            int t = Integer.parseInt(p[1]);
            int pl = Integer.parseInt(p[2]);
            int ch = Integer.parseInt(p[3]);
            if (h >= 0 && h < 24 && t >= 0 && t < st.numTiers) {
                parsed[count++] = new int[] { h, t, pl, ch };
            }
        }
        for (int i = 0; i < count; i++) {
            int[] cell = parsed[i];
            st.hrTierPlays[cell[0]][cell[1]] = (short) Math.max(0, Math.min(30000, cell[2]));
            st.hrTierCheats[cell[0]][cell[1]] = (short) Math.max(0, Math.min(30000, cell[3]));
        }
    }
}
