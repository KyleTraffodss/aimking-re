import subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JDK = Path(r"C:\Users\acera\tools\jdk\jdk-21.0.13+9\bin")
ANDROID_JAR = Path(r"C:\Users\acera\tools\android-sdk\platforms\android-35\android.jar")
DUMPER = ROOT / "v5work" / "dumper" / "com" / "akfree"
HUMANIZER = ROOT / "tools" / "Humanizer.java"

HARNESS = r'''
import com.akfree.AqTuner;
import com.akfree.GameMemoryProbe;
import com.akfree.SmartAutoQueueBrain;
import com.akfree.StealthConfig;
import java.io.File;
import java.nio.file.Files;
import java.nio.file.StandardOpenOption;

public class V24UnknownVetoAudit {
    static int pass = 0, fail = 0;
    static void check(boolean cond, String msg) {
        if (cond) pass++;
        else { fail++; System.out.println("FAIL: " + msg); }
    }
    static void record(int tier, int gotBreak, boolean won, boolean toxic, int hour) {
        SmartAutoQueueBrain.recordMatchV21(0, tier, won, gotBreak, toxic, toxic,
                false, false, false, hour, 0, 0, 1_000_000L, 10_000_000L,
                SmartAutoQueueBrain.MODE_PROBE);
    }
    static void recordForGame(int gameType, int tier, int gotBreak) {
        SmartAutoQueueBrain.recordMatchV21(gameType, tier, true, gotBreak, false, false,
                false, false, false, 8, 0, 0, 1_000_000L, 10_000_000L,
                SmartAutoQueueBrain.MODE_PROBE);
    }
    static String property(String text, String key) {
        for (String line : text.split("\\r?\\n")) {
            if (line.startsWith(key + "=")) return line.substring(key.length() + 1);
        }
        return "";
    }
    static String cfg(int mask, long nowMs) throws Exception {
        return "{\"tables8BallMask\":" + mask + ",\"gameType\":0,\"tableSelection\":1,"
                + "\"maximumTable8Ball\":0,\"lowerSteps8BallMin\":0,\"lowerSteps8BallMax\":0,"
                + "\"tables9BallMask\":511,\"coinPercentage\":100,\"enabled\":true}";
    }
    static void pauseDefaults() {
        StealthConfig.sessionLimitEnabled = false;
        StealthConfig.dailyMatchCap = 0;
        StealthConfig.antiStreakMax = 0;
        StealthConfig.shadowPoolGuard = false;
        StealthConfig.tiltWalkAwayEnabled = false;
        StealthConfig.winRateGovernor = false;
        StealthConfig.sessionWarmupEnabled = false;
        StealthConfig.smartAutoQueueEnabled = true;
        StealthConfig.smartBreakSteering = true;
        StealthConfig.smartBurnCheap = true;
        StealthConfig.smartRiskPct = 12;
        StealthConfig.cheaterHourShield = true;
        StealthConfig.save();
    }
    static void fresh(File parent, String name) {
        File dir = new File(parent, name);
        dir.mkdirs();
        StealthConfig.setBaseDirForTest(dir.getAbsolutePath());
        SmartAutoQueueBrain.resetBrain();
        AqTuner.resetForTest();
        pauseDefaults();
    }
    public static void main(String[] args) throws Exception {
        File root = new File(args[0]);
        fresh(root, "cold");
        check(SmartAutoQueueBrain.predictNextMyBreakProb(0) == 0.5,
                "cold break state has neutral fallback, not a claim");
        check(SmartAutoQueueBrain.getBreakAltPct(0) == -1, "cold alternation is UNKNOWN (-1)");
        check(SmartAutoQueueBrain.getHudSummary(0).contains("UNKNOWN"), "cold HUD says UNKNOWN");
        check(SmartAutoQueueBrain.getUebaHudLine(0).contains("Pool: UNKNOWN"),
                "no rolling shadow evidence is UNKNOWN rather than CLEAN");

        int[] sequence = {GameMemoryProbe.BREAK_OPPONENT, GameMemoryProbe.BREAK_OURS,
                GameMemoryProbe.BREAK_OPPONENT, GameMemoryProbe.BREAK_OURS};
        for (int b : sequence) record(13, b, true, false, 8);
        check(SmartAutoQueueBrain.getBreakTransitionCount(0) == 3, "four observed matches give three transitions");
        check(SmartAutoQueueBrain.getBreakEvidenceCount(0) == 3, "four known matches give three consecutive valid pairs");
        File brainFile = new File(StealthConfig.getBaseDir(), "aq_brain_s1.properties");
        String before = new String(Files.readAllBytes(brainFile.toPath()), "UTF-8");
        String myBefore = property(before, "g8.winMyA");
        String oppBefore = property(before, "g8.winOppA");
        record(13, GameMemoryProbe.BREAK_UNKNOWN, true, false, 8);
        String after = new String(Files.readAllBytes(brainFile.toPath()), "UTF-8");
        check(property(after, "g8.winMyA").equals(myBefore), "UNKNOWN does not train own-break posterior");
        check(property(after, "g8.winOppA").equals(oppBefore), "UNKNOWN does not train opponent-break posterior");
        check(property(after, "g8.lastBrk").equals("0"), "UNKNOWN invalidates last known break adjacency");
        check(SmartAutoQueueBrain.getBreakTransitionCount(0) == 3, "UNKNOWN increments no transition");
        check(SmartAutoQueueBrain.getBreakAltPct(0) == -1, "insufficient evidence remains UNKNOWN");

        record(13, GameMemoryProbe.BREAK_OPPONENT, true, false, 8);
        check(SmartAutoQueueBrain.getBreakTransitionCount(0) == 3,
                "post-gap known break is an anchor, never an invented previous adjacency");
        check(property(new String(Files.readAllBytes(brainFile.toPath()), "UTF-8"), "g8.winMyA").equals(myBefore),
                "post-gap anchor does not fabricate own-break outcomes");
        int[] trailing = {GameMemoryProbe.BREAK_OURS, GameMemoryProbe.BREAK_OPPONENT,
                GameMemoryProbe.BREAK_OURS, GameMemoryProbe.BREAK_OPPONENT};
        for (int b : trailing) record(13, b, true, false, 8);
        check(SmartAutoQueueBrain.getBreakTransitionCount(0) == 7, "four adjacent observations reopen learning");
        check(SmartAutoQueueBrain.getBreakAltPct(0) >= 0, "sufficient observed transitions unlock display");
        check(SmartAutoQueueBrain.predictNextMyBreakProb(0) >= 0.62, "learned opponent-break transition yields own-break probability");
        check(SmartAutoQueueBrain.getHudSummary(0).contains("Brk:"), "known HUD retains break context");

        // Reset Break Cycle clears the short-term evidence chain in both modes and persists brkChain=0.
        fresh(root, "reset_break_cycle");
        int[] resetSequence = {GameMemoryProbe.BREAK_OPPONENT, GameMemoryProbe.BREAK_OURS,
                GameMemoryProbe.BREAK_OPPONENT, GameMemoryProbe.BREAK_OURS,
                GameMemoryProbe.BREAK_OPPONENT, GameMemoryProbe.BREAK_OURS};
        for (int b : resetSequence) {
            recordForGame(0, 13, b);
            recordForGame(1, 4, b);
        }
        check(SmartAutoQueueBrain.getBreakEvidenceCount(0) >= 4
                        && SmartAutoQueueBrain.hasBreakPredictionEvidence(0),
                "reset fixture has sufficient 8-Ball break evidence before reset");
        check(SmartAutoQueueBrain.getBreakEvidenceCount(1) >= 4
                        && SmartAutoQueueBrain.hasBreakPredictionEvidence(1),
                "reset fixture has sufficient 9-Ball break evidence before reset");
        int transitions8BeforeReset = SmartAutoQueueBrain.getBreakTransitionCount(0);
        int transitions9BeforeReset = SmartAutoQueueBrain.getBreakTransitionCount(1);
        SmartAutoQueueBrain.resetBreakCycle();
        check(SmartAutoQueueBrain.getBreakEvidenceCount(0) == 0, "resetBreakCycle clears 8-Ball breakChain");
        check(SmartAutoQueueBrain.getBreakEvidenceCount(1) == 0, "resetBreakCycle clears 9-Ball breakChain");
        check(!SmartAutoQueueBrain.hasBreakPredictionEvidence(0)
                        && !SmartAutoQueueBrain.hasBreakPredictionEvidence(1),
                "resetBreakCycle invalidates break prediction evidence in both modes");
        check(SmartAutoQueueBrain.predictNextMyBreakProb(0) == 0.5
                        && SmartAutoQueueBrain.getBreakAltPct(0) == -1,
                "resetBreakCycle returns break guidance to UNKNOWN");
        check(SmartAutoQueueBrain.getBreakTransitionCount(0) == transitions8BeforeReset
                        && SmartAutoQueueBrain.getBreakTransitionCount(1) == transitions9BeforeReset,
                "resetBreakCycle preserves cumulative transition statistics");
        File resetBrainFile = new File(StealthConfig.getBaseDir(), "aq_brain_s1.properties");
        String resetFile = new String(Files.readAllBytes(resetBrainFile.toPath()), "UTF-8");
        check("0".equals(property(resetFile, "g8.brkChain"))
                        && "0".equals(property(resetFile, "g9.brkChain")),
                "resetBreakCycle persists brkChain=0 for both modes");
        recordForGame(0, 13, GameMemoryProbe.BREAK_OURS);
        check(SmartAutoQueueBrain.getBreakEvidenceCount(0) == 0
                        && !SmartAutoQueueBrain.hasBreakPredictionEvidence(0),
                "one post-reset anchor cannot revive stale 8-Ball chain");
        recordForGame(1, 4, GameMemoryProbe.BREAK_OPPONENT);
        check(SmartAutoQueueBrain.getBreakEvidenceCount(1) == 0
                        && !SmartAutoQueueBrain.hasBreakPredictionEvidence(1),
                "one post-reset anchor cannot revive stale 9-Ball chain");
        for (int i = 0; i < 3; i++) {
            recordForGame(0, 13, (i % 2 == 0) ? GameMemoryProbe.BREAK_OPPONENT : GameMemoryProbe.BREAK_OURS);
        }
        check(SmartAutoQueueBrain.getBreakEvidenceCount(0) == 3
                        && !SmartAutoQueueBrain.hasBreakPredictionEvidence(0),
                "post-reset chain needs four fresh adjacent transitions");
        recordForGame(0, 13, GameMemoryProbe.BREAK_OURS);
        check(SmartAutoQueueBrain.getBreakEvidenceCount(0) == 4
                        && SmartAutoQueueBrain.hasBreakPredictionEvidence(0),
                "fourth fresh post-reset transition reopens evidence gate");

        // One observed-hot table must not return through a fallback or become a 1 << -1 mask.
        fresh(root, "ev_veto");
        long nowMs = 1_798_000_000_000L;
        int hour = StealthConfig.currentHour(nowMs);
        for (int i = 0; i < 4; i++) record(5, GameMemoryProbe.BREAK_OPPONENT, false, true, hour);
        SmartAutoQueueBrain.Decision veto = SmartAutoQueueBrain.decideV21(
                0, 1 << 5, 10_000_000L, 100, false, false, true, true, 12,
                10_000_000L, 0, 0, hour, 1, 1, 1_000_000L, false, false);
        check(SmartAutoQueueBrain.isHourTierHot(0, hour, 5), "fixture genuinely marks the table hot");
        check(SmartAutoQueueBrain.getQuarantinedCount(0) > 0, "fixture genuinely quarantines the table");
        check(veto.tier == SmartAutoQueueBrain.TIER_VETO, "hot/quarantined table cannot be selected");
        check(SmartAutoQueueBrain.decideV21(0, 0, 10_000_000L, 100, false, false, true, true, 12,
                10_000_000L, 0, 0, hour, 1, 1, 1_000_000L, false, false).tier == SmartAutoQueueBrain.TIER_VETO,
                "explicit empty user mask is a veto, not an all-table fallback");
        check("NO VALID TABLE".equals(veto.tierLabel), "veto return carries a valid-table sentinel");
        check(Double.isNaN(veto.expectedRoi), "no valid-table ROI is UNKNOWN, not a fabricated number");
        String raw = cfg(1 << 5, nowMs);
        String held = AqTuner.tuneAt(raw, nowMs);
        check(held.contains("\"enabled\":false"), "veto disables AutoQueue, not an invalid native bitmask");
        check(held.contains("\"tables8BallMask\":" + (1 << 5)), "veto preserves original mask exactly");
        check("TABLE VETO".equals(StealthConfig.pauseReason), "pause reason records TABLE VETO");
        check(StealthConfig.cooldownUntilMs == nowMs + 30_000L, "bounded veto re-evaluation is 30 seconds");
        check(AqTuner.effectiveConfigVersion(123L) > 123L, "veto changes native effective configuration version");
        check(AqTuner.tuneAt(raw, nowMs + 1_000L).contains("\"enabled\":false"), "memoized veto remains disabled");

        SmartAutoQueueBrain.resetBrain();
        String resumed = AqTuner.tuneAt(raw, nowMs + 30_001L);
        check(resumed.contains("\"enabled\":true"), "valid table after cooldown re-enables AutoQueue");
        check(resumed.contains("\"maximumTable8Ball\":0"), "resumed table keeps native maximumTable invariant");
        check(resumed.contains("\"lowerSteps8BallMin\":0") && resumed.contains("\"lowerSteps8BallMax\":0"),
                "resumed table keeps both native lower-step invariants");

        // Align-8Ball shield requires a learned opponent-break next prediction, but all four burn tiers are hot.
        fresh(root, "shield_veto");
        // Hot-tier evidence requires no break claim: only a synthetic observed bot and a lost outcome.
        for (int tier = 0; tier <= 3; tier++) {
            for (int i = 0; i < 4; i++) {
                SmartAutoQueueBrain.recordMatchV21(0, tier, false, GameMemoryProbe.BREAK_UNKNOWN,
                        false, true, false, false, false, hour, 0, 0, 1_000_000L, 10_000_000L,
                        SmartAutoQueueBrain.MODE_PROBE);
            }
        }
        int[] observedShieldHistory = {GameMemoryProbe.BREAK_OPPONENT, GameMemoryProbe.BREAK_OURS,
                GameMemoryProbe.BREAK_OPPONENT, GameMemoryProbe.BREAK_OURS, GameMemoryProbe.BREAK_OURS};
        for (int observedBreak : observedShieldHistory) record(5, observedBreak, true, false, hour);
        check(SmartAutoQueueBrain.predictNextMyBreakProb(0) <= 0.38, "shield prediction fixture is learned and low");
        System.out.println("SHIELD_DIAG p=" + SmartAutoQueueBrain.predictNextMyBreakProb(0)
                + " chain=" + SmartAutoQueueBrain.getBreakEvidenceCount(0)
                + " hot0=" + SmartAutoQueueBrain.isHourTierHot(0, hour, 0)
                + " hot3=" + SmartAutoQueueBrain.isHourTierHot(0, hour, 3));
        SmartAutoQueueBrain.Decision shield = SmartAutoQueueBrain.decideV21(
                0, (1 << 6) - 1, 10_000_000L, 100, false, false, true, true, 12,
                10_000_000L, 0, 0, hour, 2, 2, 1_000_000L, false, false);
        check(shield.mode == SmartAutoQueueBrain.MODE_PROBE && shield.tier == SmartAutoQueueBrain.TIER_VETO,
                "hard veto applies to cheap-burn SHIELD fallback too");

        // An event or non-smart manual AutoQueue config is not rewritten by the smart selector.
        String event = cfg(1 << 5, nowMs).replace("\"gameType\":0", "\"gameType\":2");
        check(event.equals(AqTuner.tuneAt(event, nowMs + 40_000L)), "event table config is untouched");
        StealthConfig.smartAutoQueueEnabled = false;
        StealthConfig.cheaterHourShield = false;
        StealthConfig.forceSafeTables = false;
        StealthConfig.save();
        StealthConfig.cooldownUntilMs = 0;
        StealthConfig.pauseReason = "";
        AqTuner.resetForTest();
        String manual = cfg((1 << 12) | (1 << 15), nowMs);
        check(manual.equals(AqTuner.tuneAt(manual, nowMs + 40_100L)), "manual native mask is unchanged when Smart is OFF");

        System.out.println("V24 UNKNOWN + HARD VETO AUDIT: " + pass + " passed, " + fail + " failed");
        if (fail > 0) System.exit(1);
    }
}
'''

