"""Jonli narxdan M5 shamlar. To'liq kuzatilgan shamlar tashqi manbadagi shamlar o'rniga qo'yiladi."""
import json, os, threading

KEEP = 800  # ~3 kun

class Bars:
    def __init__(self, path=None):
        self.path, self.lock, self.saved = path, threading.Lock(), 0
        try:
            with open(path) as f:
                self.b = {int(k): v for k, v in json.load(f).items()}
        except (OSError, TypeError, ValueError):
            self.b = {}

    def add(self, price, when, now):
        if now - when > 60:  # bozor yopiq: eski narxdan sham yasamaymiz
            return
        t = int(when) // 300 * 300
        with self.lock:
            x = self.b.get(t)
            if x:  # [open, high, low, close, birinchi, oxirgi, eng katta tanaffus]
                x[1], x[2], x[3] = max(x[1], price), min(x[2], price), price
                x[6], x[5] = max(x[6], when - x[5]), max(x[5], when)
            else:
                self.b[t] = [price, price, price, price, when, when, 0]
                for old in sorted(self.b)[:-KEEP]:
                    del self.b[old]
            if self.path and now - self.saved > 60:
                self.saved = now
                with open(self.path + '.tmp', 'w') as f:
                    json.dump(self.b, f)
                os.replace(self.path + '.tmp', self.path)

    def apply(self, candles, now):
        """Yangi ro'yxat qaytaradi; bo'shlig'i bor shamlarga tegilmaydi."""
        if not candles:
            return candles
        with self.lock:
            full = {t: {'time': t, 'open': x[0], 'high': x[1], 'low': x[2], 'close': x[3]}
                    for t, x in self.b.items()
                    if x[4] - t <= 20 and x[6] <= 20 and (t + 300 - x[5] <= 20 or now < t + 300)}
        out = [full.get(c['time'], c) for c in candles]
        out += [full[t] for t in sorted(full) if t > candles[-1]['time']]
        return out
