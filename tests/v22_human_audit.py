import subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JDK = Path(r"C:\Users\acera\tools\jdk\jdk-21.0.13+9\bin")
JAVAC = JDK / "javac.exe"
JAVA = JDK / "java.exe"
ANDROID_JAR = Path(r"C:\Users\acera\tools\android-sdk\platforms\android-35\android.jar")
DUMPER = ROOT / "v5work" / "dumper" / "com" / "akfree"
HUMANIZER = ROOT / "tools" / "Humanizer.java"

HARNESS = r'''
import com.akfree.AqTuner;
import com.akfree.AutoPlayHumanizer;
import com.akfree.GameMemoryProbe;
import com.akfree.Humanizer;
import com.akfree.ShotOverlayController;
import com.akfree.SmartAutoQueueBrain;
import com.akfree.StealthConfig;
import java.io.File;
import java.io.FileOutputStream;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class V22HumanAudit {
    static int pass = 0, fail = 0;

    static void check(boolean cond, String msg) {
        if (cond) pass++;
        else { fail++; System.out.println("FAIL: " + msg); }
    }

    static int extractInt(String json, String key) {
        Matcher m = Pattern.compile("\"" + key + "\"\\s*:\\s*(\\d+)").matcher(json);
        return m.find() ? Integer.parseInt(m.group(1)) : -1;
    }

    static String baseCfg8(int mask) {
        return "{\"tables8BallMask\":" + mask
                + ",\"gameType\":0,\"newAccount\":false,\"tableSelection\":1,\"maximumTable8Ball\":0"
                + ",\"coinTargetMillions\":10000,\"coinTargetUnit\":1,\"lowerSteps8BallMax\":0"
                + ",\"tables9BallMask\":511,\"coinPercentage\":100"
                + ",\"lowerSteps8BallMin\":0,\"enabled\":true,\"stopAtCoinTarget\":false"
                + ",\"autoOpenVictoryBox\":false,\"schemaVersion\":1}";
    }

    static final class MockGate implements AutoPlayHumanizer.FlagGate {
        boolean flag = true;
        int writes = 0;
        public boolean readAutoPlayEnabled() { return flag; }
        public void writeAutoPlayEnabled(boolean enabled) { flag = enabled; writes++; }
    }

    static final class FakeProbe implements GameMemoryProbe.TestBackend {
        boolean inGame = true;
        int myTurns = 0, oppTurns = 1, shotId = 0, pot = 500_000, pWins = 0, oWins = 0;
        boolean cue = false;
        int lastSide = -1;
        int pottedBalls = 2;
        int oppCueLevel = 1;
        int oppWinStreak = 8;
        double turnDur = 30.0;
        double playerRem = 30.0;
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
            s.pottedBalls = pottedBalls;
            s.oppCueLevel = oppCueLevel;
            s.oppWinStreak = oppWinStreak;
            s.turnDurationSec = turnDur;
            s.playerRemainingSec = playerRem;
            return s;
        }
    }

    public static void main(String[] args) throws Exception {
        File tmpDir = new File(args[0]);
        StealthConfig.setBaseDirForTest(tmpDir.getAbsolutePath());
        Humanizer.setBaseDirForTest(tmpDir.getAbsolutePath());
        AqTuner.resetForTest();
        SmartAutoQueueBrain.setSeedForTest(22L);
        AutoPlayHumanizer.setSeedForTest(22L);

        // === 1. Clock-Aware Analytical AutoPlayHumanizer ===
        MockGate gate = new MockGate();
        AutoPlayHumanizer.setTestGateForTest(gate);
        long t = 1_700_000_000_000L;

        // 1a. Statistical rack-complexity check (early crowded & endgame > midgame; all within 0.55s..4.5s)
        double sumEarly = 0, sumMid = 0, sumEnd = 0;
        int N = 400;
        for (int i = 0; i < N; i++) {
            long e = AutoPlayHumanizer.sampleHumanThinkMs(false, true, 1, 29.0, 20);
            long m = AutoPlayHumanizer.sampleHumanThinkMs(false, true, 7, 29.0, 20);
            long g = AutoPlayHumanizer.sampleHumanThinkMs(false, true, 13, 29.0, 20);
            check(e >= 550L && e <= 4500L, "early think in [550,4500]");
            sumEarly += e; sumMid += m; sumEnd += g;
        }
        double avgEarly = sumEarly / N, avgMid = sumMid / N, avgEnd = sumEnd / N;
        check(avgEarly > avgMid, "Crowded early rack thinks longer than midgame (" + Math.round(avgEarly) + "ms > " + Math.round(avgMid) + "ms)");
        check(avgEnd > avgMid, "Critical 8-ball endgame thinks longer than midgame (" + Math.round(avgEnd) + "ms > " + Math.round(avgMid) + "ms)");

        // 1b. Hard anti-timeout floor: <= 11.5s remaining -> ZERO pause!
        check(AutoPlayHumanizer.sampleHumanThinkMs(false, true, 1, 11.5, 80) == 0L, "remaining=11.5s -> 0ms pause");
        check(AutoPlayHumanizer.sampleHumanThinkMs(false, true, 1, 8.0, 80) == 0L, "remaining=8.0s -> 0ms pause");
        check(AutoPlayHumanizer.sampleHumanThinkMs(false, true, 1, 14.0, 20) <= 1100L, "remaining=14.0s tightly clamped <= 1.1s");

        // 1c. Live turn start pauses AutoPlay, then releases cleanly after think window
        gate.flag = true;
        AutoPlayHumanizer.onMatchTick(t, true, true, 2, 2, 1, 28.0, 25);
        check(!gate.flag && AutoPlayHumanizer.isHoldingPause(), "New turn engages analytical pause (LOO/lI1I1I1.liI1lll11=false)");
        check(AutoPlayHumanizer.getStatusTag().startsWith("THINK"), "HUD shows THINK during analysis: " + AutoPlayHumanizer.getStatusTag());
        AutoPlayHumanizer.onMatchTick(t + 5000L, true, true, 2, 2, 1, 23.0, 25);
        check(gate.flag && !AutoPlayHumanizer.isHoldingPause(), "Pause releases automatically after think window");

        // 1d. New shot mid-runout triggers fresh pause; sudden clock drop <= 9.5s triggers INSTANT CLUTCH RELEASE!
        AutoPlayHumanizer.onMatchTick(t + 6000L, true, true, 3, 3, 1, 27.0, 25);
        check(!gate.flag && AutoPlayHumanizer.isHoldingPause(), "Next shot triggers fresh analytical think pause");
        AutoPlayHumanizer.onMatchTick(t + 6200L, true, true, 3, 3, 1, 9.2, 25);
        check(gate.flag && !AutoPlayHumanizer.isHoldingPause(), "CLUTCH safety releases AutoPlay immediately at 9.2s left!");
        check(AutoPlayHumanizer.getStatusTag().startsWith("CLUTCH"), "HUD shows CLUTCH tag: " + AutoPlayHumanizer.getStatusTag());

        // 1e. Respects user's manual AutoPlay OFF (never overrides!)
        AutoPlayHumanizer.onMatchEnded();
        gate.flag = false;
        AutoPlayHumanizer.onMatchTick(t + 10000L, true, true, 4, 4, 1, 28.0, 25);
        check(!gate.flag && !AutoPlayHumanizer.isHoldingPause(), "Never turns AutoPlay ON if user manually disabled it");
        check("MANUAL".equals(AutoPlayHumanizer.getStatusTag()), "HUD shows MANUAL when user turned AP off");

        // 1f. Fail-safe restoration on opponent turn & onMatchEnded()
        gate.flag = true;
        AutoPlayHumanizer.onMatchTick(t + 12000L, true, false, 4, 4, 1, 28.0, 25);
        AutoPlayHumanizer.onMatchTick(t + 13000L, true, true, 5, 4, 1, 28.0, 25);
        check(!gate.flag && AutoPlayHumanizer.isHoldingPause(), "Paused on fresh turn");
        AutoPlayHumanizer.onMatchEnded();
        check(gate.flag && !AutoPlayHumanizer.isHoldingPause(), "onMatchEnded() restores AutoPlay flag=true cleanly");

        // === 2. Inter-Match Human Lobby Breather (3.2s..13.5s) ===
        StealthConfig.sessionLimitEnabled = false;
        StealthConfig.dailyMatchCap = 0;
        StealthConfig.antiStreakMax = 0;
        StealthConfig.tiltWalkAwayEnabled = false;
        StealthConfig.humanAutoPlayEnabled = true;
        StealthConfig.save();

        int mask20kTo10m = 0;
        for (int b = 5; b <= 15; b++) mask20kTo10m |= (1 << b);
        long now = 1_700_000_100_000L;
        // With Human AP ON, lobby stays smooth without interrupting nativeAutoQueueTick's state machine
        AqTuner.recordFullOutcomeAt(0, 10, true, GameMemoryProbe.BREAK_OPPONENT,
                false, false, SmartAutoQueueBrain.MODE_STRIKE, now);
        String smoothLobby = AqTuner.tuneAt(baseCfg8(mask20kTo10m), now + 500L);
        check(smoothLobby.contains("\"enabled\":true"), "Post-match lobby keeps enabled:true so nativeAutoQueueTick scrolls smoothly");
        check(Integer.bitCount(extractInt(smoothLobby, "tables8BallMask")) == 1, "Next target table planned cleanly after match");

        // Startup coins == 0L must NEVER pick the biggest table (Berlin/10M) via Long.MAX_VALUE!
        SmartAutoQueueBrain.Decision dZero = SmartAutoQueueBrain.decideV21(
                0, mask20kTo10m | (1 << 19), 0L, 100, false, false, true, true, 12,
                0L, 0, 0, 12, 0, 0, 0L, true, true);
        check(SmartAutoQueueBrain.entryFee(0, dZero.tier) <= 10_000L,
                "Startup coins==0L stays capped <=20K (never jumps to Berlin 50M!), got " + dZero.tierLabel);

        // === 3. Live Opponent Bot Profiler (Cheto <1.65s/shot vs Human Pro 4.6s/shot) ===
        FakeProbe fp = new FakeProbe();
        GameMemoryProbe.setTestBackendForTest(fp);
        GameMemoryProbe.beginMatch();
        long pt = now + 50_000L;
        // Simulate fast Cheto bot: 4 shots spaced 1.15s apart!
        fp.cue = false; fp.oppTurns = 1; fp.lastSide = -1; fp.oppWinStreak = 9; fp.oppCueLevel = 1;
        for (int s = 0; s <= 4; s++) {
            fp.shotId = s;
            GameMemoryProbe.pollIfDue(pt + s * 1150L, true);
        }
        check(GameMemoryProbe.isOpponentBotProfile(), "Sub-1.65s/shot opponent flagged as BOT! (" + GameMemoryProbe.getOpponentHudTag() + ")");
        check(GameMemoryProbe.getOpponentHudTag().contains("BOT!"), "Opponent HUD tag shows BOT!");

        // Simulate skilled human pro: 4 shots spaced 4.6s apart (even with streak 10)
        GameMemoryProbe.beginMatch();
        fp.oppWinStreak = 10; fp.oppCueLevel = 10;
        for (int s = 0; s <= 4; s++) {
            fp.shotId = s;
            GameMemoryProbe.pollIfDue(pt + 20_000L + s * 4600L, true);
        }
        check(!GameMemoryProbe.isOpponentBotProfile(), "4.6s/shot skilled human NOT falsely flagged (" + GameMemoryProbe.getOpponentHudTag() + ")");

        // === 4. True Per-Slot Isolation (Acc 1 / Acc 2 / Acc 3) & Legacy Migration ===
        File slotDir = new File(tmpDir, "slot_iso");
        slotDir.mkdirs();
        // Write legacy v21 files before first load to verify one-time Slot 1 migration
        FileOutputStream fos1 = new FileOutputStream(new File(slotDir, "stealth_cfg.properties"));
        fos1.write("sessionMaxMatches=6\ntotalWins=11\n".getBytes("UTF-8"));
        fos1.close();
        FileOutputStream fos2 = new FileOutputStream(new File(slotDir, "aq_brain_v20.properties"));
        fos2.write("g8.matches=15\ng8.denials=2\n".getBytes("UTF-8"));
        fos2.close();

        StealthConfig.setBaseDirForTest(slotDir.getAbsolutePath());
        Humanizer.setBaseDirForTest(slotDir.getAbsolutePath());
        AqTuner.resetForTest();
        StealthConfig.reload(true);
        SmartAutoQueueBrain.reload(true);
        check(StealthConfig.sessionMaxMatches == 6 && StealthConfig.totalWins == 11,
                "Slot 1 auto-migrates legacy stealth_cfg.properties");
        check(SmartAutoQueueBrain.getDenialsObserved(0) == 2,
                "Slot 1 auto-migrates legacy aq_brain_v20.properties");
        StealthConfig.save();
        SmartAutoQueueBrain.save();
        check(new File(slotDir, "stealth_cfg_s1.properties").exists(), "Slot 1 saves to stealth_cfg_s1.properties");
        check(new File(slotDir, "aq_brain_s1.properties").exists(), "Slot 1 saves to aq_brain_s1.properties");

        // Switch to Slot 2 -> completely clean isolated brain & stats!
        Humanizer.switchSlot(null, 2);
        StealthConfig.setActiveSlot(2);
        SmartAutoQueueBrain.onSlotChanged();
        AqTuner.onAccountSlotChanged();
        check(StealthConfig.getActiveSlot() == 2, "Active slot is 2");
        check(StealthConfig.totalWins == 0 && StealthConfig.sessionMaxMatches == 9,
                "Slot 2 starts completely isolated (wins=0, default session=9)");
        check(SmartAutoQueueBrain.getDenialsObserved(0) == 0, "Slot 2 brain has 0 cross-slot denials");

        // Record distinct data in Slot 2
        StealthConfig.totalWins = 3;
        StealthConfig.sessionMaxMatches = 12;
        StealthConfig.save();
        SmartAutoQueueBrain.recordMatchV21(0, 10, false, GameMemoryProbe.BREAK_OPPONENT,
                true, true, false, true, false, 20, 1, 1, 5_000_000L, 4_500_000L, SmartAutoQueueBrain.MODE_STRIKE);
        check(new File(slotDir, "stealth_cfg_s2.properties").exists(), "Slot 2 saves to stealth_cfg_s2.properties");
        check(new File(slotDir, "aq_brain_s2.properties").exists(), "Slot 2 saves to aq_brain_s2.properties");

        // Switch back to Slot 1 -> restores Slot 1 data cleanly
        Humanizer.switchSlot(null, 1);
        StealthConfig.setActiveSlot(1);
        SmartAutoQueueBrain.onSlotChanged();
        check(StealthConfig.totalWins == 11 && StealthConfig.sessionMaxMatches == 6,
                "Switching back to Slot 1 restores Slot 1 stats intact");
        check(SmartAutoQueueBrain.getDenialsObserved(0) == 2,
                "Switching back to Slot 1 restores Slot 1 brain intact");

        // Cross-process vault sync: Humanizer switches vault to Slot 3 -> StealthConfig.reload(true) auto-follows!
        Humanizer.switchSlot(null, 3);
        StealthConfig.reload(true);
        check(StealthConfig.getActiveSlot() == 3, "Cross-process vault activeSlot=3 auto-synced into StealthConfig");
        check(StealthConfig.totalWins == 0, "Slot 3 is clean & isolated from Slots 1 & 2");

        // === 5. Opt-in 3D Spin GLES Overlay Toggle ===
        check(!ShotOverlayController.isEnabled(), "3D Overlay starts OFF by default");
        check(ShotOverlayController.setEnabled(true) && ShotOverlayController.isEnabled(), "3D Overlay toggles ON");
        check(new File(slotDir, "enable_custom_overlay.txt").exists(), "enable_custom_overlay.txt created");
        check(!ShotOverlayController.setEnabled(false) && !ShotOverlayController.isEnabled(), "3D Overlay toggles OFF");

        System.out.println("V22 HUMAN MASTERMIND AUDIT: " + pass + " passed, " + fail + " failed");
        if (fail > 0) System.exit(1);
    }
}
'''

