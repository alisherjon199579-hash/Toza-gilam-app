package uz.taomrejasi.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.Build;

public class NotificationHelper {
    public static final String CHANNEL_ID = "taom_rejasi_channel";

    public static void ensureChannel(Context ctx){
        if(Build.VERSION.SDK_INT >= 26){
            NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
            if(nm != null && nm.getNotificationChannel(CHANNEL_ID) == null){
                NotificationChannel ch = new NotificationChannel(
                        CHANNEL_ID, "Taom rejasi eslatmalari", NotificationManager.IMPORTANCE_HIGH);
                ch.setDescription("Ovqat vaqti va ombordagi tugagan mahsulotlar haqida eslatma");
                nm.createNotificationChannel(ch);
            }
        }
    }

    public static void show(Context ctx, int notificationId, String title, String text){
        ensureChannel(ctx);

        Intent openIntent = new Intent(ctx, MainActivity.class);
        openIntent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent pi = PendingIntent.getActivity(ctx, notificationId, openIntent,
                PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0));

        Notification.Builder builder;
        if(Build.VERSION.SDK_INT >= 26){
            builder = new Notification.Builder(ctx, CHANNEL_ID);
        } else {
            builder = new Notification.Builder(ctx);
        }
        builder.setContentTitle(title)
                .setContentText(text)
                .setStyle(new Notification.BigTextStyle().bigText(text))
                .setSmallIcon(android.R.drawable.ic_popup_reminder)
                .setAutoCancel(true)
                .setContentIntent(pi);

        NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
        if(nm != null){
            nm.notify(notificationId, builder.build());
        }
    }
}
