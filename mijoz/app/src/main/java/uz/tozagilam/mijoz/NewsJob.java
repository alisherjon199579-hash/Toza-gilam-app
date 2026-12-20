package uz.tozagilam.mijoz;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.Build;
import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * Ilova yopiq bo'lsa ham taxminan har 30 daqiqada serverdan yangilik, bonus va yangi versiyani
 * tekshirib, bildirishnoma ko'rsatadi.
 */
public class NewsJob extends JobService {
    private static final String[] HOSTS = {"https://162-250-122-181.sslip.io", "https://api.toza-gilam.uz"};
    private static final int JOB_ID = 7;
    private static final String CHANNEL = "news";

    static void schedule(Context c) {
        JobScheduler js = (JobScheduler) c.getSystemService(Context.JOB_SCHEDULER_SERVICE);
        for (JobInfo j : js.getAllPendingJobs()) {
            if (j.getId() == JOB_ID) return;
        }
        js.schedule(new JobInfo.Builder(JOB_ID, new ComponentName(c, NewsJob.class))
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setPeriodic(30 * 60 * 1000L)
                .setPersisted(true)
                .build());
    }

    private static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences("news", Context.MODE_PRIVATE);
    }

    static void saveTok(Context c, String tok) {
        prefs(c).edit().putString("tok", tok == null ? "" : tok).apply();
    }

    static void save(Context c, String phone, String device, String lang, int bonus, String lastNews) {
        long last = 0;
        try {
            last = Long.parseLong(lastNews);
        } catch (Exception ignored) {
        }
        prefs(c).edit().putString("phone", phone).putString("device", device).putString("lang", lang)
                .putInt("bonus", bonus).putLong("last", last).apply();
    }

    @Override
    public boolean onStartJob(final JobParameters params) {
        new Thread(() -> {
            try {
                checkNews();
            } catch (Exception ignored) {
            }
            try {
                checkVersion();
            } catch (Exception ignored) {
            }
            jobFinished(params, false);
        }).start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters params) {
        return false;
    }

    private void checkVersion() {
        if (BuildConfig.PLAY) return;
        int v = Updater.fetch();
        if (v <= BuildConfig.VERSION_CODE || v == prefs(this).getInt("ver", 0)) return;
        String lang = prefs(this).getString("lang", "uz");
        show(1, pick(lang, "Yangi versiya chiqdi", "Янги версия чиқди", "Вышла новая версия", "New version available"),
                pick(lang, "Ilovani ochib, «Yangilash»ni bosing.", "Иловани очиб, «Янгилаш»ни босинг.",
                        "Откройте приложение и нажмите «Обновить».", "Open the app and tap Update."));
        prefs(this).edit().putInt("ver", v).apply();
    }

    private void checkNews() throws Exception {
        SharedPreferences p = prefs(this);
        String phone = p.getString("phone", "");
        JSONObject body = new JSONObject().put("bg", true).put("phone", phone).put("device", p.getString("device", "")).put("tok", p.getString("tok", "")).put("lang", p.getString("lang", "uz")).put("fcm", p.getString("fcm", ""));
        JSONObject r = post("hello", body.toString());
        if (r == null || !r.optBoolean("ok")) return;
        String lang = p.getString("lang", "uz");
        SharedPreferences.Editor e = p.edit();

        JSONArray list = r.optJSONArray("news");
        long last = p.getLong("last", -1);
        long max = Math.max(last, 0);
        if (list != null) {
            int shown = 0;
            for (int i = 0; i < list.length(); i++) {
                JSONObject n = list.getJSONObject(i);
                long id = n.getLong("id");
                max = Math.max(max, id);
                // birinchi tekshiruvda eski xabarlar ko'rsatilmaydi
                if (last >= 0 && id > last && shown < 3) {
                    show(100 + (int) (id % 100000), n.optString("title"), n.optString("text"), n.optBoolean("img") ? picture(id) : null);
                    shown++;
                }
            }
        }
        e.putLong("last", max);

        if (!phone.isEmpty()) {
            int bonus = r.optInt("bonus"), old = p.getInt("bonus", bonus);
            if (bonus > old) {
                String sum = String.format(java.util.Locale.US, "%,d", bonus).replace(',', ' ');
                show(2, pick(lang, "Sizga bonus qo'shildi!", "Сизга бонус қўшилди!", "Вам начислен бонус!", "You got a bonus!"),
                        pick(lang, "Bonusingiz: " + sum + " so'm", "Бонусингиз: " + sum + " сўм",
                                "Ваш бонус: " + sum + " сум", "Your bonus: " + sum + " UZS"));
            }
            e.putInt("bonus", bonus);
        }
        e.apply();
    }

    /** Reklama rasmi; olinmasa bildirishnoma rasmsiz chiqadi. */
    private static Bitmap picture(long id) {
        try {
            JSONObject r = post("img", new JSONObject().put("id", id).toString());
            String s = r == null ? "" : r.optString("img");
            byte[] b = Base64.decode(s.substring(s.indexOf(',') + 1), Base64.DEFAULT);
            return BitmapFactory.decodeByteArray(b, 0, b.length);
        } catch (Exception e) {
            return null;
        }
    }

    private static String pick(String lang, String uz, String uzc, String ru, String en) {
        if ("ru".equals(lang)) return ru;
        if ("en".equals(lang)) return en;
        return "uzc".equals(lang) ? uzc : uz;
    }

    private static JSONObject post(String path, String body) throws Exception {
        Exception last = null;
        for (String h : HOSTS) {
            try {
                return post1(h + "/api/public/" + path, body);
            } catch (java.io.IOException e) {
                last = e;  // keyingi manzilni sinaymiz
            }
        }
        throw last;
    }

    private static JSONObject post1(String url, String body) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        try {
            c.setConnectTimeout(15_000);
            c.setReadTimeout(15_000);
            c.setRequestMethod("POST");
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "text/plain");
            try (OutputStream out = c.getOutputStream()) {
                out.write(body.getBytes("UTF-8"));
            }
            if (c.getResponseCode() != 200) return null;
            ByteArrayOutputStream buf = new ByteArrayOutputStream();
            try (InputStream in = c.getInputStream()) {
                byte[] b = new byte[8192];
                int n;
                while ((n = in.read(b)) > 0 && buf.size() < 2_000_000) buf.write(b, 0, n);
            }
            return new JSONObject(buf.toString("UTF-8"));
        } finally {
            c.disconnect();
        }
    }

    private void show(int id, String title, String text) {
        notify(this, id, title, text, null);
    }

    private void show(int id, String title, String text, Bitmap pic) {
        notify(this, id, title, text, pic);
    }

    static void saveFcm(Context c, String t) {
        prefs(c).edit().putString("fcm", t == null ? "" : t).apply();
    }

    static String fcm(Context c) {
        return prefs(c).getString("fcm", "");
    }

    /** Push orqali kelgan xabar: keyingi so'rovda takror chiqmasligi uchun "oxirgi" belgisini yangilaydi. */
    static void pushed(Context c, long nid, int bonus) {
        SharedPreferences p = prefs(c);
        SharedPreferences.Editor e = p.edit();
        if (nid > p.getLong("last", -1)) e.putLong("last", nid);
        if (bonus > 0) e.putInt("bonus", bonus);
        e.apply();
    }

    static Bitmap pic(long id) {
        return picture(id);
    }

    @SuppressWarnings("deprecation")
    static void notify(Context c, int id, String title, String text, Bitmap pic) {
        notify(c, id, title, text, pic, "");
    }

    @SuppressWarnings("deprecation")
    static void notify(Context c, int id, String title, String text, Bitmap pic, String open) {
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(new NotificationChannel(CHANNEL, "Yangiliklar", NotificationManager.IMPORTANCE_HIGH));
            b = new Notification.Builder(c, CHANNEL);
        } else {
            b = new Notification.Builder(c).setDefaults(Notification.DEFAULT_ALL).setPriority(Notification.PRIORITY_HIGH);
        }
        int flags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0);
        PendingIntent openPi = PendingIntent.getActivity(c, id,
                new Intent(c, MainActivity.class).putExtra("open", open == null ? "" : open)
                        .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP), flags);
        if (title == null || title.isEmpty()) title = "Toza Gilam";
        if (text == null) text = "";
        Notification.Style style = pic == null ? new Notification.BigTextStyle().bigText(text)
                : new Notification.BigPictureStyle().bigPicture(pic).setSummaryText(text);
        if (pic != null) b.setLargeIcon(pic);
        nm.notify(id, b.setSmallIcon(R.drawable.ic_notif)
                .setColor(0xFFC4141B)
                .setContentTitle(title)
                .setContentText(text)
                .setStyle(style)
                .setContentIntent(openPi)
                .setAutoCancel(true)
                .build());
    }
}
