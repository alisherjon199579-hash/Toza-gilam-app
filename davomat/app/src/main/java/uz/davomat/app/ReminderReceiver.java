package uz.davomat.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

public class ReminderReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent intent) {
        String title = intent.getStringExtra("title");
        String text = intent.getStringExtra("text");
        if (title == null) return;
        NotificationHelper.show(ctx, intent.getIntExtra("id", 9000), title, text == null ? "" : text);
    }
}
