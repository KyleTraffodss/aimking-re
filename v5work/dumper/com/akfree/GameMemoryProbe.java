package com.akfree;

import java.io.BufferedReader;
import java.io.FileReader;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.List;

/**
 * Lightweight, zero-disk live memory telemetry probe for 8 Ball Pool's GameManager.
 *
 * Verified offsets against lib/libgame_dump.so (81.7 MB live dump from OPPO CPH2637, 8BP 56.36.3):
 *  - MainManager* global .bss RVA: 0x04e9d258 (live-verified in P00)
 *  - MainManager->mCurrentScene:   +0x408 (CCNode*)
 *  - CCNode->_children:            +0x2d8 (CCArray* -> +0x08 ccArray{num @ +0, arr @ +0x10})
 *  - GameManager->mVisualCue:      +0x500 (VisualCue* -> +0x3ff mEnabled byte)
 *  - GameManager->mPlayer:         +0x558 (PoolPlayer*)
 *  - GameManager->mOpponent:       +0x560 (PoolPlayer*)
 *  - GameManager->_gameGeneration: +0x568 (uint32)
 *  - GameManager->mPlayerWins:     +0x654 (uint32)
 *  - GameManager->mOpponentWins:   +0x658 (uint32)
 *  - GameManager->_serverPot:      +0x670 (uint32)
 *  - GameManager->mCurrentShotId:  +0x6b4 (uint32)
 *  - GameManager->mLastPlayer:     +0x738 (PoolPlayer*)
 *  - GameManager->mPlayersTurnNumber:  +0x740 (uint32, single write site 0x02dd9d60)
 *  - GameManager->mOpponentTurnNumber: +0x744 (uint32, single write site 0x02ddad18)
 */
public final class GameMemoryProbe {
    public static final int BREAK_UNKNOWN = 0;
    public static final int BREAK_OURS = 1;
    public static final int BREAK_OPPONENT = -1;

    private static final long MAIN_MANAGER_RVA = 0x04e9d258L;
    private static final long MAIN_MGR_SCENE_OFF = 0x408L;
    private static final long CCNODE_CHILDREN_OFF = 0x2d8L;

    private static final long GM_OPP_CUE_ID_OFF = 0x400L;
    private static final long GM_OPP_CUE_LVL_OFF = 0x404L;
    private static final long GM_VISUAL_CUE_OFF = 0x500L;
    private static final long VISUAL_CUE_ENABLED_OFF = 0x3ffL;
    private static final long GM_PLAYER_OFF = 0x558L;
    private static final long GM_OPPONENT_OFF = 0x560L;
    private static final long GM_GAME_GEN_OFF = 0x568L;
    private static final long GM_POTTED_BALLS_OFF = 0x598L;
    private static final long GM_PLAYER_WINS_OFF = 0x654L;
    private static final long GM_OPPONENT_WINS_OFF = 0x658L;
    private static final long GM_SERVER_POT_OFF = 0x670L;
    private static final long GM_OPP_WINSTREAK_OFF = 0x678L;
    private static final long GM_TURN_DURATION_OFF = 0x680L;
    private static final long GM_PLAYER_REM_TIME_OFF = 0x698L;
    private static final long GM_SHOT_ID_OFF = 0x6b4L;
    private static final long GM_LAST_PLAYER_OFF = 0x738L;
    private static final long GM_MY_TURNS_OFF = 0x740L;
    private static final long GM_OPP_TURNS_OFF = 0x744L;

    private static final long POLL_INTERVAL_MS = 250L;
    private static final long MAPS_REFRESH_MIN_MS = 12000L;

    /** Snapshot of current live match state read from GameManager (or injected by unit tests). */
    public static final class MatchSnapshot {
        public boolean probeAvailable;
        public boolean inActiveGame;
        public int gameGen;
        public int myTurns;
        public int oppTurns;
        public int shotId;
        public int serverPot;
        public int playerWins;
        public int opponentWins;
        public boolean cueEnabled;
        /** +1 if lastPlayer == mPlayer, -1 if lastPlayer == mOpponent, 0 otherwise. */
        public int lastPlayerSide;
        // v22 live turn clock & opponent profile fields (verified in libgame_dump.so)
        public int pottedBalls;
        public int oppCueId;
        public int oppCueLevel;
        public int oppWinStreak;
        public double turnDurationSec;
        public double playerRemainingSec;
    }

