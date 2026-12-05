package uz.taomrejasi.app;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import java.util.Calendar;

public class AlarmScheduler {

    // Taom rejasidagi eslatma vaqtlari (soat:daqiqa)
    private static final int[][] TIMES = {
            {7, 30},   // nonushta
            {10, 0},   // obed
            {15, 0}    // ujin
    };
    private static final String[] TIME_LABELS = {"07:30", "10:00", "15:00"};
    private static final int BASE_REQUEST_CODE = 5001;

    public static void scheduleAll(Context ctx){
        AlarmManager am = (AlarmManager) ctx.getSystemService(Context.ALARM_SERVICE);
        if(am == null) return;

        for(int i = 0; i < TIMES.length; i++){
            Intent intent = new Intent(ctx, ReminderReceiver.class);
            intent.putExtra("mealTime", TIME_LABELS[i]);
            intent.putExtra("notifId", 6001 + i);

            int requestCode = BASE_REQUEST_CODE + i;
            PendingIntent pi = PendingIntent.getBroadcast(ctx, requestCode, intent,
                    PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0));

            long triggerAt = nextTrigger(TIMES[i][0], TIMES[i][1]);
            am.setRepeating(AlarmManager.RTC_WAKEUP, triggerAt, AlarmManager.INTERVAL_DAY, pi);
        }
    }

    private static long nextTrigger(int hour, int minute){
        Calendar cal = Calendar.getInstance();
        cal.set(Calendar.HOUR_OF_DAY, hour);
        cal.set(Calendar.MINUTE, minute);
        cal.set(Calendar.SECOND, 0);
        cal.set(Calendar.MILLISECOND, 0);
        if(cal.getTimeInMillis() <= System.currentTimeMillis()){
            cal.add(Calendar.DAY_OF_YEAR, 1);
        }
        return cal.getTimeInMillis();
    }
}
