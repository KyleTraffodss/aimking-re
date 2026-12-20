package com.akfree;

import android.app.Activity;
import android.content.Context;
import android.graphics.PixelFormat;
import android.opengl.GLSurfaceView;
import android.view.ViewGroup;
import android.view.WindowManager;
import java.io.File;

/**
 * Click-through GLES 3.00 overlay controller hosting ShotOverlayRenderer + SmarterAimEngine.
 * Opt-in via /sdcard/Android/data/com.xxxx.seconding/files/enable_custom_overlay.txt so it
 * adds zero overhead when using AimKing's native overlay.
 */
public final class ShotOverlayController {
    private static final String FLAG_FILE =
            "/sdcard/Android/data/com.xxxx.seconding/files/enable_custom_overlay.txt";

    private final Activity activity;
    private GLSurfaceView glView;
    private ShotOverlayRenderer renderer;
    private boolean attached = false;

    public ShotOverlayController(Activity activity) {
        this.activity = activity;
    }

    public static boolean isEnabled() {
        try {
            return new File(StealthConfig.getBaseDir(), "enable_custom_overlay.txt").exists()
                    || new File(FLAG_FILE).exists();
        } catch (Throwable t) {
            return false;
        }
    }

    /** Toggles opt-in GLES 3.00 3D-spin overlay directly from the in-game Stealth tab. */
    public static boolean setEnabled(boolean enable) {
        try {
            File f = new File(StealthConfig.getBaseDir(), "enable_custom_overlay.txt");
            if (enable) {
                File p = f.getParentFile();
                if (p != null && !p.exists()) p.mkdirs();
                java.io.FileOutputStream o = new java.io.FileOutputStream(f, false);
                o.write("1\n".getBytes("UTF-8"));
                o.close();
                return true;
            } else {
                if (f.exists()) f.delete();
                File defF = new File(FLAG_FILE);
                if (defF.exists()) defF.delete();
                return false;
            }
        } catch (Throwable ignored) {
            return isEnabled();
        }
    }

    public void attachIfEnabled() {
        if (attached || activity == null || !isEnabled()) return;
        try {
            Context ctx = activity.getApplicationContext();
            renderer = new ShotOverlayRenderer(ctx);
            glView = new GLSurfaceView(activity);
            glView.setEGLContextClientVersion(3);
            glView.setEGLConfigChooser(8, 8, 8, 8, 16, 0);
            glView.getHolder().setFormat(PixelFormat.TRANSLUCENT);
            glView.setZOrderOnTop(true);
            glView.setRenderer(renderer);
            glView.setRenderMode(GLSurfaceView.RENDERMODE_WHEN_DIRTY);

            WindowManager.LayoutParams lp = new WindowManager.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    WindowManager.LayoutParams.TYPE_APPLICATION_PANEL,
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                            | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                            | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                    PixelFormat.TRANSLUCENT
            );
            activity.getWindowManager().addView(glView, lp);
            attached = true;
        } catch (Throwable ignored) {
            detach();
        }
    }

    public void updateFromTable(SmarterAimEngine.BallState[] balls, int[] legalTargets,
                                SmarterAimEngine.TableSpec table,
                                float originX, float originY, float pxPerCm) {
        if (!attached || renderer == null || glView == null) return;
        // Human-first shot planning: prefer natural 0-cushion shots first to minimize opponent reports,
        // falling back to 1-cushion banks only when no direct pot is available.
        java.util.List<SmarterAimEngine.ShotCandidate> shots =
                SmarterAimEngine.planBestShots(balls, legalTargets, table, 1, false);
        if (shots.isEmpty()) {
            shots = SmarterAimEngine.planBestShots(balls, legalTargets, table, 1, true);
        }
        if (shots.isEmpty()) {
            renderer.setFrame(new ShotOverlayRenderer.Polyline[0], new ShotOverlayRenderer.BallMarker[0]);
            glView.requestRender();
            return;
        }
        SmarterAimEngine.ShotCandidate best = shots.get(0);
        ShotOverlayRenderer.Polyline cueLine = toScreenPolyline(
                best.cuePathXY, originX, originY, pxPerCm, 2.5f, 0.2f, 0.95f, 1.0f, 0.85f, false);
        ShotOverlayRenderer.Polyline tgtLine = toScreenPolyline(
                best.targetPathXY, originX, originY, pxPerCm, 2.5f, 0.25f, 1.0f, 0.35f, 0.90f, true);
        renderer.setFrame(
                new ShotOverlayRenderer.Polyline[] { cueLine, tgtLine },
                new ShotOverlayRenderer.BallMarker[0]
        );
        glView.requestRender();
    }

    private static ShotOverlayRenderer.Polyline toScreenPolyline(
            float[] worldXY, float ox, float oy, float scale,
            float halfW, float r, float g, float b, float a, boolean dashed) {
        if (worldXY == null || worldXY.length < 4) {
            return new ShotOverlayRenderer.Polyline(new float[0], halfW, r, g, b, a, dashed);
        }
        float[] px = new float[worldXY.length];
        for (int i = 0; i < worldXY.length; i += 2) {
            px[i] = ox + worldXY[i] * scale;
            px[i + 1] = oy - worldXY[i + 1] * scale;
        }
        return new ShotOverlayRenderer.Polyline(px, halfW, r, g, b, a, dashed);
    }

    public void detach() {
        if (renderer != null) {
            try { renderer.release(); } catch (Throwable ignored) {}
            renderer = null;
        }
        if (glView != null && attached) {
            try { activity.getWindowManager().removeViewImmediate(glView); } catch (Throwable ignored) {}
        }
        glView = null;
        attached = false;
    }
}