    /** Optional test hook so offline JVM tests can simulate live GameManager memory cleanly. */
    public interface TestBackend {
        MatchSnapshot sample(long nowMs);
    }

    private static volatile TestBackend testBackend = null;

    private static boolean unsafeAttempted = false;
    private static boolean nonPluginProcess = false;
    private static Object unsafeObj = null;
    private static Method mGetByte = null;
    private static Method mGetInt = null;
    private static Method mGetLong = null;

    private static long[] rStart = new long[0];
    private static long[] rEnd = new long[0];
    private static long lastMapsRefreshMs = 0L;
    private static long cachedGameBase = 0L;
    private static long cachedGameManager = 0L;
    private static long lastPollMs = 0L;
    private static long lastLocateAttemptMs = 0L;

    // Reusable BFS queue (bounded to 48 nodes to guarantee zero UI/tick hitching)
    private static final long[] BFS_QUEUE = new long[48];
    private static final MatchSnapshot REUSABLE_SNAP = new MatchSnapshot();

    // Per-match latched telemetry
    private static int latchedBreak = BREAK_UNKNOWN;
    private static int maxMyTurns = 0;
    private static int maxOppTurns = 0;
    private static int maxShotId = 0;
    private static int latchedServerPot = 0;
    private static int startPlayerWins = -1;
    private static int startOpponentWins = -1;
    private static int lastPlayerWins = -1;
    private static int lastOpponentWins = -1;
    private static boolean sawActiveGameThisMatch = false;
    private static long gameVanishedAtMs = 0L;
    private static boolean everAvailable = false;

    // v22 live turn clock & opponent shot-cadence profiler
    private static boolean curIsMyTurn = false;
    private static int curShotId = 0;
    private static int curPottedBalls = 0;
    private static double curTurnDurationSec = 30.0;
    private static double curRemainingTurnSec = 30.0;
    private static long myTurnStartMs = 0L;
    private static int lastSeenShotId = -1;
    private static long lastOppShotAtMs = 0L;
    private static int oppShotSamples = 0;
    private static long oppShotTotalMs = 0L;
    private static int latchedOppCueLevel = -1;
    private static int latchedOppWinStreak = 0;

    private GameMemoryProbe() {}

    public static synchronized void setTestBackendForTest(TestBackend backend) {
        testBackend = backend;
        resetForTest();
    }

    public static synchronized void resetForTest() {
        cachedGameBase = 0L;
        cachedGameManager = 0L;
        nonPluginProcess = false;
        lastPollMs = 0L;
        lastMapsRefreshMs = 0L;
        everAvailable = (testBackend != null);
        beginMatch();
    }

    /** Resets per-match latches when AqTuner detects a fresh match start. */
    public static synchronized void beginMatch() {
        cachedGameManager = 0L;
        lastLocateAttemptMs = 0L;
        latchedBreak = BREAK_UNKNOWN;
        maxMyTurns = 0;
        maxOppTurns = 0;
        maxShotId = 0;
        latchedServerPot = 0;
        startPlayerWins = -1;
        startOpponentWins = -1;
        lastPlayerWins = -1;
        lastOpponentWins = -1;
        sawActiveGameThisMatch = false;
        gameVanishedAtMs = 0L;
        lastPollMs = 0L;
        curIsMyTurn = false;
        curShotId = 0;
        curPottedBalls = 0;
        curTurnDurationSec = 30.0;
        curRemainingTurnSec = 30.0;
        myTurnStartMs = 0L;
        lastSeenShotId = -1;
        lastOppShotAtMs = 0L;
        oppShotSamples = 0;
        oppShotTotalMs = 0L;
        latchedOppCueLevel = -1;
        latchedOppWinStreak = 0;
    }

    public static synchronized boolean isMyTurnNow() {
        return curIsMyTurn;
    }

    public static synchronized int getCurrentShotId() {
        return curShotId;
    }

    public static synchronized int getCurrentPottedBalls() {
        return curPottedBalls;
    }

