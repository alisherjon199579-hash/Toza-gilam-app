package uz.uykassa.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.NetworkInfo;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * Ilova yopiq turganda ham (fonda, taxminan har 15 daqiqada - android tizimi shunchalik
 * tez-tez ruxsat beradi) serverni tekshirib, bildirishnoma ko'rsatadi.
 * Ilova ochiq bo'lganda tezroq (har 10 soniyada) tekshirish sahifaning o'zida (JS) ishlaydi.
 */
public class PushCheckReceiver extends BroadcastReceiver {
    private static final String PREFS = "uykassa_push";
    private static final String KEY_SINCE = "since";
    private static final String SERVER_URL = "https://toza-gilam.uz/kassa-api";
    private static final String SYNC_KEY = "uk_9f3a7c2e51";
    private static final String DEVICE = "native-bg";

    @Override
    public void onReceive(final Context context, Intent intent) {
        final PendingResultHolder holder = new PendingResultHolder(goAsync());
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    check(context);
                } catch (Exception ignored) {
                } finally {
                    holder.finish();
                }
            }
        }).start();
    }

    private static boolean online(Context ctx) {
        try {
            ConnectivityManager cm = (ConnectivityManager) ctx.getSystemService(Context.CONNECTIVITY_SERVICE);
            NetworkInfo ni = cm == null ? null : cm.getActiveNetworkInfo();
            return ni != null && ni.isConnected();
        } catch (Exception e) {
            return true;
        }
    }

    private static void check(Context ctx) throws Exception {
        if (!online(ctx)) {
            return;
        }
        SharedPreferences prefs = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        long since = prefs.getLong(KEY_SINCE, 0);
        String urlStr = SERVER_URL + "/api/push/last?since=" + since + "&device=" + DEVICE + "&key=" + SYNC_KEY;
        HttpURLConnection conn = (HttpURLConnection) new URL(urlStr).openConnection();
        conn.setConnectTimeout(8000);
        conn.setReadTimeout(8000);
        conn.setRequestMethod("GET");
        int code = conn.getResponseCode();
        if (code != 200) {
            conn.disconnect();
            return;
        }
        StringBuilder sb = new StringBuilder();
        BufferedReader r = new BufferedReader(new InputStreamReader(conn.getInputStream(), "UTF-8"));
        String line;
        while ((line = r.readLine()) != null) {
            sb.append(line);
        }
        r.close();
        conn.disconnect();
        JSONArray arr = new JSONArray(sb.toString());
        long maxId = since;
        for (int i = 0; i < arr.length(); i++) {
            JSONObject o = arr.getJSONObject(i);
            long id = o.optLong("id", since);
            String title = o.optString("title", "Uy kassasi");
            String body = o.optString("body", "");
            String tag = o.optString("tag", "");
            Notifier.show(ctx, title, body, tag);
            if (id > maxId) {
                maxId = id;
            }
        }
        if (maxId != since) {
            prefs.edit().putLong(KEY_SINCE, maxId).apply();
        }
    }

    /** goAsync()'ning natijasini thread ichidan yakunlash uchun kichik yordamchi. */
    private static final class PendingResultHolder {
        private final PendingResult pr;

        PendingResultHolder(PendingResult pr) {
            this.pr = pr;
        }

        void finish() {
            try {
                pr.finish();
            } catch (Exception ignored) {
            }
        }
    }
}
