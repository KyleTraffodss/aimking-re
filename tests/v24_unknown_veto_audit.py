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
import com.akfree.Humanizer;
import com.akfree.P00FortressShield;
import com.akfree.SmartAutoQueueBrain;
import com.akfree.StealthConfig;
import java.io.File;
import java.lang.reflect.Field;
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
    static String fieldString(String name) throws Exception {
        Field f = P00FortressShield.class.getDeclaredField(name);
        f.setAccessible(true);
        Object v = f.get(null);
        return v == null ? "" : String.valueOf(v);
    }
    static boolean fieldBool(String name) throws Exception {
        Field f = P00FortressShield.class.getDeclaredField(name);
        f.setAccessible(true);
        return f.getBoolean(null);
    }
    static void setFieldBool(String name, boolean value) throws Exception {
        Field f = P00FortressShield.class.getDeclaredField(name);
        f.setAccessible(true);
        f.setBoolean(null, value);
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

        // A malformed numeric field in one vault entry must not discard valid slots or overwrite the vault.
        File vaultDir = new File(root, "humanizer_malformed_vault");
        vaultDir.mkdirs();
        Humanizer.setBaseDirForTest(vaultDir.getAbsolutePath());
        File vaultFile = new File(vaultDir, "humanizer_vault.properties");
        String originalVault = "# valid vault with corrupt trailing numeric fields\n"
                + "activeSlot=2\n"
                + "slot1_seed=deadbeef\n"
                + "slot1_profile=0\n"
                + "slot2_seed=1234567890abcdef\n"
                + "slot2_profile=1\n"
                + "slot3_seed=fedcba9876543210\n"
                + "slot3_profile=2\n"
                + "slot1_profile=notanumber\n"
                + "slot2_seed=nothex\n"
                + "slot3_profile=oops\n"
                + "activeSlot=notanumber\n";
        Files.write(vaultFile.toPath(), originalVault.getBytes("UTF-8"));
        int loadedSlot = Humanizer.getActiveSlot(null);
        String loadedSummary = Humanizer.getCurrentSummary(null);
        String afterVault = new String(Files.readAllBytes(vaultFile.toPath()), "UTF-8");
        check(loadedSlot == 2, "Malformed vault fields preserve valid activeSlot (got " + loadedSlot + ")");
        check(loadedSummary.startsWith("[A2] ") && loadedSummary.contains("SM-A325F (mt6768)"),
                "Malformed vault fields preserve valid slot 2 profile (got " + loadedSummary + ")");
        check(originalVault.equals(afterVault),
                "Malformed vault load does not overwrite the vault with fresh identities");
        String vaultDeviceId1 = Humanizer.deviceId(null);
        String vaultDeviceId2 = Humanizer.deviceId(null);
        check(vaultDeviceId1.length() == 64 && vaultDeviceId1.equals(vaultDeviceId2)
                        && !vaultDeviceId1.equals("0000000000000000000000000000000000000000000000000000000000000000"),
                "Malformed vault still yields a stable non-fallback device id");

        // Malformed HUD/CSV fields in a brain state file must be skipped without partial load or stale cache.
        fresh(root, "reload_partial");
        for (int i = 0; i < 4; i++) {
            SmartAutoQueueBrain.recordMatchV21(0, 13, false, GameMemoryProbe.BREAK_OPPONENT,
                    true, true, false, true, false, 22, 1, 1, 10_000_000L, 10_000_000L,
                    SmartAutoQueueBrain.MODE_STRIKE);
        }
        check(SmartAutoQueueBrain.isHourTierHot(0, 22, 13), "reload fixture marks (22,13) hot");
        File partialBrain = new File(StealthConfig.getBaseDir(), "aq_brain_s1.properties");
        long partialOldMtime = SmartAutoQueueBrain.getCachedMtime();
        String partialContent = "g8.matches=7\n"
                + "g8.denials=3\n"
                + "hud.tier=13\n"
                + "hud.gt=notanint\n"
                + "hud.mode=2\n";
        Files.write(partialBrain.toPath(), partialContent.getBytes("UTF-8"));
        partialBrain.setLastModified(partialOldMtime + 5000L);
        long reloadNow = System.currentTimeMillis() + 10_000L;
        boolean partialReloaded = SmartAutoQueueBrain.reloadIfDiskChanged(reloadNow);
        check(partialReloaded, "Malformed HUD line does not abort a changed brain reload");
        check(SmartAutoQueueBrain.getCachedMtime() == partialBrain.lastModified(),
                "Successful reload with malformed HUD line updates cachedMtime");
        check(SmartAutoQueueBrain.getDenialsObserved(0) == 3,
                "Valid brain keys before malformed line are applied");
        String partialHud = SmartAutoQueueBrain.getHudSummary(0);
        check(partialHud.contains("SHIELD"),
                "Valid HUD keys after malformed line are applied (got " + partialHud + ")");
        check(!SmartAutoQueueBrain.isHourTierHot(0, 22, 13),
                "Successful reload still clears pre-reset heatmap cells");

        // A failed I/O read must not clear the heatmap or mutate cached brain state.
        fresh(root, "reload_io_failure");
        for (int i = 0; i < 4; i++) {
            SmartAutoQueueBrain.recordMatchV21(0, 13, false, GameMemoryProbe.BREAK_OPPONENT,
                    true, true, false, true, false, 22, 1, 1, 10_000_000L, 10_000_000L,
                    SmartAutoQueueBrain.MODE_STRIKE);
        }
        check(SmartAutoQueueBrain.isHourTierHot(0, 22, 13), "I/O failure fixture marks (22,13) hot");
        File ioBrain = new File(StealthConfig.getBaseDir(), "aq_brain_s1.properties");
        long ioOldMtime = SmartAutoQueueBrain.getCachedMtime();
        int ioTransitionsBefore = SmartAutoQueueBrain.getBreakTransitionCount(0);
        int ioDenialsBefore = SmartAutoQueueBrain.getDenialsObserved(0);
        boolean ioDeleted = ioBrain.delete();
        boolean ioDirMade = ioDeleted && ioBrain.mkdir();
        if (ioDirMade) ioBrain.setLastModified(ioOldMtime + 5000L);
        check(ioDirMade, "I/O failure fixture replaces brain file with a directory");
        boolean ioReload = SmartAutoQueueBrain.reloadAt(true, System.currentTimeMillis() + 20_000L);
        check(!ioReload, "Unreadable brain path reports reload failure");
        check(SmartAutoQueueBrain.isHourTierHot(0, 22, 13),
                "Failed brain reload preserves existing heatmap instead of clearing it");
        check(SmartAutoQueueBrain.getCachedMtime() == ioOldMtime,
                "Failed brain reload preserves cachedMtime");
        check(SmartAutoQueueBrain.getBreakTransitionCount(0) == ioTransitionsBefore
                        && SmartAutoQueueBrain.getDenialsObserved(0) == ioDenialsBefore,
                "Failed brain reload preserves existing counters");

        // Missing active brain file is treated as no-change without wiping in-memory state.
        fresh(root, "reload_missing");
        SmartAutoQueueBrain.recordMatchV21(0, 13, false, GameMemoryProbe.BREAK_OPPONENT,
                true, true, false, true, false, 22, 1, 1, 10_000_000L, 10_000_000L,
                SmartAutoQueueBrain.MODE_STRIKE);
        File missingBrain = new File(StealthConfig.getBaseDir(), "aq_brain_s1.properties");
        check(missingBrain.delete(), "Missing-file fixture deletes active brain file");
        boolean missingReloaded = SmartAutoQueueBrain.reloadIfDiskChanged(System.currentTimeMillis() + 30_000L);
        check(!missingReloaded, "Missing active brain file reports no reload");
        check(SmartAutoQueueBrain.getDenialsObserved(0) == 1,
                "Missing active brain file preserves existing in-memory state");

        // A vault tuple change with the same slot+seed must re-apply Build/AID/GAID state.
        File p00Dir = new File(root, "p00_identity_tuple");
        p00Dir.mkdirs();
        StealthConfig.setBaseDirForTest(p00Dir.getAbsolutePath());
        P00FortressShield.resetForTest();
        File p00Vault = new File(p00Dir, "humanizer_vault.properties");
        String p00Seed = "1234abcd5678ef90";
        String p00VaultA = "activeSlot=1\n"
                + "slot1_seed=" + p00Seed + "\n"
                + "slot1_profile=3\n"
                + "slot1_model=SM-A546E\n"
                + "slot1_board=s5e8835\n"
                + "slot1_codename=a54x\n"
                + "slot1_brand=samsung\n";
        Files.write(p00Vault.toPath(), p00VaultA.getBytes("UTF-8"));
        P00FortressShield.applyP00IdentityIfNeeded(1_798_100_000_000L);
        String p00AidA = P00FortressShield.deriveSlotAndroidId(p00Seed, "SM-A546E");
        String p00GaidA = P00FortressShield.deriveSlotGaid(p00Seed, "SM-A546E");
        check(p00AidA.equals(fieldString("activeFakeAndroidId")),
                "Initial P00 identity applies derived ANDROID_ID (" + fieldString("activeFakeAndroidId") + ")");
        check(p00GaidA.equals(fieldString("activeFakeGaid")), "Initial P00 identity applies derived GAID");
        setFieldBool("androidIdVerified", true);
        String p00VaultB = "activeSlot=1\n"
                + "slot1_seed=" + p00Seed + "\n"
                + "slot1_profile=7\n"
                + "slot1_model=CPH2477\n"
                + "slot1_board=mt6833\n"
                + "slot1_codename=OP565BL1\n"
                + "slot1_brand=OPPO\n";
        Files.write(p00Vault.toPath(), p00VaultB.getBytes("UTF-8"));
        P00FortressShield.applyP00IdentityIfNeeded(1_798_100_001_000L);
        String p00AidB = P00FortressShield.deriveSlotAndroidId(p00Seed, "CPH2477");
        String p00GaidB = P00FortressShield.deriveSlotGaid(p00Seed, "CPH2477");
        check(!fieldBool("androidIdVerified"),
                "Same slot+seed but changed model/profile invalidates androidIdVerified");
        check(p00AidB.equals(fieldString("activeFakeAndroidId")),
                "Same slot+seed but changed model reinjects the new derived ANDROID_ID");
        check(p00GaidB.equals(fieldString("activeFakeGaid")),
                "Same slot+seed but changed model applies the new derived GAID");
        check(fieldString("appliedIdentityKey").contains("CPH2477")
                        && fieldString("appliedIdentityKey").contains("OP565BL1")
                        && fieldString("appliedIdentityKey").contains("mt6833")
                        && fieldString("appliedIdentityKey").contains("OPPO"),
                "Applied identity key tracks the full model/board/codename/brand tuple");
        setFieldBool("androidIdVerified", true);
        String p00VaultC = "activeSlot=1\n"
                + "slot1_seed=" + p00Seed + "\n"
                + "slot1_profile=7\n"
                + "slot1_model=CPH2477\n"
                + "slot1_board=changedboard\n"
                + "slot1_codename=changedcode\n"
                + "slot1_brand=changedbrand\n";
        Files.write(p00Vault.toPath(), p00VaultC.getBytes("UTF-8"));
        P00FortressShield.applyP00IdentityIfNeeded(1_798_100_002_000L);
        check(!fieldBool("androidIdVerified")
                        && fieldString("appliedIdentityKey").contains("changedboard")
                        && fieldString("appliedIdentityKey").contains("changedcode")
                        && fieldString("appliedIdentityKey").contains("changedbrand"),
                "Same model but changed board/codename/brand also triggers identity re-apply");
        File notADirectory = new File(root, "p00_not_a_directory");
        Files.write(notADirectory.toPath(), "x".getBytes("UTF-8"));
        StealthConfig.setBaseDirForTest(notADirectory.getAbsolutePath());
        P00FortressShield.applyP00IdentityIfNeeded(1_798_100_003_000L);
        check("NO_VAULT".equals(P00FortressShield.getIdentityStatus())
                        && !fieldBool("androidIdVerified")
                        && "".equals(fieldString("appliedIdentityKey"))
                        && "".equals(fieldString("activeFakeAndroidId"))
                        && "".equals(fieldString("activeFakeGaid")),
                "Unavailable vault clears applied identity key and verified flags");
        P00FortressShield.resetForTest();

        // Disabling session cap / break range must clear only a session BREAK cooldown.
        fresh(root, "cooldown_reason");
        long cooldownNow = System.currentTimeMillis();
        long futureCooldown = cooldownNow + 30L * 60L * 1000L;
        StealthConfig.dailyMatchCap = 0;
        StealthConfig.dailyProfitCapCoins = 0L;
        for (String reason : new String[] { "STOP-LOSS", "TILT BREAK", "STREAK COOL", "SHADOW POOL", "TABLE VETO" }) {
            StealthConfig.cooldownUntilMs = futureCooldown;
            StealthConfig.pauseReason = reason;
            StealthConfig.clearSessionOnlyCooldown();
            check(StealthConfig.cooldownUntilMs == futureCooldown && reason.equals(StealthConfig.pauseReason),
                    "Disabling session limit preserves " + reason + " cooldown");
        }
        StealthConfig.cooldownUntilMs = futureCooldown;
        StealthConfig.pauseReason = "BREAK";
        StealthConfig.clearSessionOnlyCooldown();
        check(StealthConfig.cooldownUntilMs == 0L && "".equals(StealthConfig.pauseReason),
                "Disabling session limit clears a BREAK cooldown");
        StealthConfig.cooldownUntilMs = futureCooldown;
        StealthConfig.pauseReason = "";
        StealthConfig.clearSessionOnlyCooldown();
        check(StealthConfig.cooldownUntilMs == 0L,
                "Disabling session limit clears an untagged session cooldown");
        StealthConfig.dayKey = StealthConfig.currentDayKey(cooldownNow);
        StealthConfig.dailyMatchCap = 30;
        StealthConfig.dailyMatches = 30;
        StealthConfig.cooldownUntilMs = futureCooldown;
        StealthConfig.pauseReason = "BREAK";
        StealthConfig.clearSessionOnlyCooldown();
        check(StealthConfig.cooldownUntilMs == futureCooldown && "BREAK".equals(StealthConfig.pauseReason),
                "Reached daily cap still blocks clearing a BREAK cooldown");
        StealthConfig.dailyMatchCap = 0;
        StealthConfig.dailyMatches = 0;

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
