package uz.tozagilam.mijoz;

import com.google.firebase.messaging.FirebaseMessagingService;
import com.google.firebase.messaging.RemoteMessage;

import java.util.Map;

/** Server yuborgan zudlik bilan keladigan bildirishnomalar (FCM, faqat data xabarlar). */
public class PushService extends FirebaseMessagingService {
    @Override
    public void onNewToken(String token) {
        NewsJob.saveFcm(this, token);
    }

    @Override
    public void onMessageReceived(RemoteMessage m) {
        final Map<String, String> d = m.getData();
        final String title = d.get("title"), text = d.get("text");
        if ((title == null || title.isEmpty()) && (text == null || text.isEmpty())) return;
        long nid = 0, pid = 0;
        int bonus = 0;
        try {
            nid = Long.parseLong(d.get("nid"));
        } catch (Exception ignored) {
        }
        try {
            pid = Long.parseLong(d.get("pid"));
        } catch (Exception ignored) {
        }
        try {
            bonus = Integer.parseInt(d.get("bonus"));
        } catch (Exception ignored) {
        }
        android.graphics.Bitmap pic = null;
        if (pid > 0) pic = NewsJob.pic(pid);  // tayyor gilam rasmi (yangiliklar belgisiga tegmaydi)
        else if (nid > 0 && "1".equals(d.get("img"))) pic = NewsJob.pic(nid);
        int id = nid > 0 ? 100 + (int) (nid % 100000) : 3000 + (int) (System.currentTimeMillis() % 1000);
        NewsJob.pushed(this, nid, bonus);
        String open = d.get("open");  // bildirishnomani bosganda qaysi bo'lim ochilsin (orders, services)
        NewsJob.notify(this, id, title, text, pic, open == null ? "" : open);
    }
}
