import subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JDK = Path(r"C:\Users\acera\tools\jdk\jdk-21.0.13+9\bin")
JAVAC = JDK / "javac.exe"
JAVA = JDK / "java.exe"
DUMPER = ROOT / "v5work" / "dumper" / "com" / "akfree"

HARNESS = r'''
import com.akfree.AqTuner;
import com.akfree.GameMemoryProbe;
import com.akfree.SmartAutoQueueBrain;
import com.akfree.StealthConfig;
import java.io.File;
import java.util.Random;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class V20SmartAudit {
    static int pass = 0, fail = 0;

    static void check(boolean cond, String msg) {
        if (cond) {
            pass++;
        } else {
            fail++;
            System.out.println("FAIL: " + msg);
        }
    }

    static int extractInt(String json, String key) {
        Matcher m = Pattern.compile("\"" + key + "\"\\s*:\\s*(\\d+)").matcher(json);
        return m.find() ? Integer.parseInt(m.group(1)) : -1;
    }

    static String baseCfg8(int mask, int coinPct) {
        return "{\"tables8BallMask\":" + mask
                + ",\"gameType\":0,\"newAccount\":false,\"tableSelection\":1,\"maximumTable8Ball\":5000000"
                + ",\"coinTargetMillions\":10000,\"coinTargetUnit\":1,\"lowerSteps8BallMax\":3"
                + ",\"tables9BallMask\":511,\"coinPercentage\":" + coinPct
                + ",\"lowerSteps8BallMin\":1,\"enabled\":true,\"stopAtCoinTarget\":false"
                + ",\"autoOpenVictoryBox\":false,\"schemaVersion\":1}";
    }

    static String baseCfg9(int mask9) {
        return "{\"tables8BallMask\":8388607,\"gameType\":1,\"newAccount\":false,\"tableSelection\":1"
                + ",\"maximumTable8Ball\":0,\"coinTargetMillions\":10000,\"coinTargetUnit\":1"
                + ",\"lowerSteps8BallMax\":0,\"tables9BallMask\":" + mask9
                + ",\"coinPercentage\":100,\"lowerSteps8BallMin\":0,\"enabled\":true"
                + ",\"stopAtCoinTarget\":false,\"autoOpenVictoryBox\":false,\"schemaVersion\":1}";
    }

    static double[] makeTick(double coins, double out3, double out14) {
        double[] o = new double[19];
        o[3] = out3;
        o[5] = 1.0;
        o[6] = coins;
        o[12] = coins;
        o[13] = 1e10;
        o[14] = out14;
        return o;
    }

    static final class FakeProbe implements GameMemoryProbe.TestBackend {
        boolean inGame = false;
        int myTurns = 0, oppTurns = 0, shotId = 0, pot = 0, pWins = 0, oWins = 0;
        boolean cue = false;
        int lastSide = 0;
        public GameMemoryProbe.MatchSnapshot sample(long nowMs) {
            GameMemoryProbe.MatchSnapshot s = new GameMemoryProbe.MatchSnapshot();
            s.probeAvailable = true;
            s.inActiveGame = inGame;
            s.myTurns = myTurns;
            s.oppTurns = oppTurns;
            s.shotId = shotId;
            s.serverPot = pot;
            s.playerWins = pWins;
            s.opponentWins = oWins;
            s.cueEnabled = cue;
            s.lastPlayerSide = lastSide;
            return s;
        }
    }

    public static void main(String[] args) throws Exception {
        File tmpDir = new File(args[0]);
        StealthConfig.setBaseDirForTest(tmpDir.getAbsolutePath());
        AqTuner.resetForTest();
        SmartAutoQueueBrain.setSeedForTest(42L);

        // 1. Exact 23-table 8-Ball & 9-table 9-Ball fee/pot verification
        check(SmartAutoQueueBrain.entryFee(0, 0) == 50L, "8B bit 0 entry=50");
        check(SmartAutoQueueBrain.entryFee(0, 5) == 10_000L, "8B bit 5 (20K) entry=10K");
        check(SmartAutoQueueBrain.entryFee(0, 10) == 500_000L, "8B bit 10 (1M) entry=500K");
        check(SmartAutoQueueBrain.entryFee(0, 12) == 1_000_000L, "8B bit 12 (2M) entry=1M");
        check(SmartAutoQueueBrain.entryFee(0, 13) == 2_500_000L, "8B bit 13 (5M) entry=2.5M");
        check(SmartAutoQueueBrain.entryFee(0, 15) == 5_000_000L, "8B bit 15 (10M) entry=5M");
        check(SmartAutoQueueBrain.entryFee(0, 19) == 25_000_000L, "8B bit 19 (50M Berlin) entry=25M");
        check(SmartAutoQueueBrain.entryFee(0, 22) == 1_000_000_000L, "8B bit 22 (2B) entry=1B");
        check(SmartAutoQueueBrain.identifyTierFromFee(500_000L, 0) == 10, "fee 500K -> bit 10");
        check(SmartAutoQueueBrain.identifyTierFromFee(2_500_000L, 0) == 13, "fee 2.5M -> bit 13");
        check(SmartAutoQueueBrain.identifyTierFromServerPot(10_000_000, 0) == 15, "pot 10M -> bit 15");
        check(SmartAutoQueueBrain.entryFee(1, 0) == 100L, "9B bit 0 entry=100");
        check(SmartAutoQueueBrain.entryFee(1, 8) == 10_000_000L, "9B bit 8 entry=10M");
        check(SmartAutoQueueBrain.identifyTierFromFee(500_000L, 1) == 6, "9B fee 500K -> bit 6");

        // 2. Native JSON contract & out[3]/out[14] immutability
        long t = 1_700_000_000_000L;
        StealthConfig.sessionLimitEnabled = false;
        StealthConfig.dailyMatchCap = 0;
        StealthConfig.antiStreakMax = 0;
        StealthConfig.tiltWalkAwayEnabled = false;
        StealthConfig.forceSafeTables = false;
        StealthConfig.smartAutoQueueEnabled = true;
        StealthConfig.smartBreakSteering = true;
        StealthConfig.smartBurnCheap = true;
        StealthConfig.smartRiskPct = 12;
        StealthConfig.save();

        int userMask20kTo10m = 0;
        for (int b = 5; b <= 15; b++) userMask20kTo10m |= (1 << b);
        String raw8 = baseCfg8(userMask20kTo10m, 100);

        double[] tickInit = makeTick(7_750_000.0, 50.0, 50.0);
        AqTuner.jitterAt(tickInit, t);
        check(tickInit[3] == 50.0 && tickInit[14] == 50.0, "out[3] & out[14] untouched on init");

        String tunedProbe = AqTuner.tuneAt(raw8, t + 100L);
        check(extractInt(tunedProbe, "tableSelection") == 1, "tableSelection forced to 1 (Random Tables obeys 1-bit tables8BallMask)");
        check(extractInt(tunedProbe, "maximumTable8Ball") == 0, "maximumTable8Ball fixed to 0 (no cap bug)");
        check(extractInt(tunedProbe, "lowerSteps8BallMin") == 0, "lowerSteps8BallMin=0");
        check(extractInt(tunedProbe, "lowerSteps8BallMax") == 0, "lowerSteps8BallMax=0");
        int probeMask = extractInt(tunedProbe, "tables8BallMask");
        check(Integer.bitCount(probeMask) == 1, "single-bit exact table target");
        int probeTier = Integer.numberOfTrailingZeros(probeMask);
        check(SmartAutoQueueBrain.entryFee(0, probeTier) <= 350_000L, "initial unknown break uses cautious PROBE <=4.5% bankroll");

        // 3. Immediate lobby-return LOSS detection + Break-Cycle Strike/Shield steering!
        // First seed four known adjacent pairs; sparse observations must never trigger deterministic steering.
        File learnDir = new File(tmpDir, "v20_learned_break");
        learnDir.mkdirs();
        StealthConfig.setBaseDirForTest(learnDir.getAbsolutePath());
        SmartAutoQueueBrain.resetBrain();
        int[] learnSeq = {GameMemoryProbe.BREAK_OPPONENT, GameMemoryProbe.BREAK_OURS,
                GameMemoryProbe.BREAK_OPPONENT, GameMemoryProbe.BREAK_OURS};
        for (int side : learnSeq) {
            SmartAutoQueueBrain.recordMatch(0, 15, true, side, false, false, SmartAutoQueueBrain.MODE_PROBE);
        }
        check(SmartAutoQueueBrain.getBreakEvidenceCount(0) == 3, "break-learning fixture has three observed adjacent pairs");
        FakeProbe fp = new FakeProbe();
        GameMemoryProbe.setTestBackendForTest(fp);
        // Enter match 1 on 500K (fee 250K): OPPONENT gets break and denies us in 28s!
        t += 1000L;
        double coins = 7_750_000.0 - 250_000.0;
        fp.inGame = true; fp.myTurns = 0; fp.oppTurns = 1; fp.pot = 500_000;
        double[] tkStart = makeTick(coins, 20.0, 50.0);
        AqTuner.jitterAt(tkStart, t);
        check(tkStart[3] == 20.0, "out[3]=20ms preserved in match");
        // Poll during match
        t += 2000L;
        AqTuner.jitterAt(makeTick(coins, 20.0, 50.0), t);
        check(GameMemoryProbe.getLatchedBreak() == GameMemoryProbe.BREAK_OPPONENT, "probe latched BREAK_OPPONENT from oppTurns=1");

        // Capture the final active counter before lobby; no fabricated loss on unsupported lobby state.
        t += 26_000L;
        fp.oWins = 1; // Capture the explicit final opponent counter while the match is still observable.
        GameMemoryProbe.pollIfDue(t, true);
        check(GameMemoryProbe.didOpponentWinCounterIncrement(), "opponent counter 0->1 observed before lobby");
        fp.inGame = false;
        AqTuner.jitterAt(makeTick(coins, 50.0, 50.0), t);
        check(StealthConfig.totalLosses == 1, "opponent-counter loss recorded on the observed lobby tick");
        t += 2600L;
        AqTuner.jitterAt(makeTick(coins, 50.0, 50.0), t);
        check(StealthConfig.totalLosses == 1, "IMMEDIATE lobby-return LOSS recorded before Match #2!");
        check(SmartAutoQueueBrain.getDenialsObserved(0) == 1, "exact denial (myTurns==0) recorded!");
        check(SmartAutoQueueBrain.predictNextMyBreakProb(0) >= 0.78, "after OPP break, pNextMyBreak >= 78%");

        // Now tuneAt() for Match #2 MUST fire STRIKE on a high-EV big table (500K..1.5M)!
        String tunedStrike = AqTuner.tuneAt(raw8, t + 100L);
        int strikeTier = Integer.numberOfTrailingZeros(extractInt(tunedStrike, "tables8BallMask"));
        long strikeFee = SmartAutoQueueBrain.entryFee(0, strikeTier);
        check(SmartAutoQueueBrain.getLastDecision().mode == SmartAutoQueueBrain.MODE_STRIKE, "Match #2 fires STRIKE mode");
        check(strikeFee >= 250_000L && strikeFee <= 1_000_000L, "STRIKE targets Kelly-sized big table (got " + SmartAutoQueueBrain.tierLabel(0, strikeTier) + ")");

        // Enter Match #2 -> WE get break & WIN!
        t += 1000L;
        coins -= strikeFee;
        fp.inGame = true; fp.myTurns = 1; fp.oppTurns = 0; fp.pot = (int)(strikeFee * 2L);
        AqTuner.jitterAt(makeTick(coins, 20.0, 50.0), t);
        t += 1000L;
        AqTuner.jitterAt(makeTick(coins, 20.0, 50.0), t);
        check(GameMemoryProbe.getLatchedBreak() == GameMemoryProbe.BREAK_OURS, "probe latched BREAK_OURS from myTurns=1");
        t += 30_000L;
        coins += strikeFee * 2L;
        fp.inGame = true; // Capture final active counter before Lobby.
        AqTuner.jitterAt(makeTick(coins, 50.0, 50.0), t);
        fp.inGame = false;
        check(StealthConfig.totalWins == 1, "Match #2 WIN recorded");
        check(SmartAutoQueueBrain.predictNextMyBreakProb(0) <= 0.25, "after OUR break, pNextMyBreak <= 25%");

        // Now tuneAt() for Match #3 MUST fire SHIELD/BURN on cheap 100..5K table (even though userMask is 20K..10M)!
        String tunedShield = AqTuner.tuneAt(raw8, t + 100L);
        int shieldTier = Integer.numberOfTrailingZeros(extractInt(tunedShield, "tables8BallMask"));
        check(SmartAutoQueueBrain.getLastDecision().mode == SmartAutoQueueBrain.MODE_SHIELD, "Match #3 fires SHIELD mode");
        check(shieldTier <= 3, "SHIELD drops to cheap burn 100..5K (got " + SmartAutoQueueBrain.tierLabel(0, shieldTier) + ")");

        // Test Burn: Mask mode (smartBurnCheap=false -> stays inside userMask min: 20K/100K)
        StealthConfig.smartBurnCheap = false;
        StealthConfig.save();
        String tunedShieldMask = AqTuner.tuneAt(raw8, t + 200L);
        int shieldMaskTier = Integer.numberOfTrailingZeros(extractInt(tunedShieldMask, "tables8BallMask"));
        check(shieldMaskTier == 5 || shieldMaskTier == 6, "Burn:Mask uses lowest checked user tables (20K/100K), got bit " + shieldMaskTier);
        StealthConfig.smartBurnCheap = true;
        StealthConfig.save();

        // 4. Non-stationary self-adaptation test: server STOPS alternating (100% same-break / random)
        SmartAutoQueueBrain.resetForTest();
        SmartAutoQueueBrain.setSeedForTest(7L);
        // Feed 14 non-alternating random breaks (half alt, half repeat)
        int[] seq = {1, 1, -1, -1, 1, 1, -1, -1, 1, 1, -1, -1, 1, 1};
        for (int i = 0; i < seq.length; i++) {
            SmartAutoQueueBrain.recordMatch(0, 10, true, seq[i], false, false, SmartAutoQueueBrain.MODE_PROBE);
        }
        double pRand = SmartAutoQueueBrain.predictNextMyBreakProb(0);
        check(pRand > 0.38 && pRand < 0.62, "Non-alternating server adapts pNextMyBreak into [0.38,0.62] (got " + pRand + ")");
        SmartAutoQueueBrain.Decision dRand = SmartAutoQueueBrain.decide(
                0, userMask20kTo10m, 7_750_000L, 100, false, false, true, true, 12, 7_750_000L, 0, 0);
        check(dRand.mode == SmartAutoQueueBrain.MODE_PROBE, "Adapted brain exits Strike/Shield into cautious PROBE when alternation vanishes");

        // 5. Toxic cheater tier quarantine test (5M tier 13 flooded with denials -> auto-quarantined!)
        SmartAutoQueueBrain.resetForTest();
        SmartAutoQueueBrain.setSeedForTest(99L);
        for (int k = 0; k < 4; k++) {
            SmartAutoQueueBrain.recordMatch(0, 13, false, GameMemoryProbe.BREAK_OPPONENT, true, true, SmartAutoQueueBrain.MODE_STRIKE);
        }
        check(SmartAutoQueueBrain.getQuarantinedCount(0) >= 1, "Toxic 5M tier auto-quarantined");
        SmartAutoQueueBrain.Decision dClean = SmartAutoQueueBrain.decide(
                0, (1 << 12) | (1 << 13), 30_000_000L, 100, false, false, true, true, 12, 30_000_000L, 0, 0);
        check(dClean.tier == 12, "Brain steers STRIKE away from quarantined 5M (13) to clean 2M (12)");

        // 6. 9-Ball & Event table tests + cross-process persistence reload
        AqTuner.resetForTest();
        StealthConfig.smartAutoQueueEnabled = true;
        StealthConfig.save();
        String out9 = AqTuner.tuneAt(baseCfg9(511), t + 500L);
        check(Integer.bitCount(extractInt(out9, "tables9BallMask")) == 1, "9-Ball single-bit steering works");
        String eventCfg = baseCfg8(8388607, 100).replace("\"gameType\":0", "\"gameType\":2");
        check(AqTuner.tuneAt(eventCfg, t + 600L).equals(eventCfg), "Event table (gameType=2) passes through untouched");

        // Persistence round-trip
        SmartAutoQueueBrain.recordMatch(0, 12, true, GameMemoryProbe.BREAK_OPPONENT, false, false, SmartAutoQueueBrain.MODE_STRIKE);
        double beforeP = SmartAutoQueueBrain.predictNextMyBreakProb(0);
        String beforeHud = SmartAutoQueueBrain.getHudSummary(0);
        SmartAutoQueueBrain.reload(true);
        check(Math.abs(SmartAutoQueueBrain.predictNextMyBreakProb(0) - beforeP) < 0.01, "Brain state persists & reloads accurately");
        check(SmartAutoQueueBrain.getHudSummary(0).length() > 10, "Cross-process HUD summary populated: " + beforeHud);

        // 7. Hot-path performance benchmark (500 warmup + 10,000 timed ticks)
        double[] perfOut = makeTick(7_750_000.0, 20.0, 50.0);
        for (int i = 0; i < 500; i++) {
            AqTuner.tuneAt(raw8, t + 600L + i);
            AqTuner.jitterAt(perfOut, t + 600L + i);
        }
        String refOut = AqTuner.tuneAt(raw8, t + 1100L);
        for (int w = 0; w < 500; w++) {
            AqTuner.tuneAt(raw8, t + 1101L + w);
            AqTuner.jitterAt(perfOut, t + 1101L + w);
        }
        long t0 = System.nanoTime();
        int sameRef = 0;
        for (int i = 0; i < 10_000; i++) {
            String res = AqTuner.tuneAt(raw8, t + 1601L + i);
            if (res == refOut) sameRef++;
            AqTuner.jitterAt(perfOut, t + 1601L + i);
        }
        double ms = (System.nanoTime() - t0) / 1e6;
        check(sameRef == 10_000, "O(1) zero-alloc memoization hit 10000/10000 (actual=" + sameRef + ")");
        check(ms < 100.0, "10,000 tune+jitter ticks under 100ms (actual=" + String.format("%.2f", ms) + "ms)");

        // 8. 20-Session x 100-Match Monte Carlo Economic Benchmark (Old Random vs New v20 Smart Brain)
        // Realistic 8BP environment: 88% alternating break, 80% win on own break,
        // opp-break win rate drops from 45% (low) -> 18% (high cheater/denial tables >= 2M)
        int sessions = 20, matchesPerSess = 100;
        long startBank = 7_750_000L;
        double sumRandomEnd = 0, sumSmartEnd = 0;
        int randomProfitSessions = 0, smartProfitSessions = 0;
        int smartBrokeCount = 0, randomBrokeCount = 0;

        for (int s = 0; s < sessions; s++) {
            // A) Old Blind Random Tables (20K..10M)
            Random rr = new Random(1000L + s);
            long bankR = startBank;
            int lastBrkR = rr.nextBoolean() ? 1 : -1;
            for (int m = 0; m < matchesPerSess && bankR >= 10_000L; m++) {
                // Collect affordable tiers in 5..15 (20K..10M)
                int[] aff = new int[11];
                int cnt = 0;
                for (int b = 5; b <= 15; b++) {
                    if (SmartAutoQueueBrain.entryFee(0, b) <= bankR) aff[cnt++] = b;
                }
                if (cnt == 0) break;
                int tier = aff[rr.nextInt(cnt)];
                long fee = SmartAutoQueueBrain.entryFee(0, tier);
                int curBrk = (rr.nextDouble() < 0.88) ? -lastBrkR : lastBrkR;
                lastBrkR = curBrk;
                double pWin = (curBrk == 1) ? 0.80 : (tier >= 12 ? 0.18 : (tier >= 9 ? 0.30 : 0.45));
                boolean won = rr.nextDouble() < pWin;
                bankR += won ? fee : -fee;
            }
            sumRandomEnd += bankR;
            if (bankR > startBank) randomProfitSessions++;
            if (bankR < 500_000L) randomBrokeCount++;

            // B) New v20 Smart AutoQueue Brain (same exact world physics & seed family!)
            SmartAutoQueueBrain.resetForTest();
            SmartAutoQueueBrain.setSeedForTest(2000L + s);
            Random rs = new Random(1000L + s);
            long bankS = startBank;
            long peakS = startBank;
            int wStk = 0, lStk = 0;
            int lastBrkS = rs.nextBoolean() ? 1 : -1;
            for (int m = 0; m < matchesPerSess && bankS >= 100L; m++) {
                SmartAutoQueueBrain.Decision d = SmartAutoQueueBrain.decide(
                        0, userMask20kTo10m, bankS, 100, false, false, true, true, 12, peakS, wStk, lStk);
                long fee = SmartAutoQueueBrain.entryFee(0, d.tier);
                if (fee > bankS) fee = Math.min(bankS, 50L);
                int curBrk = (rs.nextDouble() < 0.88) ? -lastBrkS : lastBrkS;
                lastBrkS = curBrk;
                double pWin = (curBrk == 1) ? 0.80 : (d.tier >= 12 ? 0.18 : (d.tier >= 9 ? 0.30 : 0.45));
                boolean won = rs.nextDouble() < pWin;
                boolean denial = (curBrk == -1 && !won && d.tier >= 10 && rs.nextDouble() < 0.70);
                bankS += won ? fee : -fee;
                if (bankS > peakS) peakS = bankS;
                if (won) { wStk++; lStk = 0; } else { lStk++; wStk = 0; }
                SmartAutoQueueBrain.recordMatch(0, d.tier, won, curBrk, denial, denial, d.mode);
            }
            sumSmartEnd += bankS;
            if (bankS > startBank) smartProfitSessions++;
            if (bankS < 500_000L) smartBrokeCount++;
        }

        double avgRandM = (sumRandomEnd / sessions) / 1e6;
        double avgSmartM = (sumSmartEnd / sessions) / 1e6;
        System.out.printf("MONTE CARLO (20x100 matches, start 7.75M):%n");
        System.out.printf("  Old Random Tables : avgEnd=%.2fM | profitable=%d/20 | ruined(<0.5M)=%d/20%n",
                avgRandM, randomProfitSessions, randomBrokeCount);
        System.out.printf("  v20 Smart Brain   : avgEnd=%.2fM | profitable=%d/20 | ruined(<0.5M)=%d/20%n",
                avgSmartM, smartProfitSessions, smartBrokeCount);
        System.out.printf("HOT-PATH BENCHMARK  : 10,000 ticks in %.2f ms (%.3f us/tick)%n", ms, ms * 100.0 / 1000.0);

        check(avgSmartM > avgRandM * 2.0, "v20 Smart Brain outperforms Old Random by >2x average bankroll");
        check(smartProfitSessions >= 18, "v20 Smart Brain profitable in >=18/20 sessions (actual=" + smartProfitSessions + "/20)");
        check(smartBrokeCount == 0, "v20 Smart Brain has 0 ruined sessions");

        System.out.println("AUDIT RESULT: " + pass + " passed, " + fail + " failed");
        if (fail > 0) System.exit(1);
    }
}
'''

