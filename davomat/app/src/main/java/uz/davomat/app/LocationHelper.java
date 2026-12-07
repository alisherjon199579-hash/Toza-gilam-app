package uz.davomat.app;

import android.annotation.SuppressLint;
import android.content.Context;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;

import org.json.JSONObject;

/** GPS va tarmoq orqali bir martalik aniq joylashuv. Soxta GPS dasturini ham aniqlaydi. */
public class LocationHelper {

    public interface Callback { void done(String json); }

    private static final long TIMEOUT_MS = 20000;
    private static final float GOOD_ACCURACY_M = 50f;

    @SuppressLint("MissingPermission")
    public static void request(Context ctx, final Callback cb) {
        final LocationManager lm = (LocationManager) ctx.getSystemService(Context.LOCATION_SERVICE);
        if (lm == null) { cb.done(err("topilmadi")); return; }
        boolean gps = lm.isProviderEnabled(LocationManager.GPS_PROVIDER);
        boolean net = lm.isProviderEnabled(LocationManager.NETWORK_PROVIDER);
        if (!gps && !net) { cb.done(err("gps_ochiq_emas")); return; }

        final Handler h = new Handler(Looper.getMainLooper());
        final Location[] best = new Location[1];
        final boolean[] finished = new boolean[1];

        final LocationListener[] holder = new LocationListener[1];
        final Runnable finish = () -> {
            if (finished[0]) return;
            finished[0] = true;
            try { lm.removeUpdates(holder[0]); } catch (Exception ignored) { }
            Location l = best[0];
            if (l == null) {
                Location last = freshest(lm);
                if (last != null && System.currentTimeMillis() - last.getTime() < 5 * 60 * 1000) l = last;
            }
            cb.done(l == null ? err("topilmadi") : toJson(l));
        };

        holder[0] = new LocationListener() {
            @Override public void onLocationChanged(Location l) {
                if (l == null || finished[0]) return;
                if (best[0] == null || l.getAccuracy() < best[0].getAccuracy()) best[0] = l;
                if (l.getAccuracy() <= GOOD_ACCURACY_M) finish.run();
            }
            @Override public void onStatusChanged(String p, int s, Bundle b) { }
            @Override public void onProviderEnabled(String p) { }
            @Override public void onProviderDisabled(String p) { }
        };

        try {
            if (gps) lm.requestLocationUpdates(LocationManager.GPS_PROVIDER, 0, 0, holder[0], Looper.getMainLooper());
            if (net) lm.requestLocationUpdates(LocationManager.NETWORK_PROVIDER, 0, 0, holder[0], Looper.getMainLooper());
        } catch (SecurityException e) {
            cb.done(err("ruxsat"));
            return;
        } catch (Exception e) {
            // provayder ishlamasa - oxirgi ma'lum joy bilan yakunlaymiz
        }
        h.postDelayed(finish, TIMEOUT_MS);
    }

    @SuppressLint("MissingPermission")
    private static Location freshest(LocationManager lm) {
        Location best = null;
        for (String p : new String[]{LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER}) {
            try {
                Location l = lm.getLastKnownLocation(p);
                if (l != null && (best == null || l.getTime() > best.getTime())) best = l;
            } catch (Exception ignored) { }
        }
        return best;
    }

    @SuppressWarnings("deprecation")
    private static boolean isMock(Location l) {
        if (Build.VERSION.SDK_INT >= 31) return l.isMock();
        if (Build.VERSION.SDK_INT >= 18) return l.isFromMockProvider();
        return false;
    }

    private static String toJson(Location l) {
        try {
            JSONObject o = new JSONObject();
            o.put("lat", l.getLatitude());
            o.put("lng", l.getLongitude());
            o.put("accuracy", l.getAccuracy());
            o.put("mock", isMock(l));
            return o.toString();
        } catch (Exception e) {
            return err("topilmadi");
        }
    }

    private static String err(String code) { return "{\"error\":\"" + code + "\"}"; }
}
