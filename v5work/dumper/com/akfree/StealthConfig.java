package com.akfree;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.util.Calendar;

/**
 * Cross-process persistent Stealth Pro (v19) configuration, bankroll baselines,
 * live match telemetry, and 24-hour cheater-hour counters.
 *
 * Shared across com.xxxx.seconding, :lbcore, and :platform.gameplugin.P00 via
 * /sdcard/Android/data/com.xxxx.seconding/files/stealth_cfg.properties with
 * atomic .tmp -> rename writes and mtime-based RAM caching.
 */
public final class StealthConfig {
    public static final String DEFAULT_DIR = "/sdcard/Android/data/com.xxxx.seconding/files";
    private static volatile String baseDir = DEFAULT_DIR;

    private static volatile long cachedMtime = -1L;
    private static volatile long lastStatMs = 0L;
    private static volatile int activeSlot = 1; // 1..3 isolated per Account Vault slot
    private static volatile long cachedVaultMtime = -1L;
    private static volatile long lastVaultStatMs = 0L;
    private static long cachedMinBucket = Long.MIN_VALUE;
    private static int cachedDayKeyVal = 0;
    private static int cachedHourVal = 0;
    private static Calendar reusableCal = null;

    // --- Core Session / Table / Identity settings (persistent) ---
    public static volatile boolean sessionLimitEnabled = true;
    public static volatile int sessionMaxMatches = 9;        // 0 = OFF; UI cycles 0, 6, 9, 12
    public static volatile int cooldownMinMinutes = 15;      // 0 = Break OFF; UI cycles 0, 10, 15, 20
    public static volatile int cooldownMaxMinutes = 30;      // 0 = Break OFF; UI cycles 0, 20, 30, 40
    public static volatile int dailyMatchCap = 30;           // 0 = OFF; UI cycles 0, 20, 30, 50
    public static volatile boolean forceSafeTables = false;  // optional hard cap to <=20K (bits 0..5)
    public static volatile boolean stableDeviceId = true;    // persistent vault vs per-launch

    // --- v20 Smart AutoQueue Brain & Break Trick settings (persistent) ---
    public static volatile boolean smartAutoQueueEnabled = true; // EV/UCB1 + Kelly 23-table engine
    public static volatile boolean smartBreakSteering = true;    // Strike on My-Break / Shield on Opp-Break
    public static volatile boolean smartBurnCheap = true;        // Shield uses 100..5K (else mask min)
    public static volatile int smartRiskPct = 12;                // Strike Kelly risk cap % (0=OFF, 6/12/20/35/50 dynamic, -50/-65/-75 flat anti-all-in)

    // --- v21 Ultimate Stealth Brain (UEBA Heat, WR Governor, Shadow-Pool Canary, Warmup) ---
    public static volatile boolean winRateGovernor = true;       // Keeps rolling 20G WR in human 56-66% zone
    public static volatile boolean shadowPoolGuard = true;       // Auto-pauses if Cheater/Shadow Pool detected
    public static volatile boolean sessionWarmupEnabled = true;  // Starts fresh session with 1 low-risk warmup match

    // --- v22/v23 Human & Apex Mastermind (Clock-Aware AP + Native Spin/Fast Autopilot) ---
    public static volatile boolean humanAutoPlayEnabled = true;  // Analytical pauses + hard anti-timeout clutch
    public static volatile boolean smartNativeAutoPlay = true;   // Dynamic Random Spin % autopilot (never auto-Fast)

    // --- v24 Fortress Anti-Ban Shield (Anybrain Mute + P00 Identity Spoof + Account Aging) ---
    public static volatile boolean anybrainShieldEnabled = true;   // Mutes Anybrain.shouldRegisterTouches in P00
    public static volatile boolean p00IdentitySpoofEnabled = true; // Spoofs Build.* & Settings.Secure android_id in P00
    public static volatile boolean accountAgingEnabled = true;     // Day 1 <=15, Day 2 <=24, WR Gov <=62%
    public static volatile int accountActiveDays = 1;              // Increments per calendar day on this slot

    // --- v19 Bankroll & Profit Guards (persistent) ---
    public static volatile long dailyProfitCapCoins = 0L;    // 0 = OFF; UI cycles 0, 50K, 200K, 500K, 1M, 5M
    public static volatile int stopLossPct = 0;              // 0 = OFF; UI cycles 0, 15, 25, 40

