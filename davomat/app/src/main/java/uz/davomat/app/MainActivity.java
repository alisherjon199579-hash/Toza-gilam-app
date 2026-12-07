package uz.davomat.app;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Matrix;
import android.media.ExifInterface;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.MediaStore;
import android.util.Base64;
import android.webkit.GeolocationPermissions;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;

public class MainActivity extends Activity {

    private static final int REQ_LOCATION = 11;
    private static final int REQ_CAMERA_FOR_PHOTO = 12;
    private static final int REQ_CAMERA_FOR_WEB = 13;
    private static final int REQ_NOTIF = 14;
    private static final int REQ_TAKE_PHOTO = 21;
    private static final int REQ_FILE = 22;

    private WebView web;
    private ValueCallback<Uri[]> fileCallback;
    private PermissionRequest pendingWebPermission;

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(0xFF0F766E);

        NotificationHelper.ensureChannel(this);
        ReminderScheduler.rescheduleSaved(this);

        if (Build.VERSION.SDK_INT >= 33 && !has(Manifest.permission.POST_NOTIFICATIONS)) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQ_NOTIF);
        }

        web = new WebView(this);
        setContentView(web);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setAllowFileAccess(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setGeolocationEnabled(true);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);

        web.setWebViewClient(new WebViewClient());
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(final PermissionRequest request) {
                runOnUiThread(() -> {
                    boolean wantsCamera = false;
                    for (String r : request.getResources()) {
                        if (PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(r)) wantsCamera = true;
                    }
                    if (!wantsCamera) { request.deny(); return; }
                    if (has(Manifest.permission.CAMERA)) {
                        request.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
                    } else {
                        pendingWebPermission = request;
                        requestPermissions(new String[]{Manifest.permission.CAMERA}, REQ_CAMERA_FOR_WEB);
                    }
                });
            }

            @Override
            public void onGeolocationPermissionsShowPrompt(String origin, GeolocationPermissions.Callback callback) {
                callback.invoke(origin, true, false);
            }

            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> cb, FileChooserParams params) {
                if (fileCallback != null) fileCallback.onReceiveValue(null);
                fileCallback = cb;
                try {
                    startActivityForResult(params.createIntent(), REQ_FILE);
                } catch (ActivityNotFoundException e) {
                    fileCallback = null;
                    return false;
                }
                return true;
            }
        });

        web.addJavascriptInterface(new Bridge(), "DavomatNative");
        web.loadUrl("file:///android_asset/index.html");
    }

    private boolean has(String perm) {
        return Build.VERSION.SDK_INT < 23 || checkSelfPermission(perm) == PackageManager.PERMISSION_GRANTED;
    }

    /** JavaScript ichidagi window.fn(arg) ni chaqiradi (arg - matn yoki null). */
    private void sendJs(final String fn, final String arg) {
        final String q = arg == null ? "null" : JSONObject.quote(arg);
        runOnUiThread(() -> web.evaluateJavascript("window." + fn + "&&window." + fn + "(" + q + ")", null));
    }

    // ------------------------------------------------ JS ko'prigi
    public class Bridge {
        @JavascriptInterface
        public void getLocation() { runOnUiThread(MainActivity.this::startLocation); }

        @JavascriptInterface
        public void takePhoto() { runOnUiThread(MainActivity.this::startPhoto); }

        @JavascriptInterface
        public void scheduleReminders(String json) { ReminderScheduler.saveAndSchedule(MainActivity.this, json); }

        @JavascriptInterface
        public String version() {
            try {
                return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
            } catch (Exception e) {
                return "";
            }
        }
    }

    // ------------------------------------------------ joylashuv
    private void startLocation() {
        if (!has(Manifest.permission.ACCESS_FINE_LOCATION) && !has(Manifest.permission.ACCESS_COARSE_LOCATION)) {
            requestPermissions(new String[]{Manifest.permission.ACCESS_FINE_LOCATION,
                    Manifest.permission.ACCESS_COARSE_LOCATION}, REQ_LOCATION);
            return;
        }
        LocationHelper.request(this, json -> sendJs("__onLocation", json));
    }

    // ------------------------------------------------ kamera ilovasi orqali selfi
    private File photoFile() { return new File(getCacheDir(), PhotoProvider.FILE_NAME); }

    private void startPhoto() {
        if (!has(Manifest.permission.CAMERA)) {
            requestPermissions(new String[]{Manifest.permission.CAMERA}, REQ_CAMERA_FOR_PHOTO);
            return;
        }
        File f = photoFile();
        if (f.exists()) f.delete();
        Uri uri = PhotoProvider.uri();
        Intent i = new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
        i.putExtra(MediaStore.EXTRA_OUTPUT, uri);
        i.putExtra("android.intent.extras.CAMERA_FACING", 1);
        i.putExtra("android.intent.extras.LENS_FACING_FRONT", 1);
        i.putExtra("android.intent.extra.USE_FRONT_CAMERA", true);
        i.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
        i.setClipData(ClipData.newRawUri("selfie", uri));
        try {
            startActivityForResult(i, REQ_TAKE_PHOTO);
        } catch (ActivityNotFoundException | SecurityException e) {
            sendJs("__onPhoto", null);
        }
    }

    private String encodePhoto(File f) {
        try {
            if (!f.exists() || f.length() == 0) return null;
            BitmapFactory.Options o = new BitmapFactory.Options();
            o.inJustDecodeBounds = true;
            BitmapFactory.decodeFile(f.getAbsolutePath(), o);
            int max = Math.max(o.outWidth, o.outHeight), sample = 1;
            while (max / (sample * 2) >= 720) sample *= 2;
            o = new BitmapFactory.Options();
            o.inSampleSize = sample;
            Bitmap bm = BitmapFactory.decodeFile(f.getAbsolutePath(), o);
            if (bm == null) return null;
            float scale = Math.min(1f, 720f / Math.max(bm.getWidth(), bm.getHeight()));
            Matrix m = new Matrix();
            m.postScale(scale, scale);
            int rot = new ExifInterface(f.getAbsolutePath())
                    .getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL);
            if (rot == ExifInterface.ORIENTATION_ROTATE_90) m.postRotate(90);
            else if (rot == ExifInterface.ORIENTATION_ROTATE_180) m.postRotate(180);
            else if (rot == ExifInterface.ORIENTATION_ROTATE_270) m.postRotate(270);
            Bitmap out = Bitmap.createBitmap(bm, 0, 0, bm.getWidth(), bm.getHeight(), m, true);
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            out.compress(Bitmap.CompressFormat.JPEG, 80, bos);
            f.delete();
            return "data:image/jpeg;base64," + Base64.encodeToString(bos.toByteArray(), Base64.NO_WRAP);
        } catch (Exception | OutOfMemoryError e) {
            return null;
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_TAKE_PHOTO) {
            final boolean ok = resultCode == RESULT_OK;
            new Thread(() -> sendJs("__onPhoto", ok ? encodePhoto(photoFile()) : null)).start();
        } else if (requestCode == REQ_FILE && fileCallback != null) {
            fileCallback.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(resultCode, data));
            fileCallback = null;
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(requestCode, permissions, results);
        boolean granted = false;
        for (int r : results) if (r == PackageManager.PERMISSION_GRANTED) granted = true;
        if (requestCode == REQ_LOCATION) {
            if (granted) LocationHelper.request(this, json -> sendJs("__onLocation", json));
            else sendJs("__onLocation", "{\"error\":\"ruxsat\"}");
        } else if (requestCode == REQ_CAMERA_FOR_PHOTO) {
            if (granted) startPhoto(); else sendJs("__onPhoto", null);
        } else if (requestCode == REQ_CAMERA_FOR_WEB && pendingWebPermission != null) {
            if (granted) pendingWebPermission.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
            else pendingWebPermission.deny();
            pendingWebPermission = null;
        }
    }

    @Override
    public void onBackPressed() {
        web.evaluateJavascript("(window.__onBack&&window.__onBack())?'1':'0'", value -> {
            if (!"\"1\"".equals(value)) MainActivity.super.onBackPressed();
        });
    }
}
