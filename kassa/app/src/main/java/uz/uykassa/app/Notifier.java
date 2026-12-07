package uz.uykassa.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.webkit.JavascriptInterface;

/** Ilova ichidagi sahifa bilan telefon bildirishnomasi o'rtasidagi ko'prik. */
final class Notifier {
    private static final String CHANNEL = "uykassa_v1";

    static final class Bridge {
        private final Context app;

        Bridge(Context c) {
            app = c.getApplicationContext();
        }

        @JavascriptInterface
        public void notify(String title, String body, String tag) {
            show(app, title, body, tag);
        }
    }

    private static String lastKey = "";
    private static long lastAt;

    static synchronized void show(Context ctx, String title, String body, String tag) {
        // Bitta xabar ikki yo'ldan (ekran ochiq va fon tekshiruvi) kelishi mumkin: takrorini o'tkazib yuboramiz
        String key = title + "|" + body;
        long nowMs = System.currentTimeMillis();
        if (key.equals(lastKey) && nowMs - lastAt < 20_000) {
            return;
        }
        lastKey = key;
        lastAt = nowMs;
        NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) {
            return;
        }
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel(CHANNEL, "Uy kassasi xabarlari", NotificationManager.IMPORTANCE_HIGH);
            ch.setLockscreenVisibility(Notification.VISIBILITY_PUBLIC);
            nm.createNotificationChannel(ch);
            b = new Notification.Builder(ctx, CHANNEL);
        } else {
            b = new Notification.Builder(ctx).setPriority(Notification.PRIORITY_HIGH);
        }
        PendingIntent open = PendingIntent.getActivity(ctx, 3, new Intent(ctx, MainActivity.class),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        b.setSmallIcon(R.drawable.ic_stat)
                .setContentTitle(title == null || title.isEmpty() ? "Uy kassasi" : title)
                .setContentText(body)
                .setStyle(new Notification.BigTextStyle().bigText(body))
                .setContentIntent(open)
                .setAutoCancel(true);
        int id = 200 + (tag == null || tag.isEmpty() ? (int) (System.currentTimeMillis() % 100000) : (tag.hashCode() & 0xffff));
        try {
            nm.notify(id, b.build());
        } catch (Exception ignored) {
        }
    }

    private Notifier() {
    }
}
