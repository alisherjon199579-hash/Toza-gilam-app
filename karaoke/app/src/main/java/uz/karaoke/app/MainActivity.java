package uz.karaoke.app;

import android.Manifest;
import android.app.Activity;
import android.content.ContentValues;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.provider.OpenableColumns;
import android.util.Base64;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;

public class MainActivity extends Activity {
    private static final int REQ_FILE = 1;
    private static final int REQ_PERM = 2;

    private WebView web;
    private ValueCallback<Uri[]> chooser;
    private OutputStream out;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        if (Build.VERSION.SDK_INT >= 21) {
            getWindow().setStatusBarColor(0xFF14151A);
        }
        web = new WebView(this);
        web.setBackgroundColor(0xFF14151A);
        setContentView(web);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        s.setMediaPlaybackRequiresUserGesture(false);

        web.addJavascriptInterface(new Bridge(), "AndroidSave");
        web.setWebViewClient(new WebViewClient());
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView w, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (chooser != null) chooser.onReceiveValue(null);
                chooser = cb;
                Intent i = new Intent(Intent.ACTION_GET_CONTENT);
                i.addCategory(Intent.CATEGORY_OPENABLE);
                i.setType("audio/*");
                try {
                    startActivityForResult(Intent.createChooser(i, "Qo'shiqni tanlang"), REQ_FILE);
                } catch (Exception e) {
                    chooser = null;
                    return false;
                }
                return true;
            }
        });
        web.loadUrl("file:///android_asset/index.html");
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req != REQ_FILE || chooser == null) return;
        final ValueCallback<Uri[]> cb = chooser;
        chooser = null;
        if (res != RESULT_OK || data == null) {
            cb.onReceiveValue(null);
            return;
        }
        final Uri[] uris = WebChromeClient.FileChooserParams.parseResult(res, data);
        if (uris == null || uris.length == 0) {
            cb.onReceiveValue(null);
            return;
        }
        // Faylni ilova papkasiga nusxalaymiz: WebView content:// ni o'qiy olmasligi mumkin.
        new Thread(new Runnable() {
            @Override
            public void run() {
                Uri[] result = null;
                String err = null;
                boolean perm = false;
                try {
                    File[] old = getCacheDir().listFiles();
                    if (old != null) {
                        for (File o : old) if (o.getName().startsWith("pick_")) o.delete();
                    }
                    Uri src = uris[0];
                    File f = new File(getCacheDir(), "pick_" + displayName(src));
                    InputStream in = getContentResolver().openInputStream(src);
                    if (in == null) throw new Exception("Faylni ochib bo'lmadi");
                    FileOutputStream os = new FileOutputStream(f);
                    byte[] buf = new byte[65536];
                    int n;
                    while ((n = in.read(buf)) > 0) os.write(buf, 0, n);
                    os.close();
                    in.close();
                    result = new Uri[]{Uri.fromFile(f)};
                } catch (SecurityException e) {
                    perm = true;
                    err = "Fayllarga ruxsat bering va qayta tanlang.";
                } catch (Exception e) {
                    err = "Faylni o'qib bo'lmadi: " + e.getMessage();
                }
                final Uri[] r = result;
                final String msg = err;
                final boolean needPerm = perm;
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        cb.onReceiveValue(r);
                        if (msg != null) Toast.makeText(MainActivity.this, msg, Toast.LENGTH_LONG).show();
                        if (needPerm && Build.VERSION.SDK_INT >= 23) {
                            String p = Build.VERSION.SDK_INT >= 33
                                    ? "android.permission.READ_MEDIA_AUDIO"
                                    : Manifest.permission.READ_EXTERNAL_STORAGE;
                            requestPermissions(new String[]{p}, REQ_PERM);
                        }
                    }
                });
            }
        }).start();
    }

    private String displayName(Uri u) {
        String n = null;
        Cursor c = null;
        try {
            c = getContentResolver().query(u, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null);
            if (c != null && c.moveToFirst()) n = c.getString(0);
        } catch (Exception ignored) {
        } finally {
            if (c != null) c.close();
        }
        if (n == null || n.length() == 0) n = u.getLastPathSegment();
        if (n == null || n.length() == 0) n = "qoshiq";
        n = n.replaceAll("[\\\\/:*?\"<>|]", "_");
        if (!n.contains(".")) n += ".mp3";
        return n;
    }

    @Override
    public void onBackPressed() {
        finish();
    }

    /** Sahifadan fayl saqlash (Yuklashlar/Karaoke papkasiga). */
    private class Bridge {
        @JavascriptInterface
        public boolean begin(String name, String mime) {
            try {
                closeQuiet();
                String safe = name.replaceAll("[\\\\/:*?\"<>|]", "_");
                if (Build.VERSION.SDK_INT >= 29) {
                    ContentValues v = new ContentValues();
                    v.put(MediaStore.MediaColumns.DISPLAY_NAME, safe);
                    v.put(MediaStore.MediaColumns.MIME_TYPE, mime);
                    v.put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/Karaoke");
                    Uri u = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
                    if (u == null) return false;
                    out = getContentResolver().openOutputStream(u);
                } else {
                    if (checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) {
                        requestPermissions(new String[]{Manifest.permission.WRITE_EXTERNAL_STORAGE}, REQ_PERM);
                        return false;
                    }
                    File dir = new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "Karaoke");
                    dir.mkdirs();
                    out = new FileOutputStream(new File(dir, safe));
                }
                return out != null;
            } catch (Exception e) {
                closeQuiet();
                return false;
            }
        }

        @JavascriptInterface
        public boolean chunk(String b64) {
            try {
                out.write(Base64.decode(b64, Base64.DEFAULT));
                return true;
            } catch (Exception e) {
                closeQuiet();
                return false;
            }
        }

        @JavascriptInterface
        public String end() {
            closeQuiet();
            return "Yuklashlar/Karaoke";
        }

        @JavascriptInterface
        public void abort() {
            closeQuiet();
        }
    }

    private void closeQuiet() {
        try {
            if (out != null) out.close();
        } catch (Exception ignored) {
        }
        out = null;
    }
}
