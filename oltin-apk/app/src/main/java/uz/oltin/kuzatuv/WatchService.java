package uz.oltin.kuzatuv;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Locale;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

/** Har daqiqada serverdan signalni so'raydi va bildirishnoma chiqaradi. */
public class WatchService extends Service {
    private ScheduledExecutorService timer;

    @Override public void onCreate() {
        super.onCreate();
        NotificationManager m = getSystemService(NotificationManager.class);
        m.createNotificationChannel(new NotificationChannel("watch", "Kuzatuv holati", NotificationManager.IMPORTANCE_MIN));
        NotificationChannel c = new NotificationChannel("signal", "Signallar", NotificationManager.IMPORTANCE_HIGH);
        c.enableVibration(true);
        c.setVibrationPattern(new long[]{0, 400, 200, 400, 200, 400});
        m.createNotificationChannel(c);
        Notification n = build("watch", "Oltin Kuzatuv", "Signal kuzatilmoqda");
        if (Build.VERSION.SDK_INT >= 34) startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        else startForeground(1, n);
        timer = Executors.newSingleThreadScheduledExecutor();
        timer.scheduleWithFixedDelay(this::check, 3, 60, TimeUnit.SECONDS);
    }

    private Notification build(String channel, String title, String text) {
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, channel).setSmallIcon(R.drawable.ic_stat).setContentTitle(title)
                .setContentText(text).setContentIntent(open).setAutoCancel(true).build();
    }

    private void show(int id, String channel, String title, String text) {
        getSystemService(NotificationManager.class).notify(id, build(channel, title, text));
    }

    private void check() {
        try {
            HttpURLConnection h = (HttpURLConnection) new URL(MainActivity.SITE + "api/signal").openConnection();
            h.setConnectTimeout(15000);
            h.setReadTimeout(15000);
            if (h.getResponseCode() != 200) {
                show(1, "watch", "Oltin Kuzatuv", h.getResponseCode() == 404 ? "Serverni yangilang: o'rnatish buyrug'ini bajaring" : "Server javob bermayapti");
                return;
            }
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            try (InputStream in = h.getInputStream()) {
                byte[] b = new byte[2048];
                for (int n; (n = in.read(b)) > 0; ) out.write(b, 0, n);
            }
            JSONObject j = new JSONObject(out.toString("UTF-8"));
            SharedPreferences p = getSharedPreferences("oltin", MODE_PRIVATE);
            String version = j.optString("version"), old = p.getString("version", "");
            if (!version.equals(old)) {
                if (!old.isEmpty()) show(3, "signal", "Oltin Kuzatuv yangilandi", "Yangi versiya o'rnatildi");
                p.edit().putString("version", version).apply();
            }
            show(1, "watch", "Oltin Kuzatuv", String.format(Locale.US, "XAUUSD %.2f · kuzatilmoqda", j.optDouble("price")));
            if (!j.optBoolean("ok")) return;
            long t = j.getLong("time");
            int dir = j.getInt("dir");
            if (dir == p.getInt("dir", 0) && t - p.getLong("time", 0) < 3600) return;  // takrorlamaydi
            show(2, "signal", (dir > 0 ? "🟢 BUY" : "🔴 SELL") + " signali — XAUUSD",
                    "Kirish " + j.getDouble("entry") + " · SL " + j.getDouble("sl") + " · TP " + j.getDouble("tp"));
            p.edit().putInt("dir", dir).putLong("time", t).apply();
        } catch (Exception e) {
            show(1, "watch", "Oltin Kuzatuv", "Internet yoki server bilan aloqa yo'q");
        }
    }

    @Override public int onStartCommand(Intent i, int flags, int id) { return START_STICKY; }

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public void onDestroy() {
        if (timer != null) timer.shutdownNow();
        super.onDestroy();
    }
}
