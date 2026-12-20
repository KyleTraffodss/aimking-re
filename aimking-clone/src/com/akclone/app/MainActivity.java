package com.akclone.app;

import android.app.Activity;
import android.content.Intent;
import android.media.projection.MediaProjectionManager;
import android.net.Uri;
import android.os.Bundle;
import android.provider.Settings;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

public class MainActivity extends Activity {
    private static final int REQ_OVERLAY = 1;
    private static final int REQ_CAPTURE = 2;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        LinearLayout ll = new LinearLayout(this);
        ll.setOrientation(LinearLayout.VERTICAL);
        ll.setPadding(48, 96, 48, 48);

        TextView tv = new TextView(this);
        tv.setText("AK Clone - no-root aim assist\n\n1. Grant overlay permission\n2. Start screen capture\n3. Open 8 Ball Pool");
        ll.addView(tv);

        Button b1 = new Button(this);
        b1.setText("Grant overlay permission");
        b1.setOnClickListener(v -> startActivityForResult(
                new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:" + getPackageName())),
                REQ_OVERLAY));
        ll.addView(b1);

        Button b2 = new Button(this);
        b2.setText("Start capture + overlay");
        b2.setOnClickListener(v -> startCapture());
        ll.addView(b2);

        setContentView(ll);
    }

    private void startCapture() {
        if (!Settings.canDrawOverlays(this)) {
            startActivityForResult(
                    new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:" + getPackageName())),
                    REQ_OVERLAY);
            return;
        }
        MediaProjectionManager mpm = (MediaProjectionManager) getSystemService(MEDIA_PROJECTION_SERVICE);
        startActivityForResult(mpm.createScreenCaptureIntent(), REQ_CAPTURE);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_CAPTURE && resultCode == RESULT_OK && data != null) {
            Intent svc = new Intent(this, CaptureService.class);
            svc.putExtra("resultCode", resultCode);
            svc.putExtra("data", data);
            startForegroundService(svc);
            startService(new Intent(this, OverlayService.class));
        }
    }
}