with tempfile.TemporaryDirectory(prefix="v20_audit_") as td:
    td_path = Path(td)
    cls_dir = td_path / "cls"
    data_dir = td_path / "data"
    cls_dir.mkdir()
    data_dir.mkdir()
    harness_java = td_path / "V20SmartAudit.java"
    harness_java.write_text(HARNESS, encoding="utf-8")

    srcs = [
        DUMPER / "StealthConfig.java",
        DUMPER / "GameMemoryProbe.java",
        DUMPER / "AutoPlayHumanizer.java",
        DUMPER / "P00FortressShield.java",
        DUMPER / "SmartAutoQueueBrain.java",
        DUMPER / "AqTuner.java",
        harness_java,
    ]
    r1 = subprocess.run([str(JAVAC), "-source", "8", "-target", "8", "-d", str(cls_dir), *[str(s) for s in srcs]],
                        capture_output=True, text=True)
    if r1.returncode != 0:
        print("JAVAC FAILED:\n", r1.stdout, r1.stderr)
        sys.exit(r1.returncode)

    r2 = subprocess.run([str(JAVA), "-cp", str(cls_dir), "V20SmartAudit", str(data_dir)],
                        capture_output=True, text=True)
    print(r2.stdout)
    if r2.stderr:
        print(r2.stderr, file=sys.stderr)
    sys.exit(r2.returncode)
