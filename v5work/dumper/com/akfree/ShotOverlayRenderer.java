package com.akfree;

import android.content.Context;
import android.content.res.AssetManager;
import android.opengl.GLES30;
import android.opengl.GLSurfaceView;
import android.os.SystemClock;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import javax.microedition.khronos.egl.EGLConfig;
import javax.microedition.khronos.opengles.GL10;

/**
 * GLES 3.00 trajectory & ghost-ball overlay renderer reusing AimKing's native shaders:
 *   assets/line/shot_tracker_line.{vert,frag}
 *   assets/line/shot_tracker_ball.{vert,frag}
 *
 * Uses premultiplied alpha blending (ONE, ONE_MINUS_SRC_ALPHA) to match Premultiply() in both shaders.
 * Owns and cleanly releases all GL program/buffer resources on surface recreate or release().
 */
public final class ShotOverlayRenderer implements GLSurfaceView.Renderer {
    public static final class BallMarker {
        public final float x, y, radius;
        public final int number;
        public final boolean potted;
        public final boolean arrowUp;
        public final float r, g, b, a;

        public BallMarker(float x, float y, float radius, int number, boolean potted, boolean arrowUp,
                          float r, float g, float b, float a) {
            this.x = x; this.y = y; this.radius = radius;
            this.number = number; this.potted = potted; this.arrowUp = arrowUp;
            this.r = r; this.g = g; this.b = b; this.a = a;
        }
    }

    public static final class Polyline {
        public final float[] xy; // interleaved [x0, y0, x1, y1, ...] in viewport pixels
        public final float halfWidth;
        public final float r, g, b, a;
        public final boolean dashed;

        public Polyline(float[] xy, float halfWidth, float r, float g, float b, float a, boolean dashed) {
            this.xy = xy; this.halfWidth = halfWidth;
            this.r = r; this.g = g; this.b = b; this.a = a;
            this.dashed = dashed;
        }
    }

    private final Context appCtx;
    private final float displayScale;
    private int viewportW = 1;
    private int viewportH = 1;

    private int lineProg = 0;
    private int ballProg = 0;
    private int uLineViewport, uLineHalfWidth, uLineCoreColor, uLineData, uLineEffectData, uLineDisplayScale;
    private int uBallViewport, uBallCenter, uBallRadius, uBallEncodedNum, uBallColor, uBallAnimTime, uBallGlow;

    private FloatBuffer quadBuf;
    private FloatBuffer lineBuf;
    private int lineBufCapFloats = 0;
    private volatile Polyline[] polylines = new Polyline[0];
    private volatile BallMarker[] markers = new BallMarker[0];
    private long startMs = SystemClock.uptimeMillis();

    public ShotOverlayRenderer(Context ctx) {
        this.appCtx = ctx.getApplicationContext();
        this.displayScale = ctx.getResources().getDisplayMetrics().density;
        float[] quad = new float[] { -1f, -1f, 1f, -1f, -1f, 1f, 1f, 1f };
        quadBuf = ByteBuffer.allocateDirect(quad.length * 4).order(ByteOrder.nativeOrder()).asFloatBuffer();
        quadBuf.put(quad).position(0);
    }

    public void setFrame(Polyline[] lines, BallMarker[] balls) {
        this.polylines = lines != null ? lines : new Polyline[0];
        this.markers = balls != null ? balls : new BallMarker[0];
    }