    // --- v19 Anti-Streak, Tilt & Cheater-Hour Shield (persistent) ---
    public static volatile int antiStreakMax = 4;            // 0 = OFF; UI cycles 0, 3, 4, 5, 6
    public static volatile boolean tiltWalkAwayEnabled = true; // 2+ losses -> 25-40m natural cooldown
    public static volatile boolean cheaterHourShield = true; // drops tiers & warns on hot cheater hours

    // --- Persistent Live Counters & Telemetry ---
    public static volatile int sessionMatches = 0;
    public static volatile int dailyMatches = 0;
    public static volatile int dayKey = 0;                   // YYYYMMDD
    public static volatile long cooldownUntilMs = 0L;
    public static volatile String pauseReason = "";          // BREAK / STREAK COOL / TILT BREAK / STOP-LOSS / DAILY CAP / PROFIT CAP

    public static volatile long dayStartCoins = 0L;
    public static volatile long sessionPeakCoins = 0L;
    public static volatile long lastCoins = 0L;

    public static volatile int totalWins = 0;
    public static volatile int totalLosses = 0;
    public static volatile int curWinStreak = 0;
    public static volatile int curLossStreak = 0;
    public static volatile int errorCount = 0;
    public static volatile String lastError = "";
    public static volatile String fortressAnybrainStatus = "";
    public static volatile String fortressIdentityStatus = "";
    public static volatile String fortressOverlayStatus = "";

    // 24 local-hour buckets (persisted as comma-separated ints)
    public static final int[] hourMatches = new int[24];
    public static final int[] hourCheats = new int[24];

    private StealthConfig() {}

    /** Allows unit tests to redirect storage to a temp directory. */
    public static synchronized void setBaseDirForTest(String dir) {
        baseDir = (dir != null && dir.length() > 0) ? dir : DEFAULT_DIR;
        activeSlot = 1;
        cachedMtime = -1L;
        lastStatMs = 0L;
        cachedVaultMtime = -1L;
        lastVaultStatMs = 0L;
        cachedMinBucket = Long.MIN_VALUE;
        resetDefaultsInMemory();
    }

    public static synchronized int getActiveSlot() {
        return activeSlot;
    }

    /** Switches active per-account slot (1..3) and immediately loads that slot's isolated config & counters. */
    public static synchronized void setActiveSlot(int slot) {
        if (slot < 1 || slot > 3) slot = 1;
        if (activeSlot != slot) {
            activeSlot = slot;
            cachedMtime = -1L;
            lastStatMs = 0L;
            resetDefaultsInMemory();
        }
        reload(true, System.currentTimeMillis());
    }

    public static String getBaseDir() {
        return baseDir;
    }

    private static void resetDefaultsInMemory() {
        sessionLimitEnabled = true;
        sessionMaxMatches = 9;
        cooldownMinMinutes = 15;
        cooldownMaxMinutes = 30;
        dailyMatchCap = 30;
        forceSafeTables = false;
        stableDeviceId = true;
        smartAutoQueueEnabled = true;
        smartBreakSteering = true;
        smartBurnCheap = true;
        smartRiskPct = 12;
        winRateGovernor = true;
        shadowPoolGuard = true;
        sessionWarmupEnabled = true;
        humanAutoPlayEnabled = true;
        smartNativeAutoPlay = true;
        anybrainShieldEnabled = true;
        p00IdentitySpoofEnabled = true;
        accountAgingEnabled = true;
        accountActiveDays = 1;

        dailyProfitCapCoins = 0L;
        stopLossPct = 0;
        antiStreakMax = 4;
        tiltWalkAwayEnabled = true;
        cheaterHourShield = true;

        sessionMatches = 0;
        dailyMatches = 0;
        dayKey = currentDayKey(System.currentTimeMillis());
        cooldownUntilMs = 0L;
        pauseReason = "";

        dayStartCoins = 0L;
        sessionPeakCoins = 0L;
        lastCoins = 0L;
        totalWins = 0;
        totalLosses = 0;
        curWinStreak = 0;
        curLossStreak = 0;
        errorCount = 0;
        lastError = "";
        fortressAnybrainStatus = "";
        fortressIdentityStatus = "";
        fortressOverlayStatus = "";
        for (int i = 0; i < 24; i++) {
            hourMatches[i] = 0;
            hourCheats[i] = 0;
        }
    }

