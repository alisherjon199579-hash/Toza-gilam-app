package uz.tozagilam.hotspot;

import android.content.Context;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.BaseAdapter;
import android.widget.TextView;

import java.util.List;

public class DeviceAdapter extends BaseAdapter {

    private final Context context;
    private List<Device> items;

    public DeviceAdapter(Context context, List<Device> items) {
        this.context = context;
        this.items = items;
    }

    public void update(List<Device> newItems) {
        this.items = newItems;
        notifyDataSetChanged();
    }

    @Override
    public int getCount() { return items.size(); }

    @Override
    public Object getItem(int position) { return items.get(position); }

    @Override
    public long getItemId(int position) { return position; }

    @Override
    public View getView(int position, View convertView, ViewGroup parent) {
        View v = convertView;
        if (v == null) {
            v = LayoutInflater.from(context).inflate(R.layout.row_device, parent, false);
        }
        Device d = items.get(position);
        ((TextView) v.findViewById(R.id.name)).setText(d.displayName());
        ((TextView) v.findViewById(R.id.ip)).setText(d.ip);
        ((TextView) v.findViewById(R.id.mac)).setText(d.mac);
        TextView vendorView = v.findViewById(R.id.vendor);
        if (d.vendor != null) {
            vendorView.setText(d.vendor);
            vendorView.setVisibility(View.VISIBLE);
        } else {
            vendorView.setVisibility(View.GONE);
        }
        return v;
    }
}
