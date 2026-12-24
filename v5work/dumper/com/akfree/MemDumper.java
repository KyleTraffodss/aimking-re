package com.akfree;

import java.io.File;

/**
 * Lightweight no-op by default (zero background threads, zero /proc/self/maps polling, zero disk I/O).
 * LiveStateInspector only starts if /sdcard/Android/data/com.xxxx.seconding/files/enable_inspector.txt exists.
 */
public final class MemDumper {
    private static final String OUT_DIR = "/sdcard/Android/data/com.xxxx.seconding/files";
    private static volatile boolean started = false;

    private MemDumper() {}

    public static void start() {
        if (started) return;
        started = true;
        try {
            P00FortressShield.onProcessInit();
        } catch (Throwable ignored) {}
        try {
            if (new File(OUT_DIR, "enable_inspector.txt").exists()) {
                LiveStateInspector.start();
            }
        } catch (Throwable ignored) {}
    }
}
