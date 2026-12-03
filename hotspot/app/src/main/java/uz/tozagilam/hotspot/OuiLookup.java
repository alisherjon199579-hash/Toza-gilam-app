package uz.tozagilam.hotspot;

import java.util.HashMap;
import java.util.Map;

/**
 * MAC manzilning birinchi 3 oktetiga (OUI) qarab eng ko'p tarqalgan
 * ishlab chiqaruvchilarni aniqlashga urinish. To'liq ro'yxat emas —
 * internet aloqasi bo'lmagan holatda ham ishlashi uchun qisqa, qo'lda
 * yozilgan jadval.
 */
public class OuiLookup {

    private static final Map<String, String> TABLE = new HashMap<>();
    static {
        put("Apple", "f0:18:98", "f4:5c:89", "a4:83:e7", "3c:15:c2", "dc:a9:04", "ac:bc:32", "d0:81:7a", "b8:63:4d", "f0:db:e2", "28:6a:ba", "cc:08:e0");
        put("Samsung", "88:32:9b", "c0:bd:d1", "d0:22:be", "ac:5f:3e", "e8:50:8b", "24:4b:03", "5c:0a:5b", "88:36:6c", "9c:02:98");
        put("Xiaomi", "f8:a4:5f", "64:09:80", "78:11:dc", "28:6c:07", "ac:c1:ee", "fc:64:ba", "50:8f:4c", "34:80:b3");
        put("Huawei", "00:e0:fc", "f8:3d:ff", "20:f3:a3", "a4:99:47", "c8:d7:19", "64:3e:8c");
        put("Oppo/realme", "ac:37:43", "6c:4b:90", "b0:ec:71");
        put("Vivo", "f4:4e:05", "0c:96:e6");
        put("OnePlus", "94:65:2d", "40:4e:36");
        put("Google", "3c:5a:b4", "94:eb:2c", "da:a1:19");
        put("Nokia/HMD", "e0:19:1d");
        put("Windows PC (umumiy)", "00:1a:11", "08:00:27");
        put("TP-Link", "50:c7:bf", "ec:08:6b", "f4:f2:6d");
    }

    private static void put(String vendor, String... prefixes) {
        for (String p : prefixes) TABLE.put(p.toLowerCase(), vendor);
    }

    public static String lookup(String mac) {
        if (mac == null || mac.length() < 8) return null;
        String prefix = mac.toLowerCase().substring(0, 8);
        return TABLE.get(prefix);
    }
}
