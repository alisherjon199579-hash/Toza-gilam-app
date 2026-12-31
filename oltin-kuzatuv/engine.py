"""Signal mantig'i: darajalar, trend chiziqlari, signal va tarixda sinov. Tarmoqsiz, sof funksiyalar."""
import bisect

def agg(c, minutes):
    s, out = minutes * 60, []
    for x in c:
        t = x['time'] // s * s
        if out and out[-1]['time'] == t:
            l = out[-1]
            l['high'], l['low'], l['close'] = max(l['high'], x['high']), min(l['low'], x['low']), x['close']
        else:
            out.append(dict(x, time=t))
    return out

def closed(c, minutes, now):
    n = len(c)
    while n and c[n - 1]['time'] + minutes * 60 > now:
        n -= 1
    return c[:n]

def ema(c, n=50):
    e = c[0]['close']
    for x in c:
        e += (x['close'] - e) * 2 / (n + 1)
    return e

def atr(c, n=14):
    s = c[-n - 1:]
    tr = [max(b['high'] - b['low'], abs(b['high'] - a['close']), abs(b['low'] - a['close'])) for a, b in zip(s, s[1:])]
    return sum(tr) / len(tr) if tr else 0.0

def pivots(c, w=3):
    hi, lo = [], []
    for i in range(w, len(c) - w):
        s = c[i - w:i + w + 1]
        if c[i]['high'] == max(x['high'] for x in s):
            hi.append((i, c[i]['high']))
        if c[i]['low'] == min(x['low'] for x in s):
            lo.append((i, c[i]['low']))
    return hi, lo

def zones(c, price=None):
    """Narxga eng yaqin 3 tadan qarshilik va tayanch. Kamida 2 marta tegilgan daraja ustun."""
    price = c[-1]['close'] if price is None else price
    hi, lo = pivots(c)
    tol, groups = atr(c) * 0.6, []
    for v in sorted(v for _, v in hi + lo):
        if groups and v - sum(groups[-1]) / len(groups[-1]) <= tol:
            groups[-1].append(v)
        else:
            groups.append([v])
    z = [(sum(g) / len(g), len(g)) for g in groups]
    def pick(side):
        strong = [x for x in side if x[1] >= 2] or side
        return [{'v': round(v, 2), 'n': n} for v, n in sorted(strong, key=lambda x: abs(x[0] - price))[:3]]
    return pick([x for x in z if x[0] > price]), pick([x for x in z if x[0] <= price])

def trendline(c, kind):
    """kind=1: pasayuvchi cho'qqilar chizig'i; kind=-1: ko'tariluvchi tublar chizig'i.
    Ikki nuqta orasida birorta sham chiziqdan o'tib yopilmagan bo'lishi shart."""
    hi, lo = pivots(c)
    pts = hi if kind == 1 else lo
    if len(pts) < 2:
        return None
    tol, best = atr(c) * 0.3, None
    for bi in range(len(pts) - 1, max(0, len(pts) - 4), -1):
        j, vb = pts[bi]
        for i, va in pts[:bi]:
            if j - i < 8 or kind * (va - vb) <= 0:
                continue
            k = (vb - va) / (j - i)
            if any(kind * (c[x]['close'] - (va + k * (x - i))) > tol for x in range(i, j + 1)):
                continue
            touches = sum(1 for x, v in pts if x >= i and abs(v - (va + k * (x - i))) <= tol)
            rank = (touches, j, j - i)
            if best is None or rank > best[0]:
                best = (rank, i, va, k)
        if best:
            break
    if not best:
        return None
    _, i, va, k = best
    last = len(c) - 1
    return {'points': [{'time': c[x]['time'], 'value': round(va + k * (x - i), 2)} for x in range(i, len(c))],
            'broken': kind * (c[last]['close'] - (va + k * (last - i))) > tol}

def lines(c5):
    out = {}
    for tf in (5, 15, 60, 240):
        c = c5 if tf == 5 else agg(c5, tf)
        if len(c) < 20:
            continue
        res, sup = zones(c[-200:])
        out[str(tf)] = {'res': res, 'sup': sup, 'down': trendline(c[-120:], 1), 'up': trendline(c[-120:], -1)}
    return out