    @Override
    public void onSurfaceCreated(GL10 unused, EGLConfig config) {
        release();
        GLES30.glClearColor(0f, 0f, 0f, 0f);
        GLES30.glEnable(GLES30.GL_BLEND);
        GLES30.glBlendFunc(GLES30.GL_ONE, GLES30.GL_ONE_MINUS_SRC_ALPHA);

        lineProg = linkProgram(readAsset("line/shot_tracker_line.vert"), readAsset("line/shot_tracker_line.frag"));
        ballProg = linkProgram(readAsset("line/shot_tracker_ball.vert"), readAsset("line/shot_tracker_ball.frag"));

        if (lineProg != 0) {
            uLineViewport = GLES30.glGetUniformLocation(lineProg, "viewport");
            uLineHalfWidth = GLES30.glGetUniformLocation(lineProg, "halfWidth");
            uLineCoreColor = GLES30.glGetUniformLocation(lineProg, "coreColor");
            uLineData = GLES30.glGetUniformLocation(lineProg, "lineData");
            uLineEffectData = GLES30.glGetUniformLocation(lineProg, "effectData");
            uLineDisplayScale = GLES30.glGetUniformLocation(lineProg, "displayScale");
        }
        if (ballProg != 0) {
            uBallViewport = GLES30.glGetUniformLocation(ballProg, "viewport");
            uBallCenter = GLES30.glGetUniformLocation(ballProg, "center");
            uBallRadius = GLES30.glGetUniformLocation(ballProg, "radius");
            uBallEncodedNum = GLES30.glGetUniformLocation(ballProg, "encodedNumber");
            uBallColor = GLES30.glGetUniformLocation(ballProg, "color");
            uBallAnimTime = GLES30.glGetUniformLocation(ballProg, "animationTime");
            uBallGlow = GLES30.glGetUniformLocation(ballProg, "settledGlow");
        }
        startMs = SystemClock.uptimeMillis();
    }

    @Override
    public void onSurfaceChanged(GL10 unused, int width, int height) {
        viewportW = Math.max(1, width);
        viewportH = Math.max(1, height);
        GLES30.glViewport(0, 0, viewportW, viewportH);
    }

    @Override
    public void onDrawFrame(GL10 unused) {
        GLES30.glClear(GLES30.GL_COLOR_BUFFER_BIT);
        float animTime = (SystemClock.uptimeMillis() - startMs) * 0.001f;

        Polyline[] lines = this.polylines;
        if (lineProg != 0 && lines.length > 0) {
            GLES30.glUseProgram(lineProg);
            GLES30.glUniform2f(uLineViewport, (float) viewportW, (float) viewportH);
            GLES30.glUniform1f(uLineDisplayScale, displayScale);
            for (int i = 0; i < lines.length; i++) {
                drawPolyline(lines[i], animTime, i);
            }
        }

        BallMarker[] balls = this.markers;
        if (ballProg != 0 && balls.length > 0) {
            GLES30.glUseProgram(ballProg);
            GLES30.glUniform2f(uBallViewport, (float) viewportW, (float) viewportH);
            GLES30.glUniform1f(uBallAnimTime, animTime);
            GLES30.glUniform1f(uBallGlow, 0.85f);
            GLES30.glEnableVertexAttribArray(0);
            GLES30.glVertexAttribPointer(0, 2, GLES30.GL_FLOAT, false, 0, quadBuf);
            for (int i = 0; i < balls.length; i++) {
                BallMarker m = balls[i];
                float encoded = m.number < 0 ? -1.0f : (float) (m.number + (m.potted ? (m.arrowUp ? 32 : 16) : 0));
                GLES30.glUniform2f(uBallCenter, m.x, m.y);
                GLES30.glUniform1f(uBallRadius, m.radius);
                GLES30.glUniform1f(uBallEncodedNum, encoded);
                GLES30.glUniform4f(uBallColor, m.r, m.g, m.b, m.a);
                GLES30.glDrawArrays(GLES30.GL_TRIANGLE_STRIP, 0, 4);
            }
            GLES30.glDisableVertexAttribArray(0);
        }
    }

