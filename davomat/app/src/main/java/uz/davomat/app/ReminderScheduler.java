package uz.davomat.app;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONObject;

/** Smena eslatmalari: ilova jadvaldan yuborgan ro'yxat bo'yicha bir martalik signallar. */
public class ReminderScheduler {
    private static final String PREFS = "davomat_reminders";
    private static final String KEY_LIST = "list";
    private static final String KEY_COUNT = "count";
    private static final int BASE = 9000;
    private static final int MAX = 40;

    public static synchronized void saveAndSchedule(Context ctx, String json) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(KEY_LIST, json == null ? "[]" : json).apply();
        schedule(ctx, json);
    }

    public static synchronized void rescheduleSaved(Context ctx) {
        schedule(ctx, ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY_LIST, "[]"));
    }

    private static PendingIntent pi(Context ctx, int i, String title, String text) {
        Intent intent = new Intent(ctx, ReminderReceiver.class);
        if (title != null) {
            intent.putExtra("title", title);
            intent.putExtra("text", text);
            intent.putExtra("id", BASE + i);
        }
        int flags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0);
        return PendingIntent.getBroadcast(ctx, BASE + i, intent, flags);
    }

    private static void schedule(Context ctx, String json) {
        AlarmManager am = (AlarmManager) ctx.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        SharedPreferences prefs = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        int old = prefs.getInt(KEY_COUNT, 0);
        for (int i = 0; i < old; i++) am.cancel(pi(ctx, i, null, null));

        int n = 0;
        long now = System.currentTimeMillis();
        try {
            JSONArray arr = new JSONArray(json == null ? "[]" : json);
            for (int i = 0; i < arr.length() && n < MAX; i++) {
                JSONObject o = arr.optJSONObject(i);
                if (o == null) continue;
                long at = o.optLong("at", 0);
                if (at <= now) continue;
                PendingIntent p = pi(ctx, n, o.optString("title", "Davomat"), o.optString("text", ""));
                if (Build.VERSION.SDK_INT >= 31 && !am.canScheduleExactAlarms()) {
                    am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, p);
                } else if (Build.VERSION.SDK_INT >= 23) {
                    am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, p);
                } else {
                    am.setExact(AlarmManager.RTC_WAKEUP, at, p);
                }
                n++;
            }
        } catch (Exception ignored) { }
        prefs.edit().putInt(KEY_COUNT, n).apply();
    }
}