    private static synchronized void ensureCalendarBucket(long nowMs) {
        long bucket = nowMs / 60000L;
        if (bucket == cachedMinBucket) return;
        if (reusableCal == null) {
            reusableCal = Calendar.getInstance();
        }
        reusableCal.setTimeInMillis(nowMs);
        cachedDayKeyVal = reusableCal.get(Calendar.YEAR) * 10000
                + (reusableCal.get(Calendar.MONTH) + 1) * 100
                + reusableCal.get(Calendar.DAY_OF_MONTH);
        int h = reusableCal.get(Calendar.HOUR_OF_DAY);
        cachedHourVal = (h >= 0 && h < 24) ? h : 0;
        cachedMinBucket = bucket;
    }

    public static synchronized int currentDayKey(long nowMs) {
        ensureCalendarBucket(nowMs);
        return cachedDayKeyVal;
    }

    public static synchronized int currentHour(long nowMs) {
        ensureCalendarBucket(nowMs);
        return cachedHourVal;
    }

    public static File configFile() {
        return new File(baseDir, "stealth_cfg_s" + activeSlot + ".properties");
    }

    private static File legacyConfigFile() {
        return new File(baseDir, "stealth_cfg.properties");
    }

    /** Syncs activeSlot (1..3) across processes by checking humanizer_vault.properties mtime. */
    private static void syncActiveSlotFromVault(boolean force, long now) {
        if (!force && (now - lastVaultStatMs) < 2500L && cachedVaultMtime != -1L) {
            return;
        }
        lastVaultStatMs = now;
        File vf = new File(baseDir, "humanizer_vault.properties");
        if (!vf.exists()) {
            cachedVaultMtime = 0L;
            return;
        }
        long mt = vf.lastModified();
        if (!force && mt == cachedVaultMtime) {
            return;
        }
        BufferedReader br = null;
        try {
            br = new BufferedReader(new FileReader(vf));
            String line;
            while ((line = br.readLine()) != null) {
                line = line.trim();
                if (line.startsWith("activeSlot=")) {
                    int s = parseIntSafe(line.substring(11).trim(), activeSlot);
                    if (s >= 1 && s <= 3 && s != activeSlot) {
                        activeSlot = s;
                        cachedMtime = -1L;
                        resetDefaultsInMemory();
                    }
                    break;
                }
            }
            cachedVaultMtime = mt;
        } catch (Throwable ignored) {
        } finally {
            try { if (br != null) br.close(); } catch (Throwable ignored) {}
        }
    }

    public static synchronized void reload(boolean force) {
        reload(force, System.currentTimeMillis());
    }

    /** Unthrottled single-stat mtime check: reloads immediately ONLY if another process (:lbcore) modified the file. */
    public static synchronized boolean reloadIfDiskChanged(long now) {
        syncActiveSlotFromVault(true, now);
        File f = configFile();
        if (!f.exists() && activeSlot == 1) {
            File legacy = legacyConfigFile();
            if (legacy.exists()) f = legacy;
        }
        if (!f.exists()) {
            rolloverDayIfNeeded(now);
            return false;
        }
        if (cachedMtime != -1L && f.lastModified() == cachedMtime) {
            rolloverDayIfNeeded(now);
            return false;
        }
        reload(true, now);
        return true;
    }

