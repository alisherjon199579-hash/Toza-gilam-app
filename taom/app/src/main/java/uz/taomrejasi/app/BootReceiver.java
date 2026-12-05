package uz.taomrejasi.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Telefon qayta yoqilganda eslatmalarni qaytadan rejalashtirib qo'yadi. */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent intent){
        if(Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction())){
            AlarmScheduler.scheduleAll(ctx);
        }
    }
}
