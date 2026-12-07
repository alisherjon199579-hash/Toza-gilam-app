package uz.uykassa.app;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.webkit.WebSettings;
import android.webkit.WebView;

public class MainActivity extends Activity {

    private static final int REQ_NOTIF = 41;
    private WebView webView;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        webView = new WebView(this);
        setContentView(webView);

        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        // Uy kassasi o'z ma'lumotlarini localStorage'da saqlaydi - shuni ishlashi uchun kerak
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setCacheMode(WebSettings.LOAD_DEFAULT);
        // Oila a'zolari o'rtasida login va bildirishnomalarni ulashish uchun ko'prik
        webView.addJavascriptInterface(new Notifier.Bridge(this), "UyKassaApp");

        webView.loadUrl("file:///android_asset/index.html");

        askNotificationPermission();
        PushScheduler.schedule(this);
    }

    private void askNotificationPermission() {
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQ_NOTIF);
        }
    }

    @Override
    public void onBackPressed() {
        // Ilova bitta sahifali bo'lgani uchun orqaga tugmasi ilovani yopadi
        super.onBackPressed();
    }
}