    /** Reloads from disk only if file mtime changed (stat throttled to once per 2.5s unless forced). */
    public static synchronized void reload(boolean force, long now) {
        syncActiveSlotFromVault(force, now);
        if (!force && (now - lastStatMs) < 2500L && cachedMtime != -1L) {
            rolloverDayIfNeeded(now);
            return;
        }
        lastStatMs = now;
        File f = configFile();
        if (!f.exists() && activeSlot == 1) {
            File legacy = legacyConfigFile();
            if (legacy.exists()) {
                f = legacy;
            }
        }
        if (!f.exists()) {
            cachedMtime = 0L;
            rolloverDayIfNeeded(now);
            return;
        }
        long mt = f.lastModified();
        if (!force && mt == cachedMtime) {
            rolloverDayIfNeeded(now);
            return;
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
                if ("sessionLimitEnabled".equals(k)) sessionLimitEnabled = parseBool(v);
                else if ("sessionMaxMatches".equals(k)) sessionMaxMatches = clampInt(parseIntSafe(v, 9), 0, 100);
                else if ("cooldownMinMinutes".equals(k)) cooldownMinMinutes = clampInt(parseIntSafe(v, 15), 0, 120);
                else if ("cooldownMaxMinutes".equals(k)) cooldownMaxMinutes = clampInt(parseIntSafe(v, 30), 0, 180);
                else if ("dailyMatchCap".equals(k)) dailyMatchCap = clampInt(parseIntSafe(v, 30), 0, 500);
                else if ("forceSafeTables".equals(k)) forceSafeTables = parseBool(v);
                else if ("stableDeviceId".equals(k)) stableDeviceId = parseBool(v);
                else if ("smartAutoQueueEnabled".equals(k)) smartAutoQueueEnabled = parseBool(v);
                else if ("smartBreakSteering".equals(k)) smartBreakSteering = parseBool(v);
                else if ("smartBurnCheap".equals(k)) smartBurnCheap = parseBool(v);
                else if ("smartRiskPct".equals(k)) {
                    int r = parseIntSafe(v, 12);
                    if (r == 0) smartRiskPct = 0;
                    else if (r < 0) smartRiskPct = -clampInt(-r, 10, 95);
                    else smartRiskPct = clampInt(r, 2, 50);
                }
                else if ("winRateGovernor".equals(k)) winRateGovernor = parseBool(v);
                else if ("shadowPoolGuard".equals(k)) shadowPoolGuard = parseBool(v);
                else if ("sessionWarmupEnabled".equals(k)) sessionWarmupEnabled = parseBool(v);
                else if ("humanAutoPlayEnabled".equals(k)) humanAutoPlayEnabled = parseBool(v);
                else if ("smartNativeAutoPlay".equals(k)) smartNativeAutoPlay = parseBool(v);
                else if ("anybrainShieldEnabled".equals(k)) anybrainShieldEnabled = parseBool(v);
                else if ("p00IdentitySpoofEnabled".equals(k)) p00IdentitySpoofEnabled = parseBool(v);
                else if ("accountAgingEnabled".equals(k)) accountAgingEnabled = parseBool(v);
                else if ("accountActiveDays".equals(k)) accountActiveDays = clampInt(parseIntSafe(v, 1), 1, 3650);
                else if ("dailyProfitCapCoins".equals(k)) dailyProfitCapCoins = Math.max(0L, parseLongSafe(v, 0L));
                else if ("stopLossPct".equals(k)) stopLossPct = clampInt(parseIntSafe(v, 0), 0, 90);
                else if ("antiStreakMax".equals(k)) antiStreakMax = clampInt(parseIntSafe(v, 4), 0, 20);
                else if ("tiltWalkAwayEnabled".equals(k)) tiltWalkAwayEnabled = parseBool(v);
                else if ("cheaterHourShield".equals(k)) cheaterHourShield = parseBool(v);
                else if ("sessionMatches".equals(k)) sessionMatches = clampInt(parseIntSafe(v, 0), 0, 10000);
                else if ("dailyMatches".equals(k)) dailyMatches = clampInt(parseIntSafe(v, 0), 0, 10000);
                else if ("dayKey".equals(k)) dayKey = parseIntSafe(v, currentDayKey(now));
                else if ("cooldownUntilMs".equals(k)) cooldownUntilMs = Math.max(0L, parseLongSafe(v, 0L));
                else if ("pauseReason".equals(k)) pauseReason = v;
                else if ("dayStartCoins".equals(k)) dayStartCoins = Math.max(0L, parseLongSafe(v, 0L));
                else if ("sessionPeakCoins".equals(k)) sessionPeakCoins = Math.max(0L, parseLongSafe(v, 0L));
                else if ("lastCoins".equals(k)) lastCoins = Math.max(0L, parseLongSafe(v, 0L));
                else if ("totalWins".equals(k)) totalWins = clampInt(parseIntSafe(v, 0), 0, 1000000);
                else if ("totalLosses".equals(k)) totalLosses = clampInt(parseIntSafe(v, 0), 0, 1000000);
                else if ("curWinStreak".equals(k)) curWinStreak = clampInt(parseIntSafe(v, 0), 0, 1000);
                else if ("curLossStreak".equals(k)) curLossStreak = clampInt(parseIntSafe(v, 0), 0, 1000);
                else if ("errCount".equals(k)) errorCount = clampInt(parseIntSafe(v, 0), 0, 1000000);
                else if ("lastErr".equals(k)) lastError = v;
                else if ("fortressAb".equals(k)) fortressAnybrainStatus = v;
                else if ("fortressId".equals(k)) fortressIdentityStatus = v;
                else if ("fortressOv".equals(k)) fortressOverlayStatus = v;
                else if ("hourMatches".equals(k)) parseCsv24(v, hourMatches);
                else if ("hourCheats".equals(k)) parseCsv24(v, hourCheats);
            }
            if (cooldownMaxMinutes < cooldownMinMinutes) {
                cooldownMaxMinutes = cooldownMinMinutes;
            }
            cachedMtime = mt;
        } catch (Throwable t) {
            recordError("cfg.reload", t);
        } finally {
            try { if (br != null) br.close(); } catch (Throwable ignored) {}
        }
        rolloverDayIfNeeded(now);
    }

    public static synchronized boolean rolloverDayIfNeeded(long nowMs) {
        int today = currentDayKey(nowMs);
        if (dayKey != today) {
            if (dayKey != 0 && dailyMatches > 0) {
                accountActiveDays = Math.min(3650, accountActiveDays + 1);
            }
            dayKey = today;
            dailyMatches = 0;
            dayStartCoins = lastCoins;
            if ("DAILY CAP".equals(pauseReason) || "PROFIT CAP".equals(pauseReason)
                    || (cooldownUntilMs > nowMs && sessionMatches == 0)) {
                cooldownUntilMs = 0L;
                pauseReason = "";
            }
            return true;
        }
        return false;
    }

    /** Atomically writes current config, telemetry & counters so sibling processes see updates immediately. */
    public static synchronized void save() {
        FileOutputStream o = null;
        try {
            File dir = new File(baseDir);
            if (!dir.exists()) dir.mkdirs();
            if (cooldownMaxMinutes < cooldownMinMinutes) {
                cooldownMaxMinutes = cooldownMinMinutes;
            }
            StringBuilder sb = new StringBuilder(768);
            sb.append("# AimKing v23 Apex Mastermind Persistent Config (Slot ").append(activeSlot).append(")\n");
            sb.append("sessionLimitEnabled=").append(sessionLimitEnabled).append('\n');
            sb.append("sessionMaxMatches=").append(sessionMaxMatches).append('\n');
            sb.append("cooldownMinMinutes=").append(cooldownMinMinutes).append('\n');
            sb.append("cooldownMaxMinutes=").append(cooldownMaxMinutes).append('\n');
            sb.append("dailyMatchCap=").append(dailyMatchCap).append('\n');
            sb.append("forceSafeTables=").append(forceSafeTables).append('\n');
            sb.append("stableDeviceId=").append(stableDeviceId).append('\n');
            sb.append("smartAutoQueueEnabled=").append(smartAutoQueueEnabled).append('\n');
            sb.append("smartBreakSteering=").append(smartBreakSteering).append('\n');
            sb.append("smartBurnCheap=").append(smartBurnCheap).append('\n');
            sb.append("smartRiskPct=").append(smartRiskPct).append('\n');
            sb.append("winRateGovernor=").append(winRateGovernor).append('\n');
            sb.append("shadowPoolGuard=").append(shadowPoolGuard).append('\n');
            sb.append("sessionWarmupEnabled=").append(sessionWarmupEnabled).append('\n');
            sb.append("humanAutoPlayEnabled=").append(humanAutoPlayEnabled).append('\n');
            sb.append("smartNativeAutoPlay=").append(smartNativeAutoPlay).append('\n');
            sb.append("anybrainShieldEnabled=").append(anybrainShieldEnabled).append('\n');
            sb.append("p00IdentitySpoofEnabled=").append(p00IdentitySpoofEnabled).append('\n');
            sb.append("accountAgingEnabled=").append(accountAgingEnabled).append('\n');
            sb.append("accountActiveDays=").append(accountActiveDays).append('\n');
            sb.append("dailyProfitCapCoins=").append(dailyProfitCapCoins).append('\n');
            sb.append("stopLossPct=").append(stopLossPct).append('\n');
            sb.append("antiStreakMax=").append(antiStreakMax).append('\n');
            sb.append("tiltWalkAwayEnabled=").append(tiltWalkAwayEnabled).append('\n');
            sb.append("cheaterHourShield=").append(cheaterHourShield).append('\n');
            sb.append("sessionMatches=").append(sessionMatches).append('\n');
            sb.append("dailyMatches=").append(dailyMatches).append('\n');
            sb.append("dayKey=").append(dayKey == 0 ? currentDayKey(System.currentTimeMillis()) : dayKey).append('\n');
            sb.append("cooldownUntilMs=").append(cooldownUntilMs).append('\n');
            sb.append("pauseReason=").append(pauseReason == null ? "" : pauseReason).append('\n');
            sb.append("dayStartCoins=").append(dayStartCoins).append('\n');
            sb.append("sessionPeakCoins=").append(sessionPeakCoins).append('\n');
            sb.append("lastCoins=").append(lastCoins).append('\n');
            sb.append("totalWins=").append(totalWins).append('\n');
            sb.append("totalLosses=").append(totalLosses).append('\n');
            sb.append("curWinStreak=").append(curWinStreak).append('\n');
            sb.append("curLossStreak=").append(curLossStreak).append('\n');
            sb.append("errCount=").append(errorCount).append('\n');
            if (lastError != null && lastError.length() > 0) {
                sb.append("lastErr=").append(lastError).append('\n');
            }
            if (fortressAnybrainStatus != null && fortressAnybrainStatus.length() > 0) {
                sb.append("fortressAb=").append(fortressAnybrainStatus).append('\n');
            }
            if (fortressIdentityStatus != null && fortressIdentityStatus.length() > 0) {
                sb.append("fortressId=").append(fortressIdentityStatus).append('\n');
            }
            if (fortressOverlayStatus != null && fortressOverlayStatus.length() > 0) {
                sb.append("fortressOv=").append(fortressOverlayStatus).append('\n');
            }
            sb.append("hourMatches=").append(formatCsv24(hourMatches)).append('\n');
            sb.append("hourCheats=").append(formatCsv24(hourCheats)).append('\n');

            File target = configFile();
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
            cachedMtime = target.lastModified();
            lastStatMs = System.currentTimeMillis();
        } catch (Throwable t) {
            recordError("cfg.save", t);
        } finally {
            try { if (o != null) o.close(); } catch (Throwable ignored) {}
        }
    }

    /** Persists live P00FortressShield telemetry only when status actually changes (zero steady-state I/O). */
    public static synchronized void recordFortressStatus(String abStatus, String idStatus) {
        recordFortressStatus(abStatus, idStatus, fortressOverlayStatus);
    }

    public static synchronized void recordFortressStatus(String abStatus, String idStatus, String ovStatus) {
        String ab = abStatus == null ? "" : abStatus.trim();
        String id = idStatus == null ? "" : idStatus.trim();
        String ov = ovStatus == null ? "" : ovStatus.trim();
        if (ab.equals(fortressAnybrainStatus)
                && id.equals(fortressIdentityStatus)
                && ov.equals(fortressOverlayStatus)) {
            return;
        }
        fortressAnybrainStatus = ab;
        fortressIdentityStatus = id;
        fortressOverlayStatus = ov;
        save();
    }

    public static synchronized long remainingCooldownSec(long nowMs) {
        if (cooldownUntilMs <= nowMs) return 0L;
        return (cooldownUntilMs - nowMs + 999L) / 1000L;
    }

    /**
     * Effective daily match cap honoring Account Aging (Day 1 <= 15, Day 2 <= 24, Day 3+ = dailyMatchCap).
     * Returns 0 if user explicitly turned dailyMatchCap OFF (0).
     */
    public static synchronized int effectiveDailyCap() {
        if (dailyMatchCap <= 0) return 0;
        if (!accountAgingEnabled) return dailyMatchCap;
        if (accountActiveDays <= 1) return Math.min(dailyMatchCap, 15);
        if (accountActiveDays == 2) return Math.min(dailyMatchCap, 24);
        return dailyMatchCap;
    }

    public static synchronized boolean isDailyCapReached(long nowMs) {
        rolloverDayIfNeeded(nowMs);
        int cap = effectiveDailyCap();
        return cap > 0 && dailyMatches >= cap;
    }

    public static synchronized boolean isDailyProfitCapReached(long nowMs) {
        rolloverDayIfNeeded(nowMs);
        if (dailyProfitCapCoins <= 0L || dayStartCoins <= 0L || lastCoins <= 0L) return false;
        return (lastCoins - dayStartCoins) >= dailyProfitCapCoins;
    }

    public static synchronized boolean isHourHot(int hour) {
        if (hour < 0 || hour >= 24) return false;
        int m = hourMatches[hour];
        int c = hourCheats[hour];
        return c >= 2 && m >= 3 && (c * 100 >= m * 30);
    }

    /**
     * Clears only a session-cap break cooldown; STOP-LOSS/TILT BREAK/STREAK COOL/
     * SHADOW POOL/TABLE VETO/DAILY CAP/PROFIT CAP cooldowns stay intact.
     */
    public static synchronized void clearSessionOnlyCooldown() {
        long now = System.currentTimeMillis();
        boolean sessionReason = pauseReason == null || pauseReason.length() == 0
                || "BREAK".equals(pauseReason);
        if (sessionReason && !isDailyCapReached(now) && !isDailyProfitCapReached(now)) {
            cooldownUntilMs = 0L;
            pauseReason = "";
        }
    }

    public static synchronized void resetSessionAndCooldown() {
        reload(true);
        sessionMatches = 0;
        cooldownUntilMs = 0L;
        pauseReason = "";
        curWinStreak = 0;
        curLossStreak = 0;
        errorCount = 0;
        lastError = "";
        fortressAnybrainStatus = "";
        fortressIdentityStatus = "";
        fortressOverlayStatus = "";
        if (lastCoins > 0L) {
            sessionPeakCoins = lastCoins;
        }
        if (dailyMatchCap > 0 && dailyMatches >= Math.max(1, dailyMatchCap - 2)) {
            dailyMatches = 0;
        }
        if (dailyProfitCapCoins > 0L && dayStartCoins > 0L && lastCoins > 0L
                && (lastCoins - dayStartCoins) * 5L >= dailyProfitCapCoins * 4L) {
            dayStartCoins = lastCoins;
        }
        save();
    }

    /**
     * Lightweight, crash-proof error recorder for caught Throwables on critical I/O, reflection,
     * and memory-probe paths so silent failures are observable via live_monitor.py without ever
     * crashing 8 Ball Pool.
     */
    public static synchronized void recordError(String tag, Throwable t) {
        try {
            errorCount++;
            String cls = (t != null) ? t.getClass().getSimpleName() : "Err";
            String msg = (t != null && t.getMessage() != null) ? t.getMessage() : "";
            String combined = ((tag != null && tag.length() > 0) ? (tag + ": ") : "") + cls
                    + (msg.length() > 0 ? (": " + msg) : "");
            combined = combined.replace('\r', ' ').replace('\n', ' ').trim();
            if (combined.length() > 80) {
                combined = combined.substring(0, 80);
            }
            lastError = combined;
        } catch (Throwable ignored) {}
    }

    private static boolean parseBool(String v) {
        return "true".equalsIgnoreCase(v) || "1".equals(v);
    }

    private static void parseCsv24(String csv, int[] dst) {
        String[] parts = csv.split(",");
        int n = Math.min(24, parts.length);
        for (int i = 0; i < n; i++) {
            dst[i] = clampInt(parseIntSafe(parts[i].trim(), 0), 0, 100000);
        }
    }

    private static String formatCsv24(int[] arr) {
        StringBuilder sb = new StringBuilder(72);
        for (int i = 0; i < 24; i++) {
            if (i > 0) sb.append(',');
            sb.append(arr[i]);
        }
        return sb.toString();
    }

    private static int parseIntSafe(String s, int def) {
        try { return Integer.parseInt(s); } catch (Throwable t) { return def; }
    }

    private static long parseLongSafe(String s, long def) {
        try { return Long.parseLong(s); } catch (Throwable t) { return def; }
    }

    private static int clampInt(int v, int lo, int hi) {
        return v < lo ? lo : (v > hi ? hi : v);
    }
}
