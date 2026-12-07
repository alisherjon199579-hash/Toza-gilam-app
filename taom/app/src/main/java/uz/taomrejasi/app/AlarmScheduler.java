package uz.taomrejasi.app;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Calendar;
import java.util.HashSet;
import java.util.Iterator;
import java.util.List;
import java.util.Set;

/**
 * Har bir taom foydalanuvchi o'zi tanlagan vaqtda eslatma oladi - uchta qotib qolgan vaqt emas,
 * balki rejada ishlatilgan har qanday vaqt uchun alohida, har kuni takrorlanuvchi signal qo'yiladi.
 * Reja o'zgarsa (taom qo'shilsa/o'chirilsa/vaqti almashtirilsa), signallar shu zahoti qayta hisoblanadi.
 */
public class AlarmScheduler {

    private static final String PREFS = "taomrejasi_alarms";
    private static final String KEY_SCHEDULED = "scheduled_times"; // vergul bilan ajratilgan "HH:mm" ro'yxati
    private static final int BASE_REQUEST_CODE = 5001;

    public static void scheduleAll(Context ctx){
        AlarmManager am = (AlarmManager) ctx.getSystemService(Context.ALARM_SERVICE);
        if(am == null) return;

        Set<String> times = collectDistinctTimes(ctx);

        SharedPreferences prefs = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        Set<String> previouslyScheduled = splitCsv(prefs.getString(KEY_SCHEDULED, ""));

        // Endi kerak bo'lmagan (rejadan o'chirilgan yoki vaqti almashtirilgan) eslatmalarni bekor qilamiz
        for(String t : previouslyScheduled){
            if(!times.contains(t)){
                cancelOne(ctx, am, t);
            }
        }

        // Rejadagi har bir vaqt uchun kunlik takrorlanuvchi signal o'rnatamiz (qayta o'rnatish xavfsiz)
        for(String t : times){
            scheduleOne(ctx, am, t);
        }

        prefs.edit().putString(KEY_SCHEDULED, joinCsv(times)).apply();
    }

    private static void scheduleOne(Context ctx, AlarmManager am, String time){
        int[] hm = parseTime(time);
        if(hm == null) return;

        Intent intent = new Intent(ctx, ReminderReceiver.class);
        intent.putExtra("mealTime", time);
        intent.putExtra("notifId", 6000 + Math.abs(time.hashCode() % 1000));

        int requestCode = BASE_REQUEST_CODE + Math.abs(time.hashCode() % 100000);
        PendingIntent pi = PendingIntent.getBroadcast(ctx, requestCode, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0));

        long triggerAt = nextTrigger(hm[0], hm[1]);
        am.setRepeating(AlarmManager.RTC_WAKEUP, triggerAt, AlarmManager.INTERVAL_DAY, pi);
    }

    private static void cancelOne(Context ctx, AlarmManager am, String time){
        Intent intent = new Intent(ctx, ReminderReceiver.class);
        int requestCode = BASE_REQUEST_CODE + Math.abs(time.hashCode() % 100000);
        PendingIntent pi = PendingIntent.getBroadcast(ctx, requestCode, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0));
        am.cancel(pi);
        pi.cancel();
    }

    private static Set<String> collectDistinctTimes(Context ctx){
        Set<String> times = new HashSet<>();
        String planJson = DataStore.getPlan(ctx);
        if(planJson != null){
            try{
                JSONObject planObj = new JSONObject(planJson);
                Iterator<String> keys = planObj.keys();
                while(keys.hasNext()){
                    String day = keys.next();
                    JSONArray arr = planObj.optJSONArray(day);
                    if(arr == null) continue;
                    for(int i = 0; i < arr.length(); i++){
                        JSONObject m = arr.optJSONObject(i);
                        if(m == null) continue;
                        String t = m.optString("time", null);
                        if(t != null && parseTime(t) != null){
                            times.add(t);
                        }
                    }
                }
            }catch(Exception ignored){}
        }
        return times;
    }

    private static int[] parseTime(String t){
        if(t == null) return null;
        String[] parts = t.split(":");
        if(parts.length != 2) return null;
        try{
            int h = Integer.parseInt(parts[0].trim());
            int m = Integer.parseInt(parts[1].trim());
            if(h < 0 || h > 23 || m < 0 || m > 59) return null;
            return new int[]{h, m};
        }catch(NumberFormatException e){
            return null;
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

    private static Set<String> splitCsv(String s){
        Set<String> out = new HashSet<>();
        if(s == null || s.isEmpty()) return out;
        for(String p : s.split(",")){
            if(!p.trim().isEmpty()) out.add(p.trim());
        }
        return out;
    }

    private static String joinCsv(Set<String> items){
        List<String> list = new ArrayList<>(items);
        StringBuilder sb = new StringBuilder();
        for(int i = 0; i < list.size(); i++){
            if(i > 0) sb.append(",");
            sb.append(list.get(i));
        }
        return sb.toString();
    }
}