with tempfile.TemporaryDirectory(prefix="ak_v24_unknown_veto_") as td:
    root = Path(td)
    (root / "V24UnknownVetoAudit.java").write_text(HARNESS, encoding="utf-8")
    srcs = [str(p) for p in (DUMPER / name for name in
            ["AqTuner.java", "GameMemoryProbe.java", "AutoPlayHumanizer.java", "SmartAutoQueueBrain.java",
             "StealthConfig.java", "P00FortressShield.java"])]
    srcs += [str(root / "V24UnknownVetoAudit.java"),
             str(ROOT / "tools" / "Humanizer.java")]
    cmd = [str(JDK / "javac.exe"), "-source", "8", "-target", "8",
           "-cp", str(ANDROID_JAR),
           "-d", str(root), *srcs]
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=root)
    print("JAVAC_EXIT", result.returncode)
    if result.stdout: print(result.stdout)
    if result.stderr: print(result.stderr)
    if result.returncode != 0: sys.exit(1)
    classes = [str(p.relative_to(root)) for p in root.rglob("*.class")]
    run = subprocess.run([str(JDK / "java.exe"), "-cp", f"{root};{ANDROID_JAR}",
                          "V24UnknownVetoAudit", str(root / "state")],
                         capture_output=True, text=True, cwd=root)
    print(run.stdout, end="")
    if run.stderr: print(run.stderr, file=sys.stderr)
    sys.exit(run.returncode)
