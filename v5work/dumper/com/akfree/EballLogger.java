package com.akfree;

import java.io.File;
import java.io.FileOutputStream;

/** Lightweight eball logger: zero-overhead no-op unless opt-in file enable_eballlog.txt exists. */
public final class EballLogger {
    private static final String DIR = "/sdcard/Android/data/com.xxxx.seconding/files";
    private static final boolean ENABLED = new File(DIR, "enable_eballlog.txt").exists();

    private EballLogger() {}

    public static void log(String key, String val) {
        if (!ENABLED) return;
        try {
            String line = "KEY " + key + "\nVAL " + (val == null ? "null" : val) + "\n";
            FileOutputStream o = new FileOutputStream(new File(DIR, "eball.log"), true);
            o.write(line.getBytes("UTF-8"));
            o.close();
        } catch (Throwable ignored) {}
    }
}
