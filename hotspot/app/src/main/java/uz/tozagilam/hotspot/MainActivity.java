package uz.tozagilam.hotspot;

import android.app.Activity;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.widget.ListView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;

public class MainActivity extends Activity {

    private static final long REFRESH_MS = 6000;

    private TextView subtitle;
    private TextView trafficView;
    private TextView empty;
    private ListView listView;
    private DeviceAdapter adapter;
    private final DeviceScanner scanner = new DeviceScanner();
    private final Handler handler = new Handler(Looper.getMainLooper());
    private boolean scanning = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        subtitle = findViewById(R.id.subtitle);
        trafficView = findViewById(R.id.traffic);
        empty = findViewById(R.id.empty);
        listView = findViewById(R.id.list);

        adapter = new DeviceAdapter(this, new ArrayList<>());
        listView.setAdapter(adapter);
    }

    @Override
    protected void onResume() {
        super.onResume();
        handler.post(refreshLoop);
    }

    @Override
    protected void onPause() {
        super.onPause();
        handler.removeCallbacks(refreshLoop);
    }

    private final Runnable refreshLoop = new Runnable() {
        @Override
        public void run() {
            if (!scanning) {
                scanning = true;
                subtitle.setText("Qidirilmoqda...");
                scanner.scan((devices, ifaceName, trafficSummary, error) -> handler.post(() -> {
                    scanning = false;
                    onScanResult(devices, ifaceName, trafficSummary, error);
                }));
            }
            handler.postDelayed(this, REFRESH_MS);
        }
    };

    private void onScanResult(List<Device> devices, String ifaceName, String trafficSummary, String error) {
        adapter.update(devices);

        if (error != null) {
            subtitle.setText(error);
        } else if (devices.isEmpty()) {
            subtitle.setText("Hotspot (" + ifaceName + ") orqali hech kim topilmadi.");
        } else {
            subtitle.setText(devices.size() + " ta qurilma ulangan (" + ifaceName + ")");
        }

        trafficView.setText(trafficSummary == null ? "" : trafficSummary);
        empty.setVisibility(devices.isEmpty() ? android.view.View.VISIBLE : android.view.View.GONE);
        listView.setVisibility(devices.isEmpty() ? android.view.View.GONE : android.view.View.VISIBLE);
    }
}