    private void drawPolyline(Polyline pl, float animTime, int idx) {
        if (pl == null || pl.xy == null || pl.xy.length < 4) return;
        int pts = pl.xy.length / 2;
        int segs = pts - 1;
        // 4 vertices per segment, 5 floats per vertex (cx, cy, ex, ey, distAlong); reuse direct buffer on GL thread
        int needFloats = segs * 4 * 5;
        if (lineBuf == null || lineBufCapFloats < needFloats) {
            lineBufCapFloats = Math.max(needFloats, 256);
            lineBuf = ByteBuffer.allocateDirect(lineBufCapFloats * 4).order(ByteOrder.nativeOrder()).asFloatBuffer();
        }
        FloatBuffer vb = lineBuf;
        vb.clear();
        float totalLen = 0f;
        for (int s = 0; s < segs; s++) {
            float x0 = pl.xy[s * 2], y0 = pl.xy[s * 2 + 1];
            float x1 = pl.xy[s * 2 + 2], y1 = pl.xy[s * 2 + 3];
            float dx = x1 - x0, dy = y1 - y0;
            float len = (float) Math.hypot(dx, dy);
            if (len < 1e-4f) continue;
            float nx = -dy / len, ny = dx / len;
            float d0 = totalLen, d1 = totalLen + len;
            totalLen = d1;
            vb.put(x0).put(y0).put(nx).put(ny).put(d0);
            vb.put(x0).put(y0).put(-nx).put(-ny).put(d0);
            vb.put(x1).put(y1).put(nx).put(ny).put(d1);
            vb.put(x1).put(y1).put(-nx).put(-ny).put(d1);
        }
        int vertCount = vb.position() / 5;
        if (vertCount < 4) return;

        GLES30.glUniform1f(uLineHalfWidth, pl.halfWidth);
        GLES30.glUniform4f(uLineCoreColor, pl.r, pl.g, pl.b, pl.a);
        GLES30.glUniform4f(uLineData, Math.max(totalLen, 1f), animTime, idx * 37.0f, pl.dashed ? 1f : 0f);
        GLES30.glUniform4f(uLineEffectData, 1.0f, 14.0f, 24.0f, 0.0f);

        int stride = 5 * 4;
        GLES30.glEnableVertexAttribArray(0);
        GLES30.glEnableVertexAttribArray(1);
        GLES30.glEnableVertexAttribArray(2);
        vb.position(0);
        GLES30.glVertexAttribPointer(0, 2, GLES30.GL_FLOAT, false, stride, vb);
        vb.position(2);
        GLES30.glVertexAttribPointer(1, 2, GLES30.GL_FLOAT, false, stride, vb);
        vb.position(4);
        GLES30.glVertexAttribPointer(2, 1, GLES30.GL_FLOAT, false, stride, vb);
        for (int v = 0; v + 4 <= vertCount; v += 4) {
            GLES30.glDrawArrays(GLES30.GL_TRIANGLE_STRIP, v, 4);
        }
        GLES30.glDisableVertexAttribArray(0);
        GLES30.glDisableVertexAttribArray(1);
        GLES30.glDisableVertexAttribArray(2);
    }

    public void release() {
        if (lineProg != 0) { GLES30.glDeleteProgram(lineProg); lineProg = 0; }
        if (ballProg != 0) { GLES30.glDeleteProgram(ballProg); ballProg = 0; }
    }

    private String readAsset(String path) {
        InputStream in = null;
        try {
            AssetManager am = appCtx.getAssets();
            in = am.open(path);
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[2048];
            int n;
            while ((n = in.read(buf)) > 0) bos.write(buf, 0, n);
            return new String(bos.toByteArray(), "UTF-8");
        } catch (Throwable t) {
            return null;
        } finally {
            try { if (in != null) in.close(); } catch (Throwable ignored) {}
        }
    }

    private static int compileShader(int type, String src) {
        if (src == null) return 0;
        int sh = GLES30.glCreateShader(type);
        GLES30.glShaderSource(sh, src);
        GLES30.glCompileShader(sh);
        int[] ok = new int[1];
        GLES30.glGetShaderiv(sh, GLES30.GL_COMPILE_STATUS, ok, 0);
        if (ok[0] == 0) {
            GLES30.glDeleteShader(sh);
            return 0;
        }
        return sh;
    }

    private static int linkProgram(String vSrc, String fSrc) {
        int vs = compileShader(GLES30.GL_VERTEX_SHADER, vSrc);
        int fs = compileShader(GLES30.GL_FRAGMENT_SHADER, fSrc);
        if (vs == 0 || fs == 0) {
            if (vs != 0) GLES30.glDeleteShader(vs);
            if (fs != 0) GLES30.glDeleteShader(fs);
            return 0;
        }
        int prog = GLES30.glCreateProgram();
        GLES30.glAttachShader(prog, vs);
        GLES30.glAttachShader(prog, fs);
        GLES30.glLinkProgram(prog);
        GLES30.glDeleteShader(vs);
        GLES30.glDeleteShader(fs);
        int[] ok = new int[1];
        GLES30.glGetProgramiv(prog, GLES30.GL_LINK_STATUS, ok, 0);
        if (ok[0] == 0) {
            GLES30.glDeleteProgram(prog);
            return 0;
        }
        return prog;
    }
}
