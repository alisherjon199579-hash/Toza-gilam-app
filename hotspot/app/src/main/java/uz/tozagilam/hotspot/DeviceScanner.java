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
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

/**
 * Root talab qilmaydigan usul bilan telefon tarqatayotgan hotspotga
 * ulangan qurilmalarni topadi.
 *
 * Telefon bir vaqtning o'zida boshqa Wi-Fi tarmog'iga ham ulangan
 * bo'lishi mumkin (STA) va hotspot uchun ALOHIDA virtual interfeys
 * ishlatishi mumkin (masalan wlan0 = asosiy Wi-Fi, ap0/wlan1 = hotspot).
 * Shu sababli faqat BITTA "eng mos" interfeysni tanlab qo'ymasdan,
 * mos keladigan HAR BIR interfeysni alohida-alohida skanerlaymiz va
 * natijalarni birlashtiramiz.
 *
 * Diagnostika uchun topilgan barcha interfeyslar va ularda ro'y bergan
 * xatolar alohida matn sifatida qaytariladi — shu orqali muammoni
 * aniqlash osonlashadi.
 */
public class DeviceScanner {

    public interface Callback {
        void onResult(List<Device> devices, String summary, String traffic, String debug);
    }

    // Mobil internet (SIM karta) interfeyslarini chetlab o'tish uchun.
    private static final String[] SKIP_PREFIXES = {"rmnet", "ccmni", "pdp", "v4-rmnet", "dummy", "lo", "radio"};

    public void scan(Callback callback) {
        ExecutorService pool = Executors.newCachedThreadPool();
        pool.execute(() -> {
            StringBuilder debug = new StringBuilder();
            List<Device> all = new ArrayList<>();
            List<String> scannedNames = new ArrayList<>();
            long totalRx = 0, totalTx = 0;
            boolean anyTraffic = false;

            try {
                Enumeration<NetworkInterface> ifaces = NetworkInterface.getNetworkInterfaces();
                List<NetworkInterface> candidates = new ArrayList<>();
                while (ifaces != null && ifaces.hasMoreElements()) {
                    NetworkInterface ni = ifaces.nextElement();
                    String name = ni.getName().toLowerCase();
                    boolean skip = false;
                    for (String p : SKIP_PREFIXES) if (name.startsWith(p)) { skip = true; break; }
                    debug.append(ni.getName())
                            .append(skip ? " [o'tkazib yuborildi]" : "")
                            .append("\n");
                    if (skip) continue;
                    if (!ni.isUp() || ni.isLoopback()) { debug.append("  (faol emas)\n"); continue; }
                    boolean hasV4 = false;
                    for (InterfaceAddress ia : ni.getInterfaceAddresses()) {
                        if (ia.getAddress() != null && ia.getAddress().getAddress().length == 4) {
                            hasV4 = true;
                            debug.append("  ip=").append(ia.getAddress().getHostAddress())
                                    .append("/").append(ia.getNetworkPrefixLength()).append("\n");
                        }
                    }
                    if (hasV4) candidates.add(ni);
                }

                for (NetworkInterface ni : candidates) {
                    scannedNames.add(ni.getName());
                    pingSweep(ni, pool);
                    List<Device> found = readArp(ni.getName(), debug);
                    all.addAll(found);
                    long[] rxtx = readTraffic(ni.getName());
                    if (rxtx != null) {
                        totalRx += rxtx[0];
                        totalTx += rxtx[1];
                        anyTraffic = true;
                    }
                }
            } catch (Exception e) {
                debug.append("Umumiy xato: ").append(e).append("\n");
            }

            String traffic = anyTraffic
                    ? "Jami: ↓ " + formatBytes(totalRx) + "  ↑ " + formatBytes(totalTx) + " (barcha interfeyslar, qurilma yoqilganidan beri)"
                    : "";

            String summary = all.isEmpty()
                    ? "Hech kim topilmadi (" + String.join(", ", scannedNames) + ")"
                    : all.size() + " ta qurilma topildi (" + String.join(", ", scannedNames) + ")";

            List<Device> finalAll = all;
            String finalSummary = summary;
            String finalTraffic = traffic;
            String finalDebug = debug.toString();
            callback.onResult(finalAll, finalSummary, finalTraffic, finalDebug);
            pool.shutdown();
        });
    }

