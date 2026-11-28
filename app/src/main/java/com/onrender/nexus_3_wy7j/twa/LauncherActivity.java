
package com.onrender.nexus_3_wy7j.twa;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import java.net.HttpURLConnection;
import java.net.URL;

public class LauncherActivity extends Activity {

    private final Handler handler = new Handler(Looper.getMainLooper());

    private static final String SERVER_URL =
            "https://nexus-3-wy7j.onrender.com/";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        setRequestedOrientation(
                ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
        );

        getWindow().setStatusBarColor(Color.rgb(8, 8, 11));
        getWindow().setNavigationBarColor(Color.BLACK);

        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setGravity(Gravity.CENTER);
        layout.setBackgroundColor(Color.rgb(8, 8, 11));
        layout.setPadding(32, 32, 32, 32);

        TextView logo = new TextView(this);
        logo.setText("N E X U S");
        logo.setTextSize(36);
        logo.setTypeface(null, Typeface.BOLD);
        logo.setTextColor(Color.rgb(180, 120, 255));
        logo.setGravity(Gravity.CENTER);

        TextView subtitle = new TextView(this);
        subtitle.setText("INTELIGÊNCIA ARTIFICIAL • 3.0");
        subtitle.setTextSize(12);
        subtitle.setTextColor(Color.rgb(170, 150, 200));
        subtitle.setGravity(Gravity.CENTER);
        subtitle.setPadding(0, 12, 0, 48);

        ProgressBar loading = new ProgressBar(this);
        loading.setIndeterminateTintList(
                android.content.res.ColorStateList.valueOf(
                        Color.rgb(170, 100, 255)
                )
        );

        TextView status = new TextView(this);
        status.setText("Inicializando sistemas...");
        status.setTextSize(14);
        status.setTextColor(Color.rgb(190, 170, 220));
        status.setGravity(Gravity.CENTER);
        status.setPadding(0, 32, 0, 0);

        layout.addView(logo);
        layout.addView(subtitle);
        layout.addView(loading);
        layout.addView(status);

        setContentView(layout);

        new Handler(Looper.getMainLooper()).postDelayed(() -> abrirNexus(), 1500);

    }

    private void abrirNexus() {
    Intent intent = new Intent(this, NexusTwaActivity.class);
    startActivity(intent);
    finish();
}
}
