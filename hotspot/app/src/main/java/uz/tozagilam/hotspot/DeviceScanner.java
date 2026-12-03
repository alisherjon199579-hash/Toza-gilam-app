package uz.tozagilam.hotspot;

import java.io.BufferedReader;
import java.io.FileReader;
import java.net.InetAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.util.ArrayList;
import java.util.Enumeration;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/**
 * Root talab qilmaydigan usul bilan telefon tarqatayotgan hotspotga
 * ulangan qurilmalarni topadi:
 *  1) o'z IP/subnet'ini aniqlaydi (odatda wlan0/ap0/swlan0 interfeysi);
 *  2) o'sha subnetdagi manzillarga qisqa "ping" yuboradi — bu ARP keshini
 *     yangilaydi (har bir javob L2 darajasida ARP so'rov-javobini keltirib
 *     chiqaradi);
 *  3) /proc/net/arp faylini o'qib, shu interfeysga tegishli, haqiqiy MAC
 *     manzili bor qatorlarni o'qiydi.
 *
 * Bu usul ko'pchilik "kim mening WiFi-imga ulangan" ilovalarida
 * ishlatiladi. Root bo'lmagani uchun har bir qurilmaning qancha trafik
 * ishlatganini ALOHIDA ko'rsatib bo'lmaydi — faqat hotspot interfeysi
 * orqali o'tgan UMUMIY trafik (/proc/net/dev dan) ko'rsatiladi.
 */
public class DeviceScanner {

    public interface Callback {
        void onResult(List<Device> devices, String ifaceName, String trafficSummary, String error);
    }

    private static final String[] IFACE_PREFIXES = {"wlan", "ap", "swlan", "softap"};

    public void scan(Callback callback) {
        ExecutorService pool = Executors.newCachedThreadPool();
        pool.execute(() -> {
            String error = null;
            List<Device> result = new ArrayList<>();
            String ifaceName = null;
            String traffic = "";
            try {
                NetworkInterface hotspotIface = findHotspotInterface();
                if (hotspotIface != null) {
                    ifaceName = hotspotIface.getName();
                    pingSweep(hotspotIface, pool);
                    result = readArp(ifaceName);
                    traffic = readTraffic(ifaceName);
                } else {
                    error = "Hotspot interfeysi topilmadi. Hotspot yoqilganiga ishonch hosil qiling.";
                }
            } catch (Exception e) {
                error = "Xatolik: " + e.getMessage();
            }
            List<Device> finalResult = result;
            String finalIface = ifaceName;
            String finalTraffic = traffic;
            String finalError = error;
            callback.onResult(finalResult, finalIface, finalTraffic, finalError);
            pool.shutdown();
        });
    }

    private NetworkInterface findHotspotInterface() throws Exception {
        Enumeration<NetworkInterface> ifaces = NetworkInterface.getNetworkInterfaces();
        NetworkInterface best = null;
        while (ifaces != null && ifaces.hasMoreElements()) {
            NetworkInterface ni = ifaces.nextElement();
            if (!ni.isUp() || ni.isLoopback()) continue;
            String name = ni.getName().toLowerCase();
            boolean matches = false;
            for (String prefix : IFACE_PREFIXES) {
                if (name.startsWith(prefix)) { matches = true; break; }
            }
            if (!matches) continue;
            for (InterfaceAddress ia : ni.getInterfaceAddresses()) {
                InetAddress addr = ia.getAddress();
                if (addr != null && addr.getAddress().length == 4 && !addr.isLoopbackAddress()) {
                    best = ni;
                }
            }
        }
        return best;
    }

    private void pingSweep(NetworkInterface iface, ExecutorService pool) {
        try {
            for (InterfaceAddress ia : iface.getInterfaceAddresses()) {
                InetAddress addr = ia.getAddress();
                if (addr == null || addr.getAddress().length != 4) continue;
                int prefixLen = ia.getNetworkPrefixLength();
                if (prefixLen < 16) continue; // juda katta subnet bo'lsa, tarab o'tirmaymiz
                byte[] base = addr.getAddress();
                int hostBits = 32 - prefixLen;
                int hostCount = Math.min((1 << hostBits) - 2, 254);
                int baseInt = ((base[0] & 0xFF) << 24) | ((base[1] & 0xFF) << 16) | ((base[2] & 0xFF) << 8) | (base[3] & 0xFF);
                int network = baseInt & (hostBits == 32 ? 0 : (~0 << hostBits));
                List<Runnable> tasks = new ArrayList<>();
                for (int h = 1; h <= hostCount; h++) {
                    int ipInt = network + h;
                    final byte[] ipBytes = new byte[]{
                            (byte) ((ipInt >> 24) & 0xFF), (byte) ((ipInt >> 16) & 0xFF),
                            (byte) ((ipInt >> 8) & 0xFF), (byte) (ipInt & 0xFF)
                    };
                    tasks.add(() -> {
                        try {
                            InetAddress target = InetAddress.getByAddress(ipBytes);
                            target.isReachable(250);
                        } catch (Exception ignored) {
                        }
                    });
                }
                List<java.util.concurrent.Future<?>> futures = new ArrayList<>();
                for (Runnable t : tasks) futures.add(pool.submit(t));
                for (java.util.concurrent.Future<?> f : futures) {
                    try { f.get(300, TimeUnit.MILLISECONDS); } catch (Exception ignored) {}
                }
            }
        } catch (Exception ignored) {
        }
    }

    private List<Device> readArp(String ifaceFilter) {
        Map<String, Device> devices = new LinkedHashMap<>();
        try (BufferedReader br = new BufferedReader(new FileReader("/proc/net/arp"))) {
            String line;
            boolean first = true;
            while ((line = br.readLine()) != null) {
                if (first) { first = false; continue; }
                String[] cols = line.trim().split("\\s+");
                if (cols.length < 6) continue;
                String ip = cols[0];
                String flags = cols[2];
                String mac = cols[3];
                String dev = cols[5];
                if (ifaceFilter != null && !dev.equalsIgnoreCase(ifaceFilter)) continue;
                if (mac == null || mac.equals("00:00:00:00:00:00")) continue;
                if (!flags.equals("0x2")) continue; // faqat tasdiqlangan yozuvlar
                Device d = new Device(ip, mac);
                d.vendor = OuiLookup.lookup(mac);
                try {
                    InetAddress addr = InetAddress.getByName(ip);
                    String hn = addr.getCanonicalHostName();
                    if (hn != null && !hn.equals(ip)) d.hostname = hn;
                } catch (Exception ignored) {
                }
                devices.put(mac, d);
            }
        } catch (Exception ignored) {
        }
        return new ArrayList<>(devices.values());
    }

    private String readTraffic(String ifaceName) {
        try (BufferedReader br = new BufferedReader(new FileReader("/proc/net/dev"))) {
            String line;
            while ((line = br.readLine()) != null) {
                if (!line.trim().startsWith(ifaceName + ":")) continue;
                String[] parts = line.trim().split(":")[1].trim().split("\\s+");
                long rx = Long.parseLong(parts[0]);
                long tx = Long.parseLong(parts[8]);
                return "Jami: ↓ " + formatBytes(rx) + "  ↑ " + formatBytes(tx) + " (qurilma yoqilganidan beri)";
            }
        } catch (Exception ignored) {
        }
        return "";
    }

    private String formatBytes(long bytes) {
        double mb = bytes / (1024.0 * 1024.0);
        if (mb < 1024) return String.format("%.1f MB", mb);
        return String.format("%.2f GB", mb / 1024.0);
    }
}
