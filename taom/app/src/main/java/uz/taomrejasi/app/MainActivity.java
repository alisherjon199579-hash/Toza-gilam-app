package uz.taomrejasi.app;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebView;

public class MainActivity extends Activity {

    private WebView webView;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        NotificationHelper.ensureChannel(this);
        AlarmScheduler.scheduleAll(this);

        if(Build.VERSION.SDK_INT >= 33){
            if(checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                    != PackageManager.PERMISSION_GRANTED){
                requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1001);
            }
        }

        webView = new WebView(this);
        setContentView(webView);

        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setCacheMode(WebSettings.LOAD_DEFAULT);

        webView.addJavascriptInterface(new JsBridge(this), "AndroidBridge");
        webView.loadUrl("file:///android_asset/index.html");
    }

    public static class JsBridge {
        private final Activity activity;
        JsBridge(Activity activity){ this.activity = activity; }

        @JavascriptInterface
        public void savePlan(String json){
            DataStore.savePlan(activity, json);
            // Reja o'zgardi - eslatmalarni (har bir taomning o'z vaqtida) shu zahoti qayta hisoblaymiz
            AlarmScheduler.scheduleAll(activity);
        }

        @JavascriptInterface
        public void saveOmbor(String json){
            DataStore.saveOmbor(activity, json);
        }

        @JavascriptInterface
        public void saveShopping(String json){
            DataStore.saveShopping(activity, json);
        }

        @JavascriptInterface
        public void notifyOut(String itemName){
            // Mahsulot "Yo'q" deb belgilangan zahoti, darhol telefon bildirishnomasi
            int notifId = 7000 + Math.abs(itemName.hashCode() % 1000);
            NotificationHelper.show(activity, notifId, "Ombor",
                    "\"" + itemName + "\" tugadi — bozor ro'yxatiga qo'shildi.");
        }
    }
}
