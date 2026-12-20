package uz.tozagilam.mijoz;

import android.app.Activity;
import android.app.DownloadManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.IntentFilter;
import android.os.Build;
import android.provider.Settings;
import android.webkit.JavascriptInterface;
import java.io.File;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

/** Toza Gilam mijozlar ilovasi: sahifa APK ichida, tashqi havolalar telefon dasturlarida ochiladi. */
public class MainActivity extends Activity {
    private WebView web;
    private long dlId = -1;
    private String pendingOpen = null;
    private BroadcastReceiver dlReceiver;

    /** Sahifadagi "Yangilash" tugmasi uchun. Faqat APK ichidagi sahifa ochiladi. */
    class Bridge {
        /** Sahifa serverdan javob olganda: fondagi tekshiruv shu holatdan davom etadi. */
        @JavascriptInterface
        public void sync(String phone, String device, String lang, int bonus, String lastNews) {
            NewsJob.save(MainActivity.this, phone, device, lang, bonus, lastNews);
            if (!phone.isEmpty()) runOnUiThread(() -> askNotifications());
        }

        /** «Do'stga yuborish»: telefondagi ulashish oynasini ochadi. */
        @JavascriptInterface
        public void share(String text) {
            runOnUiThread(() -> {
                try {
                    android.content.Intent i = new android.content.Intent(android.content.Intent.ACTION_SEND);
                    i.setType("text/plain");
                    i.putExtra(android.content.Intent.EXTRA_TEXT, text);
                    startActivity(android.content.Intent.createChooser(i, null));
                } catch (Exception ignored) {
                }
            });
        }

        /** Tasdiqlash belgisi: fondagi tekshiruv ham ishlashi uchun. */
        @JavascriptInterface
        public void setTok(String tok) {
            NewsJob.saveTok(MainActivity.this, tok);
        }

        /** Zudlik bilan keladigan bildirishnoma (FCM) belgisi; bo'lmasa bo'sh. */
        @JavascriptInterface
        public String getFcm() {
            return NewsJob.fcm(MainActivity.this);
        }

        /** Bildirishnomani bosib kirilganda qaysi bo'limni ochish (bir marta o'qiladi). */
        /** Oldingi qulash haqida ma'lumot (bir marta o'qiladi), sahifa serverga yuboradi. */
        @JavascriptInterface
        public String getCrash() {
            android.content.SharedPreferences sp = MainActivity.this.getSharedPreferences("crash", android.content.Context.MODE_PRIVATE);
            String c = sp.getString("c", "");
            if (!c.isEmpty()) sp.edit().remove("c").apply();
            return c;
        }

        @JavascriptInterface
        public String getOpen() {
            String o = pendingOpen == null ? "" : pendingOpen;
            pendingOpen = null;
            return o;
        }

        @JavascriptInterface
        public boolean hasUpdate() {
            return Updater.available();
        }