    public static synchronized double getRemainingTurnSec(long nowMs) {
        if (!curIsMyTurn || myTurnStartMs <= 0L) return curTurnDurationSec;
        long elapsedMs = Math.max(0L, nowMs - myTurnStartMs);
        double localRem = Math.max(0.0, curTurnDurationSec - (elapsedMs / 1000.0));
        if (curRemainingTurnSec > 0.25 && curRemainingTurnSec <= curTurnDurationSec) {
            // Guard first 600ms of a fresh turn against stale previous-turn low clock readings (<10s)
            if (elapsedMs < 600L && curRemainingTurnSec < 10.0) {
                return localRem;
            }
            return Math.min(localRem, curRemainingTurnSec);
        }
        return localRem;
    }

    /** Returns opponent's observed average seconds per shot (-1.0 if fewer than 2 samples). */
    public static synchronized double getOpponentAvgShotSec() {
        if (oppShotSamples < 2) return -1.0;
        return (oppShotTotalMs / 1000.0) / oppShotSamples;
    }

    public static synchronized int getOpponentCueLevel() {
        return latchedOppCueLevel;
    }

    public static synchronized int getOpponentWinStreak() {
        return latchedOppWinStreak;
    }

    /**
     * Multi-signal live opponent bot/Cheto detector: separates sub-1.65s automated bots from
     * skilled human players (who average 3.5-8s/shot even with maxed Legendary cues).
     */
    public static synchronized boolean isOpponentBotProfile() {
        double avg = getOpponentAvgShotSec();
        if (oppShotSamples >= 3 && avg > 0.0 && avg < 1.65) return true;
        if (oppShotSamples >= 2 && avg > 0.0 && avg < 1.45 && latchedOppWinStreak >= 4) return true;
        if (oppShotSamples >= 3 && avg > 0.0 && avg < 2.05
                && latchedOppCueLevel >= 0 && latchedOppCueLevel <= 2 && latchedOppWinStreak >= 6) {
            return true;
        }
        return false;
    }

    public static synchronized String getOpponentHudTag() {
        double avg = getOpponentAvgShotSec();
        if (avg < 0.0) return "Opp: --";
        if (isOpponentBotProfile()) {
            return String.format("Opp: %.1fs BOT!", avg);
        }
        String cls = (avg >= 3.2) ? " HUMAN" : " FAST";
        return String.format("Opp: %.1fs%s", avg, cls);
    }

    public static synchronized int getLatchedBreak() {
        return latchedBreak;
    }

    public static synchronized int getMaxMyTurns() {
        return maxMyTurns;
    }

    public static synchronized int getMaxOppTurns() {
        return maxOppTurns;
    }

    public static synchronized int getLatchedServerPot() {
        return latchedServerPot;
    }

    public static synchronized boolean sawActiveGameThisMatch() {
        return sawActiveGameThisMatch;
    }

    public static synchronized long getGameVanishedAtMs() {
        return gameVanishedAtMs;
    }

    public static synchronized boolean didPlayerWinCounterIncrement() {
        return startPlayerWins >= 0 && lastPlayerWins > startPlayerWins;
    }

    public static synchronized boolean didOpponentWinCounterIncrement() {
        return startOpponentWins >= 0 && lastOpponentWins > startOpponentWins;
    }

    public static synchronized boolean isProbeAvailable() {
        return everAvailable || testBackend != null;
    }