with tempfile.TemporaryDirectory(prefix="v22_audit_") as td:
    td_path = Path(td)
    cls_dir = td_path / "cls"
    data_dir = td_path / "data"
    cls_dir.mkdir()
    data_dir.mkdir()
    harness_java = td_path / "V22HumanAudit.java"
    harness_java.write_text(HARNESS, encoding="utf-8")

    srcs = [
        HUMANIZER,
        DUMPER / "StealthConfig.java",
        DUMPER / "GameMemoryProbe.java",
        DUMPER / "AutoPlayHumanizer.java",
        DUMPER / "P00FortressShield.java",
        DUMPER / "SmartAutoQueueBrain.java",
        DUMPER / "AqTuner.java",
        DUMPER / "SmarterAimEngine.java",
        DUMPER / "ShotOverlayRenderer.java",
        DUMPER / "ShotOverlayController.java",
        harness_java,
    ]
    r1 = subprocess.run([
        str(JAVAC), "-source", "8", "-target", "8",
        "-cp", str(ANDROID_JAR),
        "-d", str(cls_dir), *[str(s) for s in srcs]
    ], capture_output=True, text=True)
    if r1.returncode != 0:
        print("JAVAC FAILED:\n", r1.stdout, r1.stderr)
        sys.exit(r1.returncode)

    r2 = subprocess.run([
        str(JAVA), "-cp", f"{cls_dir};{ANDROID_JAR}",
        "V22HumanAudit", str(data_dir)
    ], capture_output=True, text=True)
    print(r2.stdout)
    if r2.stderr:
        print(r2.stderr, file=sys.stderr)
    sys.exit(r2.returncode)
