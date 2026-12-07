package uz.uykassa.app;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.SystemClock;

/** Ilova yopiq bo'lganda ham fonda tekshiruv ishga tushishi uchun takrorlanuvchi signal o'rnatadi. */
final class PushScheduler {
    private PushScheduler() {
    }

    static void schedule(Context ctx) {
        try {
            AlarmManager am = (AlarmManager) ctx.getSystemService(Context.ALARM_SERVICE);
            if (am == null) {
                return;
            }
            Intent i = new Intent(ctx, PushCheckReceiver.class);
            PendingIntent pi = PendingIntent.getBroadcast(ctx, 11, i,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            // Android tizimi oddiy ilovalarga bundan tezroq fon signalini bermaydi (taxminan 15 daqiqa).
            am.setInexactRepeating(AlarmManager.ELAPSED_REALTIME,
                    SystemClock.elapsedRealtime() + AlarmManager.INTERVAL_FIFTEEN_MINUTES,
                    AlarmManager.INTERVAL_FIFTEEN_MINUTES, pi);
        } catch (Exception ignored) {
        }
    }
}
