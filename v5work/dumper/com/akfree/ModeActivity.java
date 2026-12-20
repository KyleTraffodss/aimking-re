package com.akfree;

import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.File;
import java.io.FileOutputStream;

/** Simple mode selector: SAFE (low tables) vs BIG (all tables). */
public class ModeActivity extends Activity {
    private static final String MODE_FILE =
            "/sdcard/Android/data/com.xxxx.seconding/files/aq_mode.txt";
    private TextView status;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER);
        root.setBackgroundColor(Color.BLACK);
        root.setPadding(60, 60, 60, 60);

        TextView title = new TextView(this);
        title.setText("AimKing AutoQueue Mode");
        title.setTextColor(Color.WHITE);
        title.setTextSize(22);
        title.setGravity(Gravity.CENTER);
        root.addView(title);

        status = new TextView(this);
        status.setTextColor(Color.YELLOW);
        status.setTextSize(18);
        status.setGravity(Gravity.CENTER);
        status.setPadding(0, 30, 0, 30);
        root.addView(status);

        Button safe = new Button(this);
        safe.setText("SAFE MODE (meja kecil)");
        safe.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { write("safe"); }
        });
        root.addView(safe);

        Button big = new Button(this);
        big.setText("BIG TABLE (semua meja)");
        big.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { write("big"); }
        });
        root.addView(big);

        setContentView(root);
        refresh();
    }

    private void write(String mode) {
        try {
            new File(MODE_FILE).getParentFile().mkdirs();
            FileOutputStream o = new FileOutputStream(MODE_FILE);
            o.write(mode.getBytes("UTF-8"));
            o.close();
        } catch (Throwable ignored) {}
        refresh();
    }

    private void refresh() {
        String m = "safe";
        try {
            File f = new File(MODE_FILE);
            if (f.exists()) {
                byte[] buf = new byte[16];
                java.io.FileInputStream in = new java.io.FileInputStream(f);
                int n = in.read(buf);
                in.close();
                if (n > 0) m = new String(buf, 0, n, "UTF-8").trim();
            }
        } catch (Throwable ignored) {}
        status.setText("Current: " + m.toUpperCase());
    }
}
