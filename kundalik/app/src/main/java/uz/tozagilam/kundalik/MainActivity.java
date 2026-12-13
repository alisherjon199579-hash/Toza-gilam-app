package uz.tozagilam.kundalik;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.DownloadManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;

/**
 * "Onlayn kundalik" ilovasini WebView ichida ochadi (haqiqiy server, BuildConfig.BASE_URL).
 * Ochilganda GitHub'dagi "kundalik" relizini tekshirib, yangi versiya bo'lsa
 * tepada banner ko'rsatadi; bosilsa yangi APK yuklanib o'rnatish oynasi ochiladi.
 */
public class MainActivity extends Activity {

    private WebView webView;
    private TextView updateBar;
    private ValueCallback<Uri[]> fileCallback;
    private static final int REQ_FILE = 1;
    private long dlId = -1;
    private BroadcastReceiver dlReceiver;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);

        updateBar = new TextView(this);
        updateBar.setText("Yangi versiya tayyor — yangilash uchun shu yerni bosing");
        updateBar.setBackgroundColor(Color.parseColor("#B45309"));
        updateBar.setTextColor(Color.WHITE);
        updateBar.setGravity(Gravity.CENTER);
        updateBar.setPadding(16, 20, 16, 20);
        updateBar.setTextSize(13);
        updateBar.setVisibility(View.GONE);
        updateBar.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                startUpdate();
            }
        });
        root.addView(updateBar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        webView = new WebView(this);
        root.addView(webView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        setContentView(root);

        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setCacheMode(WebSettings.LOAD_DEFAULT);
        settings.setMediaPlaybackRequiresUserGesture(false);

        // Login qilgandan keyin sessiya cookie'si ilova yopib-ochilganda ham
        // saqlanib qolishi uchun: cookie qabul qilishni yoqamiz va uni diskka
        // yozib qo'yamiz (onPause'da flush() chaqiriladi, chunki tizim ilovani
        // kutilmaganda o'ldirsa ham cookie yo'qolmasin).
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(webView, true);

        final String host = Uri.parse(BuildConfig.BASE_URL).getHost();

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri u = request.getUrl();
                String scheme = u.getScheme() == null ? "" : u.getScheme();
                boolean http = scheme.equals("http") || scheme.equals("https");
                if (http && host != null && host.equalsIgnoreCase(u.getHost())) {
                    return false;
                }
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, u));
                } catch (Exception ignored) {
                }
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    String html = "<html><body style='font-family:sans-serif;text-align:center;padding:48px 24px'>"
                            + "<h2>Internet yo'q yoki server ishlamayapti</h2>"
                            + "<p>Aloqani tekshirib, qayta urinib ko'ring.</p>"
                            + "<a href='" + BuildConfig.BASE_URL + "' style='display:inline-block;padding:14px 28px;"
                            + "background:#0F766E;color:#fff;border-radius:12px;text-decoration:none'>Qayta urinish</a>"
                            + "</body></html>";
                    view.loadDataWithBaseURL(BuildConfig.BASE_URL, html, "text/html", "utf-8", null);
                }
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (fileCallback != null) {
                    fileCallback.onReceiveValue(null);
                }
                fileCallback = callback;
                try {
                    startActivityForResult(params.createIntent(), REQ_FILE);
                } catch (Exception e) {
                    fileCallback = null;
                    return false;
                }
                return true;
            }
        });

        if (savedInstanceState != null) {
            webView.restoreState(savedInstanceState);
        } else {
            webView.loadUrl(BuildConfig.BASE_URL);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        Updater.check(new Updater.Callback() {
            @Override
            public void onResult(final boolean hasUpdate) {
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        updateBar.setVisibility(hasUpdate ? View.VISIBLE : View.GONE);
                    }
                });
            }
        });
    }

    private void startUpdate() {
        if (Build.VERSION.SDK_INT >= 26 && !getPackageManager().canRequestPackageInstalls()) {
            Toast.makeText(this, "Avval shu ilovaga o'rnatishga ruxsat bering, keyin qaytib bannerni bosing",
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
                new File(dir, "onlayn-kundalik.apk").delete();
            }
            DownloadManager.Request rq = new DownloadManager.Request(Uri.parse(Updater.APK_URL))
                    .setTitle("Onlayn kundalik yangilanishi")
                    .setMimeType("application/vnd.android.package-archive")
                    .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE)
                    .setDestinationInExternalFilesDir(this, android.os.Environment.DIRECTORY_DOWNLOADS, "onlayn-kundalik.apk");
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
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == REQ_FILE && fileCallback != null) {
            fileCallback.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(resultCode, data));
            fileCallback = null;
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        webView.saveState(outState);
    }

    @Override
    protected void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();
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

    @Override
    public void onBackPressed() {
        if (webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }
}
