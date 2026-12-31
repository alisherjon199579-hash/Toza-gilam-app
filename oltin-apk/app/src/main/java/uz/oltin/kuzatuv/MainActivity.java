package uz.oltin.kuzatuv;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.PowerManager;
import android.provider.Settings;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

public class MainActivity extends Activity {
    static final String SITE = "https://oltin.162-250-122-181.sslip.io/";
    private WebView web;
    private boolean failed;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setUserAgentString(s.getUserAgentString() + " OltinApp");
        web.setBackgroundColor(0xFF0F1216);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if (!r.isForMainFrame() || u.toString().startsWith(SITE)) return false;
                if ("https".equals(u.getScheme())) startActivity(new Intent(Intent.ACTION_VIEW, u));
                return true;
            }
            @Override public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame()) {
                    failed = true;
                    v.loadData("<body style='background:%230f1216;color:white;font:18px sans-serif;padding:30px'>Serverga ulanib bo'lmadi. Internetni tekshirib, ilovani qayta oching.</body>", "text/html", "utf-8");
                }
            }
        });
        setContentView(web);
        web.loadUrl(SITE);
        if (Build.VERSION.SDK_INT >= 33) requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1);
        else askBattery();
        startForegroundService(new Intent(this, WatchService.class));
    }

    @Override public void onRequestPermissionsResult(int code, String[] p, int[] r) { askBattery(); }

    private void askBattery() {
        if (!getSystemService(PowerManager.class).isIgnoringBatteryOptimizations(getPackageName())) {
            try {
                startActivity(new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:" + getPackageName())));
            } catch (Exception ignored) { }
        }
    }

    @Override protected void onResume() {
        super.onResume();
        if (failed) { failed = false; web.loadUrl(SITE); }
    }

    @Override public void onBackPressed() {
        if (web.canGoBack()) web.goBack(); else super.onBackPressed();
    }
}
