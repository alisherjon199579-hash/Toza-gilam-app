package uz.tozagilam.hotspot;

public class Device {
    public String ip;
    public String mac;
    public String hostname;
    public String vendor;
    public long firstSeenAt;
    public long lastSeenAt;

    public Device(String ip, String mac) {
        this.ip = ip;
        this.mac = mac;
        this.firstSeenAt = System.currentTimeMillis();
        this.lastSeenAt = this.firstSeenAt;
    }

    public String displayName() {
        if (hostname != null && !hostname.isEmpty() && !hostname.equals(ip)) {
            return hostname;
        }
        if (vendor != null && !vendor.isEmpty()) {
            return vendor + " qurilmasi";
        }
        return "Noma'lum qurilma";
    }
}