    /**
     * Polls live GameManager state if at least POLL_INTERVAL_MS has elapsed (or force == true).
     * Returns true if a fresh sample was taken.
     */
    public static synchronized boolean pollIfDue(long nowMs, boolean force) {
        if (!force && lastPollMs > 0L && (nowMs - lastPollMs) < POLL_INTERVAL_MS) {
            return false;
        }
        lastPollMs = nowMs;

        MatchSnapshot snap;
        TestBackend tb = testBackend;
        if (tb != null) {
            snap = tb.sample(nowMs);
            if (snap == null) return false;
        } else {
            snap = sampleNativeMemory(nowMs);
        }

        if (snap.probeAvailable) {
            everAvailable = true;
        }

        if (snap.inActiveGame) {
            sawActiveGameThisMatch = true;
            gameVanishedAtMs = 0L;

            if (snap.serverPot > 0 && latchedServerPot == 0) {
                latchedServerPot = snap.serverPot;
            }
            if (startPlayerWins < 0) startPlayerWins = snap.playerWins;
            if (startOpponentWins < 0) startOpponentWins = snap.opponentWins;
            lastPlayerWins = snap.playerWins;
            lastOpponentWins = snap.opponentWins;

            int prevMaxOppTurns = maxOppTurns;
            if (snap.myTurns > maxMyTurns) maxMyTurns = snap.myTurns;
            if (snap.oppTurns > maxOppTurns) maxOppTurns = snap.oppTurns;
            if (snap.shotId > maxShotId) maxShotId = snap.shotId;
            curShotId = snap.shotId;
            if (snap.pottedBalls >= 0 && snap.pottedBalls <= 16) {
                curPottedBalls = snap.pottedBalls;
            }
            if (snap.oppCueLevel >= 0 && snap.oppCueLevel <= 20) {
                latchedOppCueLevel = snap.oppCueLevel;
            }
            if (snap.oppWinStreak > latchedOppWinStreak && snap.oppWinStreak <= 500) {
                latchedOppWinStreak = snap.oppWinStreak;
            }
            if (snap.turnDurationSec >= 10.0 && snap.turnDurationSec <= 90.0) {
                curTurnDurationSec = snap.turnDurationSec;
            }
            if (snap.playerRemainingSec > 0.0 && snap.playerRemainingSec <= 90.0) {
                curRemainingTurnSec = snap.playerRemainingSec;
            }

            // Determine active turn side & track exact turn-start clock + opponent shot cadence
            boolean oppTurnJustIncremented = (!snap.cueEnabled && snap.oppTurns > prevMaxOppTurns);
            boolean nowMyTurn = snap.cueEnabled
                    || (snap.lastPlayerSide == BREAK_OURS && snap.myTurns > 0 && !oppTurnJustIncremented);
            if (snap.lastPlayerSide == BREAK_OPPONENT && !snap.cueEnabled) {
                nowMyTurn = false;
            }

            boolean shotAdvanced = (lastSeenShotId >= 0 && snap.shotId > lastSeenShotId);
            if (nowMyTurn) {
                if (!curIsMyTurn || shotAdvanced) {
                    myTurnStartMs = nowMs;
                    if (snap.playerRemainingSec <= 0.0 || snap.playerRemainingSec > curTurnDurationSec) {
                        curRemainingTurnSec = curTurnDurationSec;
                    }
                }
                lastOppShotAtMs = 0L;
            } else {
                if (curIsMyTurn) {
                    lastOppShotAtMs = nowMs;
                } else if (shotAdvanced) {
                    if (lastOppShotAtMs > 0L) {
                        long dt = nowMs - lastOppShotAtMs;
                        if (dt >= 400L && dt <= 45000L) {
                            oppShotTotalMs += dt;
                            oppShotSamples++;
                        }
                    }
                    lastOppShotAtMs = nowMs;
                } else if (lastOppShotAtMs == 0L && snap.oppTurns > 0) {
                    lastOppShotAtMs = nowMs;
                }
            }
            curIsMyTurn = nowMyTurn;
            lastSeenShotId = snap.shotId;

            // Ground-truth break detection using verified GameManager turn counters (+0x740 / +0x744)
            if (latchedBreak == BREAK_UNKNOWN) {
                if (snap.myTurns > 0 && snap.oppTurns == 0) {
                    latchedBreak = BREAK_OURS;
                } else if (snap.oppTurns > 0 && snap.myTurns == 0) {
                    latchedBreak = BREAK_OPPONENT;
                } else if (snap.myTurns == 0 && snap.oppTurns == 0 && snap.shotId <= 1) {
                    if (snap.cueEnabled) {
                        latchedBreak = BREAK_OURS;
                    } else if (snap.lastPlayerSide == BREAK_OPPONENT) {
                        latchedBreak = BREAK_OPPONENT;
                    }
                }
            }
        } else if (sawActiveGameThisMatch) {
            if (gameVanishedAtMs == 0L) {
                gameVanishedAtMs = nowMs;
            }
        }
        return true;
    }

