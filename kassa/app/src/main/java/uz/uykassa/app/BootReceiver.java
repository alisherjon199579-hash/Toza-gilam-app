package uz.uykassa.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Telefon qayta yoqilgach, fonda tekshirish signalini qayta yoqadi. */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        PushScheduler.schedule(context);
    }
}
