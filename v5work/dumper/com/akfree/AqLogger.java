package com.akfree;

import java.io.File;
import java.io.FileOutputStream;

/**
 * Lightweight AutoQueue logger: zero-overhead no-op unless opt-in file enable_aqlog.txt exists.
 * Eliminates 25+ MB of synchronous flash I/O during gameplay.
 */
public final class AqLogger {
    private static final String DIR = "/sdcard/Android/data/com.xxxx.seconding/files";
    private static final boolean ENABLED = new File(DIR, "enable_aqlog.txt").exists();

    private AqLogger() {}

    public static void log(String cfg, String ballData, int extra, double[] result) {
        if (!ENABLED) return;
        try {
            StringBuilder sb = new StringBuilder(256);
            sb.append("CFG ").append(cfg == null ? "null" : cfg).append('\n');
            sb.append("BALL ").append(ballData == null ? "null" : ballData).append(" X=").append(extra).append('\n');
            sb.append("OUT ");
            if (result == null) {
                sb.append("null");
            } else {
                for (int i = 0; i < result.length; i++) {
                    if (i > 0) sb.append(',');
                    sb.append(result[i]);
                }
            }
            sb.append('\n');
            FileOutputStream o = new FileOutputStream(new File(DIR, "aq.log"), true);
            o.write(sb.toString().getBytes("UTF-8"));
            o.close();
        } catch (Throwable ignored) {}
    }

    public static void logShot(int a, int b, double[] shot) {
        if (!ENABLED) return;
        try {
            StringBuilder sb = new StringBuilder(128);
            sb.append("SHOT a=").append(a).append(" b=").append(b).append(" v=");
            if (shot == null) {
                sb.append("null");
            } else {
                for (int i = 0; i < shot.length; i++) {
                    if (i > 0) sb.append(',');
                    sb.append(shot[i]);
                }
            }
            sb.append('\n');
            FileOutputStream o = new FileOutputStream(new File(DIR, "aq.log"), true);
            o.write(sb.toString().getBytes("UTF-8"));
            o.close();
        } catch (Throwable ignored) {}
    }

    public static void logTick(String cfg, float f1, float f2, int i1, int i2) {
        if (!ENABLED) return;
        try {
            String s = "TICK f1=" + f1 + " f2=" + f2 + " i1=" + i1 + " i2=" + i2 +
                    " cfg=" + (cfg == null ? "null" : cfg) + "\n";
            FileOutputStream o = new FileOutputStream(new File(DIR, "aq.log"), true);
            o.write(s.getBytes("UTF-8"));
            o.close();
        } catch (Throwable ignored) {}
    }
}