    private static MatchSnapshot sampleNativeMemory(long nowMs) {
        MatchSnapshot s = REUSABLE_SNAP;
        s.probeAvailable = false;
        s.inActiveGame = false;
        s.gameGen = 0;
        s.myTurns = 0;
        s.oppTurns = 0;
        s.shotId = 0;
        s.serverPot = 0;
        s.playerWins = 0;
        s.opponentWins = 0;
        s.cueEnabled = false;
        s.lastPlayerSide = BREAK_UNKNOWN;
        s.pottedBalls = 0;
        s.oppCueId = -1;
        s.oppCueLevel = -1;
        s.oppWinStreak = 0;
        s.turnDurationSec = 30.0;
        s.playerRemainingSec = -1.0;

        if (nonPluginProcess || !initUnsafe()) {
            return s;
        }
        if (cachedGameBase == 0L) {
            if (lastMapsRefreshMs == 0L || (nowMs - lastMapsRefreshMs) >= MAPS_REFRESH_MIN_MS) {
                refreshRanges(nowMs);
                cachedGameBase = findLibGameBase();
                if (cachedGameBase == 0L && !isPluginProcess()) {
                    // Launcher / :lbcore never loads libgame: stop scanning /proc/self/maps permanently
                    nonPluginProcess = true;
                    return s;
                }
            }
            if (cachedGameBase == 0L) {
                return s;
            }
        }

        s.probeAvailable = true;

        long gm = cachedGameManager;
        if (gm != 0L && (!isReadable(gm, 0x760) || !isGameManagerClass(gm))) {
            gm = 0L;
            cachedGameManager = 0L;
        }
        if (gm == 0L) {
            if (lastLocateAttemptMs > 0L && (nowMs - lastLocateAttemptMs) < 1500L) {
                return s;
            }
            lastLocateAttemptMs = nowMs;
            gm = locateGameManager(cachedGameBase, nowMs);
            cachedGameManager = gm;
        }
        if (gm == 0L || !isReadable(gm, 0x760)) {
            return s;
        }

        // Verify GameManager has an active Table pointer (+0x430)
        long tablePtr = readU64(gm + 0x430L);
        if (!isReadable(tablePtr, 0x4a0)) {
            return s;
        }

        int myTurns = readI32(gm + GM_MY_TURNS_OFF);
        int oppTurns = readI32(gm + GM_OPP_TURNS_OFF);
        int shotId = readI32(gm + GM_SHOT_ID_OFF);
        int serverPot = readI32(gm + GM_SERVER_POT_OFF);
        int gameGen = readI32(gm + GM_GAME_GEN_OFF);
        int pWins = readI32(gm + GM_PLAYER_WINS_OFF);
        int oWins = readI32(gm + GM_OPPONENT_WINS_OFF);

        // Sanity bounds against stale/uninitialized memory
        if (myTurns < 0 || myTurns > 200 || oppTurns < 0 || oppTurns > 200 || shotId < 0 || shotId > 300) {
            cachedGameManager = 0L;
            return s;
        }

        long mPlayer = untag(readU64(gm + GM_PLAYER_OFF));
        long mOpponent = untag(readU64(gm + GM_OPPONENT_OFF));
        long mLastPlayer = untag(readU64(gm + GM_LAST_PLAYER_OFF));
        int lastSide = BREAK_UNKNOWN;
        if (mLastPlayer != 0L) {
            if (mLastPlayer == mPlayer) lastSide = BREAK_OURS;
            else if (mLastPlayer == mOpponent) lastSide = BREAK_OPPONENT;
        }

        boolean cueOn = false;
        long vCue = readU64(gm + GM_VISUAL_CUE_OFF);
        if (isReadable(vCue, 0x408)) {
            cueOn = readU8(vCue + VISUAL_CUE_ENABLED_OFF) != 0;
        }

        s.inActiveGame = true;
        s.gameGen = gameGen;
        s.myTurns = myTurns;
        s.oppTurns = oppTurns;
        s.shotId = shotId;
        s.serverPot = serverPot;
        s.playerWins = pWins;
        s.opponentWins = oWins;
        s.cueEnabled = cueOn;
        s.lastPlayerSide = lastSide;
        s.pottedBalls = readI32(gm + GM_POTTED_BALLS_OFF);
        s.oppCueId = readI32(gm + GM_OPP_CUE_ID_OFF);
        s.oppCueLevel = readI32(gm + GM_OPP_CUE_LVL_OFF);
        s.oppWinStreak = readI32(gm + GM_OPP_WINSTREAK_OFF);
        s.turnDurationSec = Double.longBitsToDouble(readU64(gm + GM_TURN_DURATION_OFF));
        s.playerRemainingSec = Double.longBitsToDouble(readU64(gm + GM_PLAYER_REM_TIME_OFF));
        return s;
    }

