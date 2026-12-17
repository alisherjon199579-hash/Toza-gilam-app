package uz.tozagilam.mijoz;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Yangi versiyani tekshiradi. GitHub'dagi "mijoz" relizining nomida versiya raqami bor
 * ("... (1.0.N)"); N ilovaning versionCode'idan katta bo'lsa, yangilanish bor.
 */
final class Updater {
    static final String APK_URL =
            "https://github.com/alisherjon199579-hash/Toza-gilam-app/releases/download/mijoz/toza-gilam-mijoz.apk";
    private static final String API_URL =
            "https://api.github.com/repos/alisherjon199579-hash/Toza-gilam-app/releases/tags/mijoz";
    private static final Pattern VER = Pattern.compile("\"name\"\\s*:\\s*\"[^\"]*\\(1\\.0\\.(\\d+)\\)");

    static volatile int latest;

    static boolean available() {
        if (BuildConfig.PLAY) return false; // Play Market o'zi yangilaydi
        return latest > BuildConfig.VERSION_CODE;
    }

    interface Callback {
        void onResult(boolean hasUpdate);
    }

    static void check(final Callback cb) {
        if (BuildConfig.PLAY) return;
        new Thread(new Runnable() {
            @Override
            public void run() {
                int v = fetch();
                if (v > 0) {
                    latest = v;
                }
                if (cb != null) {
                    cb.onResult(available());
                }
            }
        }).start();
    }

    static int fetch() {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(API_URL).openConnection();
            c.setConnectTimeout(15_000);
            c.setReadTimeout(15_000);
            c.setRequestProperty("Accept", "application/vnd.github+json");
            c.setRequestProperty("User-Agent", "TozaGilamMijoz");
            if (c.getResponseCode() != 200) {
                return 0;
            }
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            try (InputStream in = c.getInputStream()) {
                byte[] buf = new byte[8192];
                int n;
                while ((n = in.read(buf)) > 0 && out.size() < 400_000) {
                    out.write(buf, 0, n);
                }
            }
            Matcher m = VER.matcher(out.toString("UTF-8"));
            return m.find() ? Integer.parseInt(m.group(1)) : 0;
        } catch (Exception e) {
            return 0;
        } finally {
            if (c != null) {
                c.disconnect();
            }
        }
    }

    private Updater() {
    }
}
