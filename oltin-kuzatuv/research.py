"""Strategiyalarni haqiqiy tarixda solishtirish. Faqat o'qiydi, savdo ochmaydi.
Halollik qoidasi: strategiya tarixning birinchi 65% qismida tanlanadi, qolgan 35% qismida tekshiriladi."""
import bisect, itertools, json, os
import engine

SPREAD = 0.3
MONTH = 30.4 * 86400

def indicators(m15, h1):
    n = len(m15)
    cl = [x['close'] for x in m15]
    def ema(a, p):
        out, e = [], a[0]
        for v in a:
            e += (v - e) * 2 / (p + 1)
            out.append(e)
        return out
    tr = [m15[0]['high'] - m15[0]['low']] + [max(b['high'] - b['low'], abs(b['high'] - a['close']), abs(b['low'] - a['close']))
                                             for a, b in zip(m15, m15[1:])]
    atr = ema(tr, 27)
    up = ema([max(0, cl[i] - cl[i - 1]) if i else 0 for i in range(n)], 27)
    dn = ema([max(0, cl[i - 1] - cl[i]) if i else 0 for i in range(n)], 27)
    rsi = [100 * u / (u + d) if u + d else 50 for u, d in zip(up, dn)]
    h1c = [x['close'] for x in h1]
    h1e, t1 = ema(h1c, 50), [x['time'] for x in h1]
    trend = []
    for x in m15:  # faqat shu paytgacha YOPILGAN H1 shami
        k = bisect.bisect_right(t1, x['time'] + 900 - 3600) - 1
        trend.append(0 if k < 50 else (1 if h1c[k] > h1e[k] else -1))
    return {'atr': atr, 'rsi': rsi, 'trend': trend, 'e9': ema(cl, 9), 'e20': ema(cl, 20), 'e21': ema(cl, 21)}

def signals(m15, I):
    """nom -> [(m15 indeksi, yo'nalish)]. i-sham yopilgandagi ma'lumotdan boshqasi ishlatilmaydi."""
    out = {}
    def add(name, fn, trend_filter):
        for f in trend_filter:
            s = []
            for i in range(200, len(m15)):
                d = fn(i)
                if d and (not f or I['trend'][i] == d):
                    s.append((i, d))
            out[name + (' + H1 trend' if f else '')] = s
    for N in (8, 16, 32):
        hi = [max(x['high'] for x in m15[max(0, i - N):i]) if i else 0 for i in range(len(m15))]
        lo = [min(x['low'] for x in m15[max(0, i - N):i]) if i else 0 for i in range(len(m15))]
        brk = lambda i, hi=hi, lo=lo: 1 if m15[i]['close'] > hi[i] else -1 if m15[i]['close'] < lo[i] else 0
        add(f'Yorib o‘tish {N}', brk, (False, True))
        add(f'Yolg‘on yorib o‘tish {N}', lambda i, b=brk: -b(i), (False, True))
    def pull(i):
        x, e, d = m15[i], I['e20'][i], I['trend'][i]
        if d > 0 and x['low'] <= e < x['close'] and x['close'] > x['open']:
            return 1
        if d < 0 and x['high'] >= e > x['close'] and x['close'] < x['open']:
            return -1
        return 0
    add('Trend bo‘yicha qaytish', pull, (False,))
    for lv in (25, 30, 35):
        add(f'RSI {lv}', lambda i, lv=lv: 1 if I['rsi'][i] < lv else -1 if I['rsi'][i] > 100 - lv else 0, (False, True))
    add('EMA 9/21 kesishishi', lambda i: 1 if I['e9'][i] > I['e21'][i] and I['e9'][i - 1] <= I['e21'][i - 1]
        else -1 if I['e9'][i] < I['e21'][i] and I['e9'][i - 1] >= I['e21'][i - 1] else 0, (False, True))
    for k in (1.0, 1.5):
        def mom(i, k=k):
            body = m15[i]['close'] - m15[i]['open']
            return (1 if body > 0 else -1) if abs(body) > k * I['atr'][i] else 0
        add(f'Kuchli sham {k}', mom, (False, True))
        add(f'Kuchli shamga qarshi {k}', lambda i, m=mom: -m(i), (False,))
    return out