    private void pingSweep(NetworkInterface iface, ExecutorService pool) {
        try {
            for (InterfaceAddress ia : iface.getInterfaceAddresses()) {
                InetAddress addr = ia.getAddress();
                if (addr == null || addr.getAddress().length != 4) continue;
                int prefixLen = ia.getNetworkPrefixLength();
                if (prefixLen < 16 || prefixLen > 30) continue;
                byte[] base = addr.getAddress();
                int hostBits = 32 - prefixLen;
                int hostCount = Math.min((1 << hostBits) - 2, 254);
                if (hostCount <= 0) continue;
                int baseInt = ((base[0] & 0xFF) << 24) | ((base[1] & 0xFF) << 16) | ((base[2] & 0xFF) << 8) | (base[3] & 0xFF);
                int network = baseInt & (~0 << hostBits);
                List<Future<?>> futures = new ArrayList<>();
                for (int h = 1; h <= hostCount; h++) {
                    int ipInt = network + h;
                    final byte[] ipBytes = new byte[]{
                            (byte) ((ipInt >> 24) & 0xFF), (byte) ((ipInt >> 16) & 0xFF),
                            (byte) ((ipInt >> 8) & 0xFF), (byte) (ipInt & 0xFF)
                    };
                    futures.add(pool.submit(() -> {
                        try {
                            InetAddress target = InetAddress.getByAddress(ipBytes);
                            target.isReachable(250);
                        } catch (Exception ignored) {
                        }
                    }));
                }
                for (Future<?> f : futures) {
                    try { f.get(300, TimeUnit.MILLISECONDS); } catch (Exception ignored) {}
                }
            }
        } catch (Exception ignored) {
        }
    }

    private List<Device> readArp(String ifaceFilter, StringBuilder debug) {
        Map<String, Device> devices = new LinkedHashMap<>();
        try (BufferedReader br = new BufferedReader(new FileReader("/proc/net/arp"))) {
            String line;
            boolean first = true;
            int lineCount = 0;
            while ((line = br.readLine()) != null) {
                if (first) { first = false; continue; }
                lineCount++;
                String[] cols = line.trim().split("\\s+");
                if (cols.length < 6) continue;
                String ip = cols[0];
                String flags = cols[2];
                String mac = cols[3];
                String dev = cols[5];
                if (!dev.equalsIgnoreCase(ifaceFilter)) continue;
                if (mac == null || mac.equals("00:00:00:00:00:00")) continue;
                if (!flags.equals("0x2")) continue;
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
            debug.append(ifaceFilter).append(": arp jami ").append(lineCount)
                    .append(" qator, ").append(devices.size()).append(" mos topildi\n");
        } catch (Exception e) {
            debug.append(ifaceFilter).append(": /proc/net/arp o'qib bo'lmadi -> ").append(e).append("\n");
        }
        return new ArrayList<>(devices.values());
    }

    private long[] readTraffic(String ifaceName) {
        try (BufferedReader br = new BufferedReader(new FileReader("/proc/net/dev"))) {
            String line;
            while ((line = br.readLine()) != null) {
                if (!line.trim().startsWith(ifaceName + ":")) continue;
                String[] parts = line.trim().split(":")[1].trim().split("\\s+");
                long rx = Long.parseLong(parts[0]);
                long tx = Long.parseLong(parts[8]);
                return new long[]{rx, tx};
            }
        } catch (Exception ignored) {
        }
        return null;
    }

    private String formatBytes(long bytes) {
        double mb = bytes / (1024.0 * 1024.0);
        if (mb < 1024) return String.format("%.1f MB", mb);
        return String.format("%.2f GB", mb / 1024.0);
    }
}
