package com.akclone.app;

import android.app.Service;
import android.content.Intent;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.os.IBinder;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;

public class OverlayService extends Service {
    private WindowManager wm;
    private View overlayView;
    private static volatile OverlayService instance;
    private volatile float[] line;
    private volatile boolean enabled = true;

    @Override
    public void onCreate() {
        super.onCreate();
        instance = this;
        wm = (WindowManager) getSystemService(WINDOW_SERVICE);

        overlayView = new View(this) {
            @Override
            protected void onDraw(Canvas canvas) {
                float[] l = line;
                if (l != null && enabled) {
                    Paint p = new Paint();
                    p.setColor(Color.CYAN);
                    p.setStrokeWidth(6);
                    p.setAntiAlias(true);
                    canvas.drawLine(l[0], l[1], l[2], l[3], p);
                }
            }
        };
        overlayView.setWillNotDraw(false);
        WindowManager.LayoutParams lp = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                        | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                PixelFormat.TRANSLUCENT);
        wm.addView(overlayView, lp);

        LinearLayout menu = new LinearLayout(this);
        menu.setOrientation(LinearLayout.HORIZONTAL);
        Button btn = new Button(this);
        btn.setText("Aim ON");
        btn.setOnClickListener(v -> {
            enabled = !enabled;
            btn.setText(enabled ? "Aim ON" : "Aim OFF");
            overlayView.invalidate();
        });
        menu.addView(btn);
        WindowManager.LayoutParams mlp = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
                PixelFormat.TRANSLUCENT);
        mlp.gravity = Gravity.TOP | Gravity.START;
        mlp.x = 20;
        mlp.y = 200;
        wm.addView(menu, mlp);
    }

    public static void setLine(float[] l) {
        OverlayService s = instance;
        if (s != null) {
            s.line = l;
            s.overlayView.postInvalidate();
        }
    }

    @Override
    public void onDestroy() {
        super.onDestroy();
        instance = null;
        if (overlayView != null) wm.removeView(overlayView);
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