def simulate(c5, t5, m15, atr, sig, sl_k, rr, session):
    """Bir vaqtda bitta savdo. SL va TP bitta shamda bo'lsa SL. 24 soatda yopilmasa bozor narxida."""
    trades, free = [], 0
    for i, d in sig:
        end = m15[i]['time'] + 900
        if end < free or (session and not 7 <= end % 86400 // 3600 < 17):
            continue
        j = bisect.bisect_left(t5, end)
        if j >= len(c5) or t5[j] - end > 900:
            continue
        entry, risk = c5[j]['open'], sl_k * atr[i]
        if risk < SPREAD * 3:
            continue
        sl, tp = entry - d * risk, entry + d * risk * rr
        for k in range(j, min(j + 288, len(c5))):
            x = c5[k]
            if (x['low'] <= sl) if d > 0 else (x['high'] >= sl):
                pnl = -risk
            elif (x['high'] >= tp) if d > 0 else (x['low'] <= tp):
                pnl = risk * rr
            elif k == j + 287:
                pnl = d * (x['close'] - entry)
            else:
                continue
            free = t5[k] + 300
            trades.append((end, (pnl - SPREAD) / (risk + SPREAD), free))
            break
        else:
            break  # savdo hali ochiq: u yopilmaguncha yangisi ochilmaydi
    return trades

def stats(trades, seconds):
    r = [x[1] for x in trades]
    peak = run = dd = 0
    for v in r:
        run += v
        peak = max(peak, run)
        dd = max(dd, peak - run)
    return {'n': len(r), 'per_month': round(len(r) / seconds * MONTH) if seconds > 0 else 0,
            'win': round(100 * sum(v > 0 for v in r) / len(r)) if r else 0, 'r': round(sum(r), 1), 'dd': round(dd, 1)}

def run(c5):
    m15, h1 = engine.agg(c5, 15), engine.agg(c5, 60)
    if len(m15) < 1000:
        return {'error': 'tarix kam'}
    I = indicators(m15, h1)
    t5 = [x['time'] for x in c5]
    start, stop = m15[200]['time'], c5[-1]['time']
    cut = start + (stop - start) * 0.65
    rows = []
    for (name, sig), sl_k, rr, ses in itertools.product(signals(m15, I).items(), (1.0, 1.5, 2.5), (0.7, 1, 1.5, 2.5), (False, True)):
        t = simulate(c5, t5, m15, I['atr'], sig, sl_k, rr, ses)
        a = stats([x for x in t if x[0] < cut], cut - start)
        b = stats([x for x in t if x[0] >= cut], stop - cut)
        rows.append({'name': name, 'sl': sl_k, 'rr': rr, 'session': ses, 'train': a, 'test': b})
    busy = [x for x in rows if 55 <= x['train']['per_month'] <= 130]
    best = sorted(busy, key=lambda x: -x['train']['r'])[:12]
    both = sorted((x for x in busy if x['train']['r'] > 0 and x['test']['r'] > 0),
                  key=lambda x: -min(x['train']['r'], x['test']['r'] * 65 / 35))[:8]
    return {'days': round((stop - c5[0]['time']) / 86400), 'tested_days': round((stop - start) / 86400), 'variants': len(rows),
            'busy': len(busy), 'busy_train_plus': sum(x['train']['r'] > 0 for x in busy),
            'busy_test_plus': sum(x['test']['r'] > 0 for x in busy),
            'both_plus': sum(x['train']['r'] > 0 and x['test']['r'] > 0 for x in busy),
            'best_train': best, 'best_both': both}

# Pulsiz sinov nomzodlari: tarixda ikkala qismda ham plyus chiqqan, lekin hali ISBOTLANMAGAN.
CANDIDATES = (('A: kuchli sham', 'Kuchli sham 1.5', 1.5, 0.7, False),
              ('B: kuchli sham + trend', 'Kuchli sham 1.0 + H1 trend', 1.0, 1.5, True),
              ('C: kuchli shamga qarshi', 'Kuchli shamga qarshi 1.0', 2.5, 1, True))
START = 1798731900  # 2026-12-31 20:45 Toshkent: shundan keyingi signallargina hisoblanadi

def forward(c5, path):
    """Yangi narxlarda natijani yozib boradi. Yozilgan savdo keyin o'zgarmaydi."""
    try:
        with open(path) as f:
            book = json.load(f)
    except (OSError, ValueError):
        book = {}
    m15, h1 = engine.agg(c5, 15), engine.agg(c5, 60)
    if len(m15) > 300:
        I = indicators(m15, h1)
        all_signals, t5, changed = signals(m15, I), [x['time'] for x in c5], False
        for label, name, sl_k, rr, session in CANDIDATES:
            done = book.setdefault(label, [])
            after = max(START, done[-1][2] if done else 0)
            sig = [(i, d) for i, d in all_signals[name] if m15[i]['time'] + 900 >= after]
            new = simulate(c5, t5, m15, I['atr'], sig, sl_k, rr, session)
            done.extend(new)
            changed = changed or bool(new)
        if changed:
            with open(path + '.tmp', 'w') as f:
                json.dump(book, f)
            os.replace(path + '.tmp', path)
    return {'start': START, 'rows': [dict(stats(book.get(c[0], []), 0), name=c[0]) for c in CANDIDATES]}