        @JavascriptInterface
        public void update() {
            runOnUiThread(() -> startUpdate());
        }
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setTextZoom(100);
        web.addJavascriptInterface(new Bridge(), "App");
        initPush();
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onGeolocationPermissionsShowPrompt(String origin, android.webkit.GeolocationPermissions.Callback cb) {
                if (Build.VERSION.SDK_INT >= 23 && checkSelfPermission(android.Manifest.permission.ACCESS_FINE_LOCATION)
                        != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                    geoCb = cb;
                    geoOrigin = origin;
                    requestPermissions(new String[]{android.Manifest.permission.ACCESS_FINE_LOCATION,
                            android.Manifest.permission.ACCESS_COARSE_LOCATION}, 2);
                } else {
                    cb.invoke(origin, true, false);
                }
            }
        });
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, String url) {
                if (url.startsWith("file:///android_asset/")) return false;
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
                } catch (Exception e) {
                    Toast.makeText(MainActivity.this, "Ochadigan dastur topilmadi", Toast.LENGTH_SHORT).show();
                }
                return true;
            }
        });
        // Android 15 (targetSdk 35): ilova butun ekranga chiqadi, shuning uchun tizim panellari va klaviatura uchun joy qoldiramiz
        web.setOnApplyWindowInsetsListener((v, in) -> {
            int top = in.getSystemWindowInsetTop(), bottom = in.getSystemWindowInsetBottom();
            if (Build.VERSION.SDK_INT >= 30) {
                bottom = Math.max(bottom, in.getInsets(android.view.WindowInsets.Type.ime()).bottom);
            }
            v.setPadding(in.getSystemWindowInsetLeft(), top, in.getSystemWindowInsetRight(), bottom);
            return in;
        });
        setContentView(web);
        try {
            NewsJob.schedule(this);
        } catch (Exception e) {
            android.util.Log.w("TozaGilam", "Fon tekshiruvi yoqilmadi", e); // ilova baribir ochilsin
        }
        installCrashLog();
        pendingOpen = getIntent() == null ? null : getIntent().getStringExtra("open");
        web.loadUrl("file:///android_asset/index.html");
    }

    /** Ilova qulasa, sababini saqlab qo'yadi; keyingi ochilishda serverga yuboriladi. */
    private void installCrashLog() {
        try {
            final Thread.UncaughtExceptionHandler old = Thread.getDefaultUncaughtExceptionHandler();
            Thread.setDefaultUncaughtExceptionHandler(new Thread.UncaughtExceptionHandler() {
                @Override
                public void uncaughtException(Thread t, Throwable e) {
                    try {
                        java.io.StringWriter sw = new java.io.StringWriter();
                        e.printStackTrace(new java.io.PrintWriter(sw));
                        org.json.JSONObject j = new org.json.JSONObject();
                        j.put("msg", e.getClass().getName() + ": " + String.valueOf(e.getMessage()));
                        j.put("stack", sw.toString());
                        j.put("dev", android.os.Build.MANUFACTURER + " " + android.os.Build.MODEL + ", Android " + android.os.Build.VERSION.RELEASE);
                        MainActivity.this.getSharedPreferences("crash", android.content.Context.MODE_PRIVATE).edit().putString("c", j.toString()).commit();
                    } catch (Throwable ignored) {
                    }
                    if (old != null) old.uncaughtException(t, e);
                }
            });
        } catch (Throwable ignored) {
        }
    }

    @Override
    protected void onNewIntent(android.content.Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        pendingOpen = intent == null ? null : intent.getStringExtra("open");
        if (pendingOpen != null && web != null) web.evaluateJavascript("window.openFromPush&&window.openFromPush()", null);
    }

    @Override
    protected void onResume() {
        super.onResume();
        Updater.check(has -> {
            if (has) runOnUiThread(() -> web.evaluateJavascript("window.showUpdate&&window.showUpdate()", null));
        });
    }

    private android.webkit.GeolocationPermissions.Callback geoCb;
    private String geoOrigin;

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] res) {
        super.onRequestPermissionsResult(code, perms, res);
        if (code == 2 && geoCb != null) {
            boolean ok = false;
            for (int r : res) if (r == android.content.pm.PackageManager.PERMISSION_GRANTED) ok = true;
            geoCb.invoke(geoOrigin, ok, false);
            geoCb = null;
        }
    }

    private void initPush() {
        try {
            com.google.firebase.messaging.FirebaseMessaging.getInstance().getToken().addOnSuccessListener(tok -> {
                if (tok == null || tok.isEmpty() || tok.equals(NewsJob.fcm(this))) return;
                NewsJob.saveFcm(this, tok);
                runOnUiThread(() -> {
                    try {
                        web.evaluateJavascript("if(window.hello)hello()", null);
                    } catch (Exception ignored) {
                    }
                });
            });
        } catch (Throwable ignored) {
            // google-services.json yo'q yoki Google xizmatlari yo'q: oddiy tekshiruv ishlayveradi
        }
    }

    private boolean asked;

    private void askNotifications() {
        if (asked || Build.VERSION.SDK_INT < 33) return;
        asked = true;
        if (checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 1);
        }
    }

    @Override
    protected void onDestroy() {
        if (dlReceiver != null) {
            try {
                unregisterReceiver(dlReceiver);
            } catch (Exception ignored) {
            }
        }
        super.onDestroy();
    }

    private void startUpdate() {
        if (Build.VERSION.SDK_INT >= 26 && !getPackageManager().canRequestPackageInstalls()) {
            Toast.makeText(this, "Avval shu ilovaga o'rnatishga ruxsat bering, keyin qaytib \"Yangilash\"ni bosing",
                    Toast.LENGTH_LONG).show();
            try {
                startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:" + getPackageName())));
            } catch (Exception ignored) {
            }
            return;
        }
        if (dlId != -1) {
            Toast.makeText(this, "Yuklanmoqda…", Toast.LENGTH_SHORT).show();
            return;
        }
        try {
            final DownloadManager dm = (DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE);
            File dir = getExternalFilesDir(android.os.Environment.DIRECTORY_DOWNLOADS);
            if (dir != null) {
                new File(dir, "toza-gilam-mijoz.apk").delete();
            }
            DownloadManager.Request rq = new DownloadManager.Request(Uri.parse(Updater.APK_URL))
                    .setTitle("Toza Gilam yangilanishi")
                    .setMimeType("application/vnd.android.package-archive")
                    .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE)
                    .setDestinationInExternalFilesDir(this, android.os.Environment.DIRECTORY_DOWNLOADS, "toza-gilam-mijoz.apk");
            if (dlReceiver == null) {
                dlReceiver = new BroadcastReceiver() {
                    @Override
                    public void onReceive(Context c, Intent i) {
                        if (i.getLongExtra(DownloadManager.EXTRA_DOWNLOAD_ID, -1) != dlId) {
                            return;
                        }
                        long id = dlId;
                        dlId = -1;
                        Uri apk = dm.getUriForDownloadedFile(id);
                        if (apk == null) {
                            Toast.makeText(MainActivity.this, "Yuklab bo'lmadi. Internetni tekshirib, qayta urinib ko'ring",
                                    Toast.LENGTH_LONG).show();
                            return;
                        }
                        try {
                            startActivity(new Intent(Intent.ACTION_VIEW)
                                    .setDataAndType(apk, "application/vnd.android.package-archive")
                                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK));
                        } catch (Exception ignored) {
                        }
                    }
                };
                IntentFilter f = new IntentFilter(DownloadManager.ACTION_DOWNLOAD_COMPLETE);
                if (Build.VERSION.SDK_INT >= 33) {
                    registerReceiver(dlReceiver, f, Context.RECEIVER_EXPORTED);
                } else {
                    registerReceiver(dlReceiver, f);
                }
            }
            dlId = dm.enqueue(rq);
            Toast.makeText(this, "Yangi versiya yuklanmoqda…", Toast.LENGTH_LONG).show();
        } catch (Exception e) {
            dlId = -1;
        }
    }

    @Override
    public void onBackPressed() {
        web.evaluateJavascript("window.goBack&&window.goBack()", r -> {
            if (!"true".equals(r)) finish();
        });
    }
}