    private static boolean initUnsafe() {
        if (unsafeObj != null) return true;
        if (unsafeAttempted) return false;
        unsafeAttempted = true;
        try {
            Class<?> c = Class.forName("sun.misc.Unsafe");
            Field f = c.getDeclaredField("theUnsafe");
            f.setAccessible(true);
            unsafeObj = f.get(null);
            mGetByte = c.getMethod("getByte", long.class);
            mGetInt = c.getMethod("getInt", long.class);
            mGetLong = c.getMethod("getLong", long.class);
            return true;
        } catch (Throwable t) {
            unsafeObj = null;
            StealthConfig.recordError("probe.unsafe", t);
            return false;
        }
    }

    private static void refreshRanges(long nowMs) {
        lastMapsRefreshMs = nowMs;
        BufferedReader br = null;
        try {
            br = new BufferedReader(new FileReader("/proc/self/maps"));
            List<Long> starts = new ArrayList<Long>(512);
            List<Long> ends = new ArrayList<Long>(512);
            String line;
            while ((line = br.readLine()) != null) {
                int sp = line.indexOf(' ');
                if (sp <= 0 || sp + 2 >= line.length()) continue;
                if (line.charAt(sp + 1) != 'r') continue;
                int dash = line.indexOf('-');
                if (dash <= 0 || dash >= sp) continue;
                long st = Long.parseLong(line.substring(0, dash), 16);
                long en = Long.parseLong(line.substring(dash + 1, sp), 16);
                starts.add(st);
                ends.add(en);
            }
            long[] sa = new long[starts.size()];
            long[] ea = new long[ends.size()];
            for (int i = 0; i < sa.length; i++) {
                sa[i] = starts.get(i);
                ea[i] = ends.get(i);
            }
            rStart = sa;
            rEnd = ea;
        } catch (Throwable ignored) {
        } finally {
            try { if (br != null) br.close(); } catch (Throwable ignored) {}
        }
    }

    private static long findLibGameBase() {
        BufferedReader br = null;
        try {
            br = new BufferedReader(new FileReader("/proc/self/maps"));
            long prevStart = 0L, prevEnd = 0L;
            String prevPerms = "";
            String line;
            while ((line = br.readLine()) != null) {
                int sp1 = line.indexOf(' ');
                if (sp1 <= 0 || sp1 + 5 >= line.length()) continue;
                int dash = line.indexOf('-');
                if (dash <= 0 || dash >= sp1) continue;
                long start = Long.parseLong(line.substring(0, dash), 16);
                long end = Long.parseLong(line.substring(dash + 1, sp1), 16);
                String perms = line.substring(sp1 + 1, sp1 + 5);
                long sz = end - start;
                if (perms.indexOf('r') >= 0 && perms.indexOf('x') >= 0 && sz >= 0x3000000L
                        && line.contains("eightballpool")) {
                    long cand = start;
                    if (prevEnd == start && prevPerms.startsWith("r-") && (start - prevStart) <= 0x1000000L) {
                        cand = prevStart;
                    }
                    if (readI32(cand) == 0x464c457f) return cand;
                    if (cand != start && readI32(start) == 0x464c457f) return start;
                }
                prevStart = start;
                prevEnd = end;
                prevPerms = perms;
            }
        } catch (Throwable ignored) {
        } finally {
            try { if (br != null) br.close(); } catch (Throwable ignored) {}
        }
        return 0L;
    }

    private static boolean isPluginProcess() {
        BufferedReader br = null;
        try {
            br = new BufferedReader(new FileReader("/proc/self/cmdline"));
            String line = br.readLine();
            return line != null && line.contains("gameplugin");
        } catch (Throwable ignored) {
            return false;
        } finally {
            try { if (br != null) br.close(); } catch (Throwable ignored) {}
        }
    }

