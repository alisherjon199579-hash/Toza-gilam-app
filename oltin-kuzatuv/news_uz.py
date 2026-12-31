"""Yangilik va taqvim voqealarini o'zbekcha tushuntirish. Tarjima: Google (mashina tarjimasi)."""
import json, re, urllib.parse, urllib.request

# (andoza, tushuntirish). Birinchi mos kelgani olinadi.
TOPICS = [
    (r"fade|unlikely|rules? out|less likely|no (more )?rate|pushes? back|doubts?",
     "Sarlavhada inkor yoki shubha bor, shuning uchun oltin yo‘nalishi aniq emas."),
    (r"rate cut|cuts? (interest )?rates|dovish",
     "AQSh Markaziy banki (Fed) foiz stavkasini pasaytirishi haqida. Stavka pasaysa, dollar daromadi kamayadi va oltin odatda ko‘tariladi."),
    (r"rate hike|raises? (interest )?rates|hikes? rates|more hikes|rate increases|hawkish|tightening",
     "Fed foiz stavkasini oshirishi haqida. Stavka oshsa, pulni dollarda saqlash foydaliroq bo‘ladi va oltin odatda tushadi."),
    (r"dollar (rises|gains|climbs|strengthens|surges|jumps)|strong(er)? dollar",
     "Dollar kuchaymoqda. Oltin dollarda baholanadi, shuning uchun u odatda tushadi."),
    (r"dollar (falls|drops|slides|weakens|sinks|eases)|weak(er)? dollar",
     "Dollar susaymoqda. Bunda oltin odatda ko‘tariladi."),
    (r"yields?\b",
     "AQSh obligatsiyalari daromadi haqida. Daromad oshsa oltin odatda tushadi, pasaysa ko‘tariladi."),
    (r"ceasefire|peace (deal|agreement|talks)",
     "Urushni to‘xtatish yoki tinchlik haqida. Xavotir kamaysa, oltinga talab odatda pasayadi."),
    (r"\bwar\b|missile|strikes?\b|attack|invasion|escalat|nuclear",
     "Harbiy keskinlik haqida. Keskinlik kuchaysa, odamlar oltinga o‘tadi va narx ko‘tarilishi mumkin; yumshasa aksincha."),
    (r"central banks?",
     "Markaziy banklar haqida. Ular oltin sotib olsa, narxni qo‘llab-quvvatlaydi."),
    (r"inflation|\bCPI\b|\bPCE\b",
     "Inflyatsiya haqida. Inflyatsiya yuqori bo‘lsa, Fed stavkani oshirishi mumkin; bu qisqa muddatda oltinga bosim beradi."),
    (r"\bfed\b|federal reserve|FOMC",
     "Fed siyosati haqida. Oltin uchun asosiysi: stavka oshadimi yoki pasayadimi."),
    (r"gold|xau",
     "Oltin haqida umumiy sharh. Ko‘pincha yangi voqea emas, tahlilchining fikri bo‘ladi."),
]
JUNK = re.compile(r"rate today|rates? on \w+ \d|price in india|baba vanga|rupee|stock price|CD rates|mortgage", re.I)

def explain(title):
    return next((text for rx, text in TOPICS if re.search(rx, title, re.I)), "")

def relevant(title):
    return bool(explain(title)) and not JUNK.search(title)

_cache = {}

def translate(text):
    """O'zbekcha matn yoki None (tarjima ishlamasa sarlavha inglizcha qoladi)."""
    if text in _cache:
        return _cache[text]
    url = 'https://translate.googleapis.com/translate_a/single?' + urllib.parse.urlencode(
        {'client': 'gtx', 'sl': 'en', 'tl': 'uz', 'dt': 't', 'q': text})
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=6) as r:
        out = ''.join(part[0] for part in json.load(r)[0] if part[0]).strip()
    if len(_cache) > 500:
        _cache.clear()
    _cache[text] = out or None
    return _cache[text]

def add_translations(items, limit=15):
    out, failed = [], 0
    for n in items[:limit]:
        uz = None
        if failed < 2:  # tarjima xizmati ishlamasa, hammasini kutib o'tirmaymiz
            try:
                uz = translate(n['title'].rsplit(' - ', 1)[0])
            except Exception as e:
                failed += 1
                print('tarjima:', type(e).__name__, str(e)[:100], flush=True)
        out.append(dict(n, uz=uz, explain=explain(n['title'])))
    return out

EVENTS = [
    (r"Non-Farm Employment", "AQShda bir oyda nechta yangi ish o‘rni ochilgani.", 1),
    (r"Unemployment Claims", "Bir haftada ishsizlik nafaqasiga ariza berganlar soni.", -1),
    (r"Unemployment Rate", "AQShdagi ishsizlik foizi.", -1),
    (r"Average Hourly Earnings", "Ish haqi o‘sishi (inflyatsiyaga ta’sir qiladi).", 1),
    (r"CPI|PCE|PPI", "Inflyatsiya ko‘rsatkichi: narxlar qanchalik qimmatlashgani.", 1),
    (r"FOMC|Fed |Federal Funds", "Fed qarori yoki rahbarlarining chiqishi.", 0),
    (r"GDP", "Iqtisodiyot o‘sishi (YaIM).", 1),
    (r"Retail Sales", "Chakana savdo hajmi.", 1),
    (r"PMI|ISM", "Biznes faolligi ko‘rsatkichi (50 dan yuqori — o‘sish).", 1),
    (r"Consumer (Confidence|Sentiment)", "Iste’molchilarning iqtisodga ishonchi.", 1),
    (r"JOLTS|ADP", "Ish bozori holati.", 1),
]

def explain_event(title):
    """direction: 1 = raqam yuqori chiqsa dollar kuchayadi; -1 = yuqori chiqsa dollar susayadi."""
    what, d = next(((w, d) for rx, w, d in EVENTS if re.search(rx, title, re.I)), ("AQSh iqtisodiy ko‘rsatkichi.", 1))
    if d == 0:
        return what + " Stavkani oshirishga moyil ohang bo‘lsa oltin odatda tushadi, pasaytirishga moyil bo‘lsa ko‘tariladi."
    hi, lo = ('tushadi', 'ko‘tariladi') if d > 0 else ('ko‘tariladi', 'tushadi')
    return f"{what} Prognozdan yuqori chiqsa oltin odatda {hi}, past chiqsa {lo}."