def technical(m15, h1, h4):
    """Faqat yopilgan shamlar bo'yicha. Qaytaradi: yo'nalish, shartlar, kirish/SL/TP."""
    c, price, a = m15[-1], m15[-1]['close'], atr(m15[-30:])
    res, sup = zones(h1[-200:], price=h1[-1]['close'])
    levels = sorted([x['v'] for x in res + sup])
    d4 = 1 if h4[-1]['close'] > ema(h4[-200:]) else -1
    d1 = 1 if h1[-1]['close'] > ema(h1[-200:]) else -1
    d = d4
    probe = c['low'] if d > 0 else c['high']
    near = [v for v in levels if abs(probe - v) <= a]
    base = min(near, key=lambda v: abs(probe - v)) if near else None
    confirm = base is not None and d * (c['close'] - c['open']) > 0 and d * (c['close'] - base) > 0
    sl = tp = None
    if base is not None:
        sl = base - d * a * 1.2
        risk = d * (price - sl)
        if risk > 0:
            far = sorted((v for v in levels if d * (v - price) >= 2 * risk), key=lambda v: abs(v - price))
            tp = far[0] if far else None
    checks = [['H4 va H1 trend bir xil', d1 == d4],
              ["Narx " + ('tayanch' if d > 0 else 'qarshilik') + ' darajasida', base is not None],
              ['M15 sham tasdiqladi', bool(confirm)],
              ['Foyda kamida 2 × xavf', tp is not None]]
    return {'dir': d, 'price': round(price, 2), 'sl': None if sl is None else round(sl, 2),
            'tp': None if tp is None else round(tp, 2), 'checks': checks, 'time': c['time']}

def news_bias(news, nfp, now):
    if nfp and not nfp.get('waiting') and nfp.get('score'):
        return nfp['score'], 'Non-Farm natijasi'
    total = sum(n['score'] for n in news if now - n['time'] < 12 * 3600)
    return (1 if total >= 3 else -1 if total <= -3 else 0), f'12 soatlik yangiliklar balli: {total:+d}'

def signal(c5, news, calendar, nfp, fresh, now):
    m15, h1, h4 = (closed(agg(c5, t), t, now) for t in (15, 60, 240))
    if len(h4) < 50 or len(m15) < 30:
        return {'ok': False, 'checks': [["Tahlil uchun narx ma'lumoti yetarli", False]], 'time': 0}
    s = technical(m15, h1, h4)
    bias, label = news_bias(news, nfp, now)
    soon = any(e['impact'] == 'High' and abs(now - e['time']) < 1800 for e in calendar)
    s['checks'] += [['±30 daqiqada muhim yangilik yo‘q', fresh['calendar'] and not soon],
                    [f'Yangiliklar zid emas ({label})', fresh['news'] and bias in (0, s['dir'])],
                    ['Non-Farm raqami kutilayotgan holat emas', not (nfp and nfp.get('waiting'))],
                    ['Narx yangi (bozor ochiq)', now - c5[-1]['time'] < 900 and now - s['time'] < 1800]]
    s['ok'] = all(v for _, v in s['checks'])
    return s

def backtest(c5, spread=0.3):
    """Faqat texnik shartlar (yangilik tarixi yo'q). Bir vaqtda bitta savdo; SL va TP bir shamda bo'lsa SL hisoblanadi."""
    m15, h1, h4 = agg(c5, 15), agg(c5, 60), agg(c5, 240)
    t1, t4, t5 = [x['time'] for x in h1], [x['time'] for x in h4], [x['time'] for x in c5]
    trades, busy_until, start = [], 0, None
    for i in range(30, len(m15)):
        end = m15[i]['time'] + 900
        n1, n4 = bisect.bisect_right(t1, end - 3600), bisect.bisect_right(t4, end - 14400)
        if n4 < 50 or end <= busy_until:
            continue
        start = start or end
        s = technical(m15[max(0, i - 30):i + 1], h1[max(0, n1 - 200):n1], h4[max(0, n4 - 200):n4])
        if not all(v for _, v in s['checks']):
            continue
        d, entry, sl, tp = s['dir'], s['price'], s['sl'], s['tp']
        risk = d * (entry - sl) + spread
        busy_until = float('inf')
        for x in c5[bisect.bisect_left(t5, end):]:
            if (x['low'] <= sl) if d > 0 else (x['high'] >= sl):
                trades.append(-1.0)
            elif (x['high'] >= tp) if d > 0 else (x['low'] <= tp):
                trades.append((d * (tp - entry) - spread) / risk)
            else:
                continue
            busy_until = x['time']
            break
    wins = sum(1 for r in trades if r > 0)
    return {'trades': len(trades), 'wins': wins, 'losses': len(trades) - wins, 'r': round(sum(trades), 1),
            'days': round((c5[-1]['time'] - start) / 86400) if start else 0}