    private static long locateGameManager(long gameBase, long nowMs) {
        long mainMgrAddr = gameBase + MAIN_MANAGER_RVA;
        if (!isReadable(mainMgrAddr, 8)) {
            if ((nowMs - lastMapsRefreshMs) >= MAPS_REFRESH_MIN_MS) {
                refreshRanges(nowMs);
            }
            if (!isReadable(mainMgrAddr, 8)) return 0L;
        }
        long mainMgr = readU64(mainMgrAddr);
        if (!isReadable(mainMgr, 0x468)) {
            if ((nowMs - lastMapsRefreshMs) >= MAPS_REFRESH_MIN_MS) {
                refreshRanges(nowMs);
            }
            if (!isReadable(mainMgr, 0x468)) return 0L;
        }
        long scene = readU64(mainMgr + MAIN_MGR_SCENE_OFF);
        long gm = searchCcNodeTree(scene);
        if (gm != 0L) return gm;
        return searchCcNodeTree(mainMgr);
    }

    private static long searchCcNodeTree(long rootNode) {
        if (!isReadable(rootNode, 0x2e0)) return 0L;
        int head = 0, tail = 0;
        BFS_QUEUE[tail++] = untag(rootNode);
        while (head < tail) {
            long node = BFS_QUEUE[head++];
            if (isGameManagerClass(node)) {
                return node;
            }
            long ccArr = readU64(node + CCNODE_CHILDREN_OFF);
            if (!isReadable(ccArr, 0x10)) continue;
            long dataPtr = readU64(ccArr + 0x08L);
            if (!isReadable(dataPtr, 0x18)) continue;
            long num = readU64(dataPtr);
            long arrPtr = readU64(dataPtr + 0x10L);
            if (num <= 0 || num > 128 || !isReadable(arrPtr, (int) (num * 8L))) continue;
            for (int i = 0; i < (int) num && tail < BFS_QUEUE.length; i++) {
                long ch = untag(readU64(arrPtr + (long) i * 8L));
                if (!isReadable(ch, 0x2e0)) continue;
                boolean seen = false;
                for (int k = 0; k < tail; k++) {
                    if (BFS_QUEUE[k] == ch) { seen = true; break; }
                }
                if (!seen) BFS_QUEUE[tail++] = ch;
            }
        }
        return 0L;
    }

    private static boolean isGameManagerClass(long objPtr) {
        if (!isReadable(objPtr, 8)) return false;
        long isa = readU64(objPtr);
        if (!isReadable(isa, 0x20)) return false;
        for (long off = 0x08L; off <= 0x18L; off += 0x08L) {
            long namePtr = readU64(isa + off);
            if (matchesGameManagerName(namePtr)) return true;
        }
        return false;
    }

    private static boolean matchesGameManagerName(long addr) {
        if (!isReadable(addr, 12)) return false;
        // Fast zero-allocation check for "GameManager\0" or "*GameManager\0"
        StringBuilder sb = new StringBuilder(32);
        for (int i = 0; i < 40; i++) {
            if (!isReadable(addr + i, 1)) return false;
            int c = readU8(addr + i) & 0xff;
            if (c == 0) break;
            if (c < 32 || c > 126) return false;
            sb.append((char) c);
        }
        int len = sb.length();
        return len >= 11 && sb.toString().endsWith("GameManager");
    }

    private static long untag(long addr) {
        return addr & 0x00ffffffffffffffL;
    }

    private static boolean isReadable(long addr, int len) {
        addr = untag(addr);
        if (addr < 0x10000000L || addr > 0x00007fffffffffffL) return false;
        long end = addr + len;
        long[] sa = rStart;
        long[] ea = rEnd;
        int lo = 0, hi = sa.length - 1;
        while (lo <= hi) {
            int mid = (lo + hi) >>> 1;
            if (addr < sa[mid]) hi = mid - 1;
            else if (addr >= ea[mid]) lo = mid + 1;
            else return end <= ea[mid];
        }
        return false;
    }

    private static byte readU8(long addr) {
        long u = untag(addr);
        if (!isReadable(u, 1)) return 0;
        try { return ((Byte) mGetByte.invoke(unsafeObj, u)).byteValue(); } catch (Throwable t) { return 0; }
    }

    private static int readI32(long addr) {
        long u = untag(addr);
        if (!isReadable(u, 4)) return 0;
        try { return ((Integer) mGetInt.invoke(unsafeObj, u)).intValue(); } catch (Throwable t) { return 0; }
    }

    private static long readU64(long addr) {
        long u = untag(addr);
        if (!isReadable(u, 8)) return 0L;
        try { return ((Long) mGetLong.invoke(unsafeObj, u)).longValue(); } catch (Throwable t) { return 0L; }
    }
}
