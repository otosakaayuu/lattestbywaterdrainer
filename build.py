import calendar, html, json, re, struct, sys, time, zlib
from datetime import datetime, timezone, timedelta
from pathlib import Path
import feedparser, requests

WIB = timezone(timedelta(hours=7))

def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s or "")).split())

def image(e):
    for m in e.get("media_content", []) + e.get("media_thumbnail", []) + e.get("enclosures", []):
        u = m.get("url") or m.get("href", "")
        if u.startswith("https") and re.search(r"\.(jpe?g|png|webp)", u, re.I):
            return u.replace("/240/", "/976/")
    body = e.get("summary", "") + "".join(c.get("value", "") for c in e.get("content", []))
    m = re.search(r'<img[^>]+src="(https://[^"]+)"', body)
    return html.unescape(m.group(1)) if m else ""

def fetch(name, url):
    r = requests.get(url, timeout=30, headers={"User-Agent": "ai-news-reader/1.0"})
    r.raise_for_status()
    items = []
    for e in feedparser.parse(r.content).entries[:30]:
        t = e.get("published_parsed") or e.get("updated_parsed")
        link = e.get("link", "")
        if t and link.startswith("http"):
            text = clean(e.get("summary", ""))
            if len(text) > 320:
                text = text[:320].rsplit(" ", 1)[0] + "…"
            items.append((calendar.timegm(t), name, clean(e.get("title", "")), link, text, image(e)))
    return items

CATS = {
 "Dunia": {"BBC": "https://feeds.bbci.co.uk/news/world/rss.xml", "Al Jazeera": "https://www.aljazeera.com/xml/rss/all.xml", "The Guardian": "https://www.theguardian.com/world/rss"},
 "Indonesia": {"Antara": "https://www.antaranews.com/rss/terkini.xml"},
 "Politik": {"NPR": "https://feeds.npr.org/1014/rss.xml"},
 "Ekonomi & pasar": {"BBC Business": "https://feeds.bbci.co.uk/news/business/rss.xml", "CNBC": "https://www.cnbc.com/id/100003114/device/rss/rss.html"},
 "Kripto": {"CoinDesk": "https://www.coindesk.com/arc/outboundfeeds/rss/", "Decrypt": "https://decrypt.co/feed"},
 "Tech & AI": {"OpenAI": "https://openai.com/news/rss.xml", "Google DeepMind": "https://deepmind.google/blog/rss.xml", "Hugging Face": "https://huggingface.co/blog/feed.xml",
   "TechCrunch": "https://techcrunch.com/category/artificial-intelligence/feed/", "Ars Technica": "https://arstechnica.com/ai/feed/", "The Verge": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml"},
}
STOP = set("the a an and or of to in on for with is are its how new from at by as after over says said will be has have his her their this that what why who more than amid into could not can you yang dan di ke dari untuk dengan".split())
E = html.escape

def a(i, cls=""):
    return f'<a class="{cls}" href="{E(i[3])}" target="_blank" rel="noopener">{E(i[2])}</a>'

def src(i):
    return f'<em>{E(i[1])}, {datetime.fromtimestamp(i[0], WIB):%d/%m %H:%M}</em>'

def cluster(items):
    groups = []
    for i in items:
        w = {x for x in re.findall(r"\w{3,}", i[2].lower()) if x not in STOP}
        for g in groups:
            common = len(w & g[0])
            if common >= 3 or common >= 2 and common / len(w | g[0]) > 0.25:
                g[1].append(i)
                break
        else:
            groups.append((w, [i]))
    now = time.time()
    return sorted((g[1] for g in groups), key=lambda g: (len({i[1] for i in g}), g[0][0] > now - 43200, g[0][0]), reverse=True)

def odds():
    try:
        r = requests.get("https://gamma-api.polymarket.com/markets", timeout=30,
                         params={"closed": "false", "order": "volume24hr", "ascending": "false", "limit": 40})
        r.raise_for_status()
        out = []
        for m in r.json():
            names, p = json.loads(m["outcomes"]), json.loads(m["outcomePrices"])
            if 0.05 < float(p[0]) < 0.95:
                out.append(f'<li>{E(m["question"])} <b>{E(names[0])} {float(p[0]):.0%}</b></li>')
        return "".join(out[:8])
    except Exception as ex:
        print("odds:", ex, file=sys.stderr)
        return ""

# analisa otomatis berbasis kata kunci
THEMES = [
 ("Suku bunga", r"\b(rates?|fed|ecb|central bank|suku bunga)\b", "USD, emas, saham, kripto", "Sinyal bunga naik biasanya menekan aset berisiko; bunga turun sebaliknya."),
 ("Inflasi", r"\b(inflation|cpi|ppi|inflasi)\b", "USD, obligasi, emas", "Inflasi di atas perkiraan memperbesar peluang bunga tetap tinggi."),
 ("Perang & geopolitik", r"\b(war|strikes?|missile|ceasefire|sanctions?|military|perang)\b", "Minyak, emas, saham", "Eskalasi cenderung mengangkat minyak dan emas; gencatan senjata meredakannya."),
 ("Regulasi", r"\b(sec|law|bill|court|regulat\w+|lawsuit|ban)\b", "Sektor terkait", "Periksa apakah ini sudah berlaku atau baru usulan."),
 ("ETF & institusi", r"\b(etf|institution\w*|fund|treasury)\b", "BTC, ETH, saham", "Arus dana besar bisa menopang permintaan; lihat nilainya."),
 ("AI & chip", r"\b(ai|chips?|nvidia|openai|anthropic)\b", "NVDA, QQQ, semikonduktor", "Berdampak ke ekspektasi belanja modal teknologi."),
]
UP = r"\b(surg\w+|jump\w*|rall\w+|gains?|rises?|soar\w*|record|approv\w+|ceasefire|naik|menguat)\b"
DOWN = r"\b(falls?|drops?|plunge\w*|crash\w*|kills?|attack\w*|strikes?|lawsuit|ban\w*|cuts? jobs|hack\w*|turun|melemah)\b"

def analyze(i):
    t = f"{i[2]} {i[4]}"
    score = len(re.findall(UP, t, re.I)) - len(re.findall(DOWN, t, re.I))
    tone = "positif" if score > 0 else "negatif" if score < 0 else "netral"
    theme = next((x for x in THEMES if re.search(x[1], t, re.I)), None)
    return tone, theme

def story(i):
    tone, th = analyze(i)
    note = f'<div class="an"><b>{th[0]}</b> · Pantau: {th[2]}<br>{th[3]}</div>' if th else ""
    return (f'<article data-tone="{tone}"><div><h3>{a(i)}</h3><p>{E(i[4])}</p>{src(i)} <span class="tone {tone}">Nada {tone}</span></div>{note}</article>')

def pulse(data):
    rows = []
    for c, v in data.items():
        t = [analyze(i)[0] for i in v[:12]]
        rows.append(f"<div><b>{E(c)}</b><br><span class='up'>{t.count('positif')} positif</span> · <span class='down'>{t.count('negatif')} negatif</span> · {t.count('netral')} netral</div>")
    return "".join(rows)

CATS["Indonesia"] = CATS.pop("Indonesia")

GROUPS = {
 "Indeks": [("S&P 500","^GSPC"),("Nasdaq","^IXIC"),("Dow Jones","^DJI"),("Nikkei","^N225"),("IHSG","^JKSE"),("VIX","^VIX")],
 "Saham teknologi": [("Nvidia","NVDA"),("Apple","AAPL"),("Microsoft","MSFT"),("Alphabet","GOOGL"),("Amazon","AMZN"),("Tesla","TSLA")],
 "Makro": [("Indeks dolar","DX-Y.NYB"),("Yield US 10Y","^TNX"),("Emas","GC=F"),("Minyak Brent","BZ=F"),("EUR/USD","EURUSD=X"),("USD/IDR","IDR=X")],
 "Kripto": [("Bitcoin","BTC-USD"),("Ethereum","ETH-USD"),("Solana","SOL-USD")],
}
MARKET = {}

def load_market():
    for name, sym in [x for g in GROUPS.values() for x in g] + [("QQQ", "QQQ")]:
        try:
            r = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/" + requests.utils.quote(sym),
                             params={"range": "1y", "interval": "1d"}, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            p = [x for x in r.json()["chart"]["result"][0]["indicators"]["quote"][0]["close"] if x]
            if len(p) > 22:
                MARKET[name] = (p[-1], (p[-1]/p[-2]-1)*100, (p[-1]/p[-22]-1)*100, p)
        except Exception as ex:
            print(name, ex, file=sys.stderr)

def indices():
    return [[n, MARKET[n][0], MARKET[n][1], MARKET[n][3]] for n in ("S&P 500", "QQQ") if n in MARKET]

def chart(name, big=False):
    last, day, month, p = MARKET[name]
    p = p[-63:]
    lo, span = min(p), (max(p) - min(p)) or 1
    pts = " ".join(f"{i/(len(p)-1)*300:.1f},{92-(v-lo)/span*84:.1f}" for i, v in enumerate(p))
    c = "#2fbf71" if month >= 0 else "#f0616d"
    gid = "g" + re.sub(r"\W", "", name) + ("b" if big else "")
    return (f'<div class="ch" data-a="{E(name)}"><small>{E(name)}</small><strong>{last:,.2f}</strong>'
            f'<span class="{"down" if day < 0 else "up"}">{day:+.2f}% hari ini</span> <small>{month:+.1f}% sebulan</small>'
            f'<svg viewBox="0 0 300 100" preserveAspectRatio="none" style="color:{c}"><defs><linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="{c}" stop-opacity=".45"/><stop offset="1" stop-color="{c}" stop-opacity="0"/></linearGradient></defs>'
            f'<polygon style="fill:url(#{gid});stroke:none" points="0,100 {pts} 300,100"/><polyline vector-effect="non-scaling-stroke" points="{pts}"/></svg></div>')

def market_html():
    if not MARKET:
        return "<p>Data pasar belum berhasil diambil. Cek log Actions.</p>"
    big = "".join(chart(n, True) for n in ("S&P 500", "Nasdaq") if n in MARKET)
    rank = sorted((v[2], n) for n, v in MARKET.items() if n not in ("VIX", "Yield US 10Y", "QQQ"))[::-1]
    top = max((abs(x) for x, _ in rank), default=1) or 1
    bars = "".join(f'<div class="bar"><span>{E(n)}</span><div><i class="{"neg" if x < 0 else "pos"}" style="width:{abs(x)/top*50:.1f}%"></i></div><b class="{"down" if x < 0 else "up"}">{x:+.1f}%</b></div>' for x, n in rank)
    groups = "".join(f'<h2>{g}</h2><div class="charts">' + "".join(chart(n) for n, _ in l if n in MARKET) + "</div>" for g, l in GROUPS.items())
    return f'<div class="box" id="big"></div><div class="box"><h2>Siapa paling kuat sebulan ini</h2>{bars}</div>{groups}<small>Grafik 3 bulan dari Yahoo Finance, diambil saat situs diperbarui.</small>'

FRED = {"WALCL":("WALCL",4,0),"RRPONTSY":("RRPONTSY",21,0),"WTREGEN":("WTREGEN",4,0),"M2SL":("M2SL",1,12),"FEDFUNDS":("FEDFUNDS",1,0),
 "CPIAUCSL":("CPIAUCSL",1,12),"PCEPILFE":("PCEPILFE",1,12),"UNRATE":("UNRATE",1,0),"GDPC1":("GDPC1",1,4),"RECPROUS":("RECPROUS",1,0),"T5YIE":("T5YIE",21,0),
 "US02Y":("DGS2",21,0),"US10Y":("DGS10",21,0),"VIX":("VIXCLS",21,0),"DXY":("DTWEXBGS",21,0),"HG1":("PCOPPUSDM",1,0)}
MACRO = {}

def load_macro():
    for code, (sid, back, yoy) in FRED.items():
        try:
            r = requests.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd=2023-01-01", timeout=30)
            r.raise_for_status()
            rows = []
            for line in r.text.strip().split("\n")[1:]:
                d, v = line.split(",")[:2]
                if v.strip() not in ("", "."):
                    rows.append((d, float(v)))
            if yoy:
                rows = [(rows[i][0], (rows[i][1] / rows[i-yoy][1] - 1) * 100) for i in range(yoy, len(rows))]
            v, prev = rows[-1][1], rows[-1-back][1]
            MACRO[code] = {"v": round(v, 2), "prev": round(prev, 2), "date": rows[-1][0], "yoy": bool(yoy),
                           "dir": (v > prev) - (v < prev), "s": [round(x[1], 3) for x in rows[-40:]]}
        except Exception as ex:
            print(code, ex, file=sys.stderr)

def verdict(data):
    rows, score = [], 0
    def add(name, point, text):
        nonlocal score
        score += point
        cls, label = ("up", "Mendukung") if point > 0 else ("down", "Menekan") if point < 0 else ("", "Netral")
        rows.append(f'<tr><td>{name}</td><td class="{cls}">{label}</td><td>{text}</td></tr>')
    for name, good_up, limit in (("S&P 500", 1, 1), ("Nasdaq", 1, 1), ("Bitcoin", 1, 5), ("Indeks dolar", -1, 1), ("Yield US 10Y", -1, 2), ("Minyak Brent", -1, 5)):
        if name in MARKET:
            m = MARKET[name][2]
            add(name, good_up * (1 if m > limit else -1 if m < -limit else 0), f"{m:+.1f}% dalam sebulan")
    if "VIX" in MARKET:
        v = MARKET["VIX"][0]
        add("VIX", 1 if v < 17 else -1 if v > 22 else 0, f"level {v:.1f}")
    if len(rows) < 4:
        mood, line = "Belum bisa disimpulkan", "Data pasar tidak cukup."
    elif score >= 2:
        mood, line = "Risk-on", "Pasar cenderung mau mengambil risiko."
    elif score <= -2:
        mood, line = "Risk-off", "Pasar cenderung bertahan dan menghindari risiko."
    else:
        mood, line = "Campuran", "Sinyalnya saling bertabrakan, belum ada arah yang tegas."
    news = [i for c, v in data.items() if c != "Indonesia" for i in v[:15]]
    found = [analyze(i) for i in news]
    count = {}
    for _, th in found:
        if th:
            count[th[0]] = count.get(th[0], 0) + 1
    hot = sorted(count.items(), key=lambda x: -x[1])[:3]
    pos, neg = sum(t == "positif" for t, _ in found), sum(t == "negatif" for t, _ in found)
    watch = "".join(f"<li><b>{E(n)}</b> ({c} berita): {next(t[3] for t in THEMES if t[0] == n)}</li>" for n, c in hot)
    themes = ", ".join(n.lower() for n, _ in hot) or "belum jelas"
    short = (f'<div class="box lead"><small>Intinya sekarang</small><h2>{mood}</h2><p>{line} Berita luar paling banyak soal {E(themes)}, '
             f'dengan {pos} judul bernada positif dan {neg} negatif.</p></div>')
    ang = max(-85, min(85, score * 17))
    gauge = (f'<div class="box gauge"><svg viewBox="0 0 200 115"><path d="M15 100A85 85 0 0 1 57 26" stroke="#f0616d"/><path d="M60 24A85 85 0 0 1 140 24" stroke="#d9a520"/><path d="M143 26A85 85 0 0 1 185 100" stroke="#2fbf71"/>'
             f'<line x1="100" y1="100" x2="100" y2="30" class="needle" style="--r:{ang}deg"/></svg><h2>{mood}</h2><small>Skor {score:+d} dari {len(rows)} indikator</small></div>')
    tone = ""
    for c, v in data.items():
        t = [analyze(i)[0] for i in v[:15]]
        if t:
            tone += f'<div class="stack"><span>{E(c)}</span><div>' + "".join(f'<i class="{k}" style="flex:{t.count(k)}">{t.count(k) or ""}</i>' for k in ("positif", "netral", "negatif")) + "</div></div>"
    vix = f'{MARKET["VIX"][0]:.1f}' if "VIX" in MARKET else "-"
    scen = (f'<div class="grid"><div class="box"><h3 class="up">Skenario membaik</h3><ul><li>VIX turun di bawah 17 (sekarang {vix}).</li><li>Indeks dolar dan yield 10Y melemah lebih dari ambang sebulan.</li><li>S&amp;P 500, Nasdaq, dan Bitcoin menguat bersamaan.</li></ul></div>'
            f'<div class="box"><h3 class="down">Skenario memburuk</h3><ul><li>VIX naik di atas 22.</li><li>Dolar dan yield naik bersamaan, menekan emas, kripto, dan saham teknologi.</li><li>Minyak melonjak lebih dari 5% sebulan karena gangguan pasokan.</li></ul></div></div>')
    full = (f'<div class="grid">{gauge}<div class="box"><h3>Nada berita per kategori</h3>{tone}<small>Hijau positif, abu netral, merah negatif.</small></div></div>'
            f'<div class="box"><h3>Menurut data FRED</h3><div id="fredview"></div></div>' + scen + short + f'<div class="box scroll"><h2>Kenapa begitu</h2><table><tr><th>Indikator</th><th>Efek ke aset berisiko</th><th>Angka</th></tr>{"".join(rows)}</table></div>'
            f'<div class="box"><h2>Yang perlu diperhatikan</h2><ul>{watch}</ul></div><small>Disusun otomatis dengan aturan sederhana dari harga dan kata kunci berita. Bukan saran investasi.</small>')
    return short, full

def render(data, failed):
    load_market()
    load_macro()
    for v in data.values():
        v.sort(key=lambda i: (analyze(i)[1] is not None, i[0]), reverse=True)
    short, full = verdict(data)
    items = sorted((i for c, v in data.items() if c != "Indonesia" for i in v), reverse=True) or sorted((i for v in data.values() for i in v), reverse=True)
    groups = cluster([i for i in items if i[0] > time.time() - 2 * 86400] or items)
    groups.sort(key=lambda g: analyze(g[0])[1] is None)
    lead = groups[0]
    top = groups[1:5]
    cover = "".join(f'<img src="{E(u)}" alt="" referrerpolicy="no-referrer" onerror="this.remove()">'
                    for u in [next((i[5] for i in g if i[5]), "") for g in groups[:8]] if u)
    cover = "<img".join(cover.split("<img")[:5])
    trend = "".join(f'<a href="{E(g[0][3])}" target="_blank" rel="noopener">{E(g[0][2][:48])} <b>{len({i[1] for i in g})} media</b></a>' for g in groups[:7])
    older = "".join(f"<li>{src(i)} {a(i)}</li>" for i in lead[1:5])
    wires = "".join(f'<article><h3>{a(g[0])}</h3><p>{E(g[0][4])}</p>{src(g[0])}'
                    + (f'<details><summary>{len(g)-1} liputan terkait</summary><ul>' + "".join(f"<li>{src(i)} {a(i)}</li>" for i in g[1:6]) + "</ul></details>" if len(g) > 1 else "")
                    + "</article>" for g in groups[5:13])
    chips = "".join(f'<button data-c="{E(c)}">{E(c)}</button>' for c in data)
    run = "".join(f'<section data-cat="{E(c)}"><h2>{E(c)}</h2>' + "".join(story(i) for i in v[:15]) + "</section>" for c, v in data.items() if v)
    o = odds()
    parts = {"DATE": f"{datetime.now(WIB):%d/%m/%Y, %H:%M} WIB" + (f". Gagal diambil: {', '.join(failed)}" if failed else ""),
        "TREND": trend, "SHORT": short, "FULL": full, "MARKET": market_html(), "SERIES": json.dumps({n: [round(x, 4) for x in v[3]] for n, v in MARKET.items()}), "FRED": json.dumps(MACRO), "MOVES": json.dumps({n: round(v[2], 2) for n, v in MARKET.items()}), "PULSE": pulse(data), "IDX": json.dumps(indices()), "COVER": cover, "LEADH": a(lead[0]), "LEADP": E(lead[0][4]), "LEADS": src(lead[0]),
        "COUNT": f"{len(lead)} artikel dari {len({i[1] for i in lead})} media", "OLDER": older,
        "TOP": "".join(f"<div>{src(g[0])}{a(g[0])}</div>" for g in top), "WIRES": wires, "CHIPS": chips, "RUN": run,
        "ODDS": f"<section class='box'><h2>Peluang di Polymarket</h2><ul>{o}</ul><em>Harga pasar saat diperbarui, bukan kepastian.</em></section>" if o else ""}
    return re.sub(r"@@(\w+)@@", lambda m: parts[m[1]], PAGE)

PAGE = r"""<!doctype html><html lang="id"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Hola Bitches</title><link rel="manifest" href="manifest.json"><link rel="apple-touch-icon" href="icon-192.png">
<link href="https://fonts.googleapis.com/css2?family=Source+Serif+4:wght@600;700&family=IBM+Plex+Sans:wght@400;600&display=swap" rel="stylesheet">
<style>
:root{color-scheme:dark;--bg:light-dark(#f6f7f9,#090d13);--card:light-dark(#fff,#111823);--fg:light-dark(#141b26,#e8edf3);--dim:light-dark(#586476,#8d99ab);--a:light-dark(#00775f,#2ee6bd);--l:light-dark(#d7dde5,#222d3c)}
:root.light{color-scheme:light}
*{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 'IBM Plex Sans',sans-serif;border-top:3px solid var(--a)}
.w{max-width:120rem;margin:auto;padding:0 2.5vw} a{color:inherit;text-decoration:none} a:hover{color:var(--a)}
h1,h2,h3{font-family:'Source Serif 4',serif;line-height:1.25;margin:0 0 .4rem} h1{font-size:2.2rem} h3{font-size:1.15rem}
em,small{font-style:normal;font-size:12px;color:var(--dim)} p{color:var(--dim);margin:.2rem 0}
.head{display:flex;justify-content:space-between;align-items:center;gap:1rem;padding-top:1rem}
button{font:inherit;font-size:13px;background:none;color:var(--fg);border:1px solid var(--l);border-radius:2rem;padding:.25rem .8rem;cursor:pointer;white-space:nowrap}
[aria-pressed=true]{background:var(--a);color:var(--bg)}
nav{position:sticky;top:0;background:var(--bg);border-bottom:1px solid var(--l);z-index:2;padding:.6rem 0}
.row{display:flex;gap:.5rem;overflow-x:auto}
.trend{display:flex;flex-wrap:wrap;gap:.5rem;margin:1rem 0} .trend a{border:1px solid var(--l);border-radius:2rem;padding:.2rem .8rem;font-size:13px} .trend b,li b{color:var(--a)}
.hero{position:relative;height:23rem;display:flex;border-radius:12px;overflow:hidden;background:linear-gradient(120deg,#0b3b34,#122033)}
.hero img{flex:1;min-width:0;object-fit:cover} .hero div{position:absolute;inset:auto 0 0;padding:4rem 1.5rem 1.2rem;background:linear-gradient(transparent,#000d);color:#fff} .hero em{color:#ddd}
.top4{display:grid;grid-template-columns:repeat(auto-fit,minmax(14rem,1fr));gap:1rem;margin:.8rem 0 1.5rem} .top4 div{border-left:1px solid var(--l);padding-left:.8rem} .top4 em{display:block}
.cols{display:grid;grid-template-columns:minmax(0,1fr) 21rem;gap:2rem} @media(max-width:60rem){.cols{grid-template-columns:minmax(0,1fr)}.hero{height:17rem}.hero h1{font-size:1.5rem}}
.box{background:var(--card);border:1px solid var(--l);border-radius:12px;padding:1rem;margin-bottom:1.2rem;overflow-wrap:anywhere} .lead{border-left:3px solid var(--a)}
ul{padding-left:1.1rem} li{margin-bottom:.6rem} article{border-bottom:1px solid var(--l);padding:.9rem 0;overflow-wrap:anywhere} summary{cursor:pointer;font-size:12px;color:var(--a)}
.nums{display:grid;grid-template-columns:repeat(auto-fit,minmax(11rem,1fr));gap:.8rem;margin:1rem 0} .nums>div{background:var(--card);border:1px solid var(--l);border-radius:10px;padding:.7rem}
.nums strong{display:block;font-size:1.4rem} .up{color:#2fbf71} .down{color:#f0616d} svg{width:100%;height:34px;fill:none;stroke:currentColor;stroke-width:2}
iframe{width:100%;height:85vh;border:0;border-radius:12px} .tv{height:540px;margin-bottom:1rem} .run h2{margin-top:1.5rem;color:var(--a)} [hidden]{display:none!important}
.an{background:var(--card);border-left:3px solid var(--a);border-radius:6px;padding:.6rem .8rem;font-size:13px}
.run article{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:1.5rem} @media(max-width:50rem){.run article{grid-template-columns:minmax(0,1fr)}}
.tone{font-size:12px} .positif{color:#2fbf71} .negatif{color:#f0616d}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(20rem,100%),1fr));gap:1rem;margin:1rem 0} .grid .box{margin:0;overflow-x:auto} .wide{grid-column:1/-1}
table{width:100%;border-collapse:collapse;font-size:13px} td,th{text-align:right;padding:.3rem .4rem;border-bottom:1px solid var(--l)} td:first-child,th:first-child{text-align:left}
.heat{display:flex;flex-wrap:wrap;gap:3px} .tile{min-height:5rem;display:grid;place-content:center;text-align:center;border-radius:4px;color:#fff}
input{font:inherit;width:100%;max-width:30rem;background:var(--card);color:var(--fg);border:1px solid var(--l);border-radius:8px;padding:.5rem .8rem}
.asset b{display:block;font-size:1.05rem} #inds,#groups{margin-bottom:.5rem}
.assets{display:grid;grid-template-columns:repeat(auto-fill,minmax(13rem,1fr));gap:.6rem;margin-bottom:1.2rem}
.asset{background:var(--card);border:1px solid var(--l);border-radius:10px;padding:.7rem} .asset.strong{border-color:currentColor} .asset>div{display:flex;justify-content:space-between;align-items:center;gap:.5rem} .asset b{color:var(--fg)} .asset p{font-size:12px;border-top:1px dashed var(--l);padding-top:.4rem}
.meter{justify-content:flex-start!important;align-items:flex-end!important;gap:3px!important} .meter i{width:5px;background:var(--l);border-radius:1px} .meter i.on{background:currentColor} .meter em{margin-left:auto}
#dirs,#mtabs,#imp,#cats{margin:.5rem 0} .sticky{position:sticky;top:3.4rem;background:var(--bg);padding:.4rem 0;z-index:1}
.scroll{overflow-x:auto} .wk{min-width:44rem} .wk td,.wk th{text-align:left;vertical-align:top;padding:.6rem}
.charts{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(17rem,100%),1fr));gap:.9rem;margin-bottom:1.5rem} .charts.two{grid-template-columns:repeat(auto-fit,minmax(min(30rem,100%),1fr))}
.ch{background:var(--card);border:1px solid var(--l);border-radius:14px;padding:.9rem .9rem 0;overflow:hidden} .ch>small:first-child{display:block} .ch strong{display:block;font-size:1.5rem} .ch svg{display:block;height:6rem;margin:.5rem -.9rem 0;width:calc(100% + 1.8rem)} .ch.big svg{height:15rem} .ch.big strong{font-size:2.4rem}
.bar{display:grid;grid-template-columns:8rem 1fr 4.5rem;gap:.6rem;align-items:center;margin:.25rem 0;font-size:13px} .bar div{position:relative;height:.9rem} .bar i{position:absolute;top:0;bottom:0;border-radius:3px} .bar .pos{left:50%;background:#2fbf71} .bar .neg{right:50%;background:#f0616d}
.lead h2{font-size:2rem;color:var(--a)}
.shocks{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(24rem,100%),1fr));gap:1rem;align-items:start} .shocks .box{margin:0}
.sk{display:grid;grid-template-columns:5.5rem 1.2rem 1fr;gap:.4rem;padding:.35rem 0;border-top:1px solid var(--l);font-size:13px}
.ch{cursor:pointer;transition:transform .2s,border-color .2s} .ch:hover{transform:translateY(-4px);border-color:var(--a)}
#bs{height:20rem;color:var(--a);touch-action:pan-y} #cross{stroke:var(--dim);stroke-width:1}
.draw{fill:none;stroke-dasharray:1;animation:draw 1.4s ease forwards} @keyframes draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}
.bar i{animation:grow .7s ease backwards} @keyframes grow{from{width:0}} .why{display:block;margin:0 0 .5rem 8.6rem}
.ind{display:grid;grid-template-columns:repeat(auto-fill,minmax(9.5rem,1fr));gap:.6rem;margin-bottom:1rem} .ind button{border-radius:12px;text-align:left;white-space:normal;display:block} .ind b,.ind small{display:block;color:inherit} .ind svg{height:2rem}
.map{min-width:52rem;height:auto;fill:none} .map text{fill:var(--fg);stroke:none;font-weight:600} .map foreignObject div{font-size:13px;line-height:1.35;color:var(--dim)} .map rect{fill:var(--card);stroke-width:2} .map .core{stroke:var(--a)} .map g{animation:pop .5s ease backwards} @keyframes pop{from{opacity:0;transform:translateX(-20px)}}
.flow{stroke-width:2.5;stroke-dasharray:8 6;animation:run 1s linear infinite} @keyframes run{to{stroke-dashoffset:-14}}
.gauge{text-align:center} .gauge svg{height:11rem;stroke-width:14} .gauge .needle{stroke:var(--fg);stroke-width:4;transform-origin:100px 100px;transform:rotate(var(--r));animation:swing 1.3s cubic-bezier(.3,1.5,.5,1)} @keyframes swing{from{transform:rotate(-85deg)}}
.stack{display:grid;grid-template-columns:8rem 1fr;gap:.6rem;margin:.4rem 0;font-size:13px} .stack div{display:flex;border-radius:4px;overflow:hidden} .stack i{font-style:normal;text-align:center;color:#fff} i.positif{background:#2fbf71} i.netral{background:#596579} i.negatif{background:#f0616d}
@media(prefers-reduced-motion:reduce){*{animation:none!important}}
</style>
<div class="w head"><div><h1>Hola Bitches</h1><small>thx me latter</small></div><div><small>@@DATE@@</small> <button id="theme">Gelap / terang</button></div></div>
<nav><div class="w row"><button data-v="today">Hari ini</button><button data-v="brief">Briefing lengkap</button><button data-v="market">Pasar</button><button data-v="shock">Shock</button><button data-v="macro">Macro</button><button data-v="outlook">Outlook</button></div></nav>
<main class="w">
<div data-page="today">@@SHORT@@<div class="nums" id="nums"></div><div class="trend">@@TREND@@</div>
<div class="hero">@@COVER@@<div><em>Fokus hari ini</em><h1>@@LEADH@@</h1></div></div><div class="top4">@@TOP@@</div>
<div class="cols"><div>
<div class="box lead"><h2>Sekilas berita utama</h2><p>@@LEADP@@</p>@@LEADS@@<p><b>Liputan:</b> @@COUNT@@</p><ul>@@OLDER@@</ul></div>

<h2>Kabar terkini</h2>@@WIRES@@</div>
<aside>@@ODDS@@<section class="box"><h2>Agenda terdekat</h2><div id="agenda"></div></section></aside></div></div>
<div data-page="brief" class="run"><div class="row"><button data-c="">Semua</button>@@CHIPS@@</div><p><small>Nada dan catatan dibuat otomatis dari kata kunci. Bisa keliru, dan bukan saran investasi.</small></p><div class="nums">@@PULSE@@</div><p><input id="q" type="search" placeholder="Cari judul" aria-label="Cari judul"></p>@@RUN@@</div>
<div data-page="market">@@MARKET@@<h2>Kripto langsung</h2><div class="grid"><div class="box"><h3>Harga antar CEX</h3><div id="cex"></div></div><div class="box"><h3>Hyperliquid</h3><div id="hl"></div></div><div class="box wide"><h3>DEX teramai</h3><div id="dex"></div></div></div></div>
<div data-page="shock"><h2>Correlation shock map</h2><p>Pilih pemicu, lihat rambatannya. Ini kecenderungan historis, bukan jaminan.</p><div class="row" id="trig"></div><div id="shocks"></div></div>
<div data-page="macro"><h2>Setelah data FRED terbaru, aset cenderung ke mana?</h2><p>Pilih satu indikator, atau lihat gabungan semuanya.</p><div id="ind" class="ind"></div><div id="flow"></div></div>
<div data-page="outlook">@@FULL@@<h2>Agenda berikutnya</h2><div id="cal" class="grid"></div></div>
</main>
<script>
const $=s=>[...document.querySelectorAll(s)],id=x=>document.getElementById(x),done={};
let cat='';
const get=()=>{try{return localStorage.getItem('light')}catch(e){}};
document.documentElement.classList.toggle('light',get()==='1');
const IDX=@@IDX@@,BN='https://data-api.binance.vision/api/v3/';
const J=async(u,o)=>{const r=await fetch(u,o);if(!r.ok)throw 0;return r.json()};
const esc=t=>String(t).replace(/[&<>"]/g,c=>`&#${c.charCodeAt(0)};`);
const n=(x,d=2)=>Number(x).toLocaleString('en-US',{maximumFractionDigits:d});
const big=x=>Intl.NumberFormat('en-US',{notation:'compact'}).format(x);
const pc=x=>`<span class="${x<0?'down':'up'}">${x>0?'+':''}${(+x).toFixed(2)}%</span>`;
const table=(h,r)=>r.length?`<table><tr>${h.map(x=>`<th>${x}</th>`).join('')}</tr>${r.map(x=>`<tr>${x.map(y=>`<td>${y}</td>`).join('')}</tr>`).join('')}</table>`:'<small>Data belum bisa dimuat.</small>';
function card(name,price,ch,p,note){
 const lo=Math.min(...p),w=Math.max(...p)-lo||1,pts=p.map((y,i)=>`${i/(p.length-1)*100},${32-(y-lo)/w*30}`).join(' ');
 return `<div class="${ch<0?'down':'up'}"><small>${name}</small><strong>${n(price)}</strong>${pc(ch)}<svg viewBox="0 0 100 34" preserveAspectRatio="none"><polyline vector-effect="non-scaling-stroke" points="${pts}"/></svg><small>${note}</small></div>`;
}
async function prices(){
 const out=IDX.map(x=>card(x[0],x[1],x[2],x[3],'Saat situs diperbarui, Yahoo Finance'));
 for(const c of ['BTC','SOL'])try{
  const [t,k]=await Promise.all([J(`${BN}ticker/24hr?symbol=${c}USDT`),J(`${BN}klines?symbol=${c}USDT&interval=1h&limit=48`)]);
  out.push(card(c,t.lastPrice,+t.priceChangePercent,k.map(x=>+x[4]),'Langsung, Binance'));
 }catch(e){out.push(`<div><small>${c}</small><br>Belum bisa dimuat</div>`)}
 id('nums').innerHTML=out.join('');
}
async function cex(){
 const src=[c=>J(`${BN}ticker/price?symbol=${c}USDT`).then(d=>+d.price),
  c=>J(`https://www.okx.com/api/v5/market/ticker?instId=${c}-USDT`).then(d=>+d.data[0].last),
  c=>J(`https://api.bybit.com/v5/market/tickers?category=spot&symbol=${c}USDT`).then(d=>+d.result.list[0].lastPrice),
  c=>J(`https://api.exchange.coinbase.com/products/${c}-USD/ticker`).then(d=>+d.price)];
 const rows=await Promise.all(['BTC','ETH','SOL'].map(async c=>{
  const p=(await Promise.allSettled(src.map(f=>f(c)))).map(r=>r.value),ok=p.filter(Boolean);
  return [c,...p.map(x=>x?n(x):'-'),ok.length>1?((Math.max(...ok)/Math.min(...ok)-1)*100).toFixed(3)+'%':'-'];
 }));
 id('cex').innerHTML=table(['Koin','Binance','OKX','Bybit','Coinbase (USD)','Selisih'],rows);
}
async function dex(){
 try{
  const [meta,ctx]=await J('https://api.hyperliquid.xyz/info',{method:'POST',headers:{'Content-Type':'application/json'},body:'{"type":"metaAndAssetCtxs"}'});
  const l=meta.universe.map((u,i)=>({c:u.name,...ctx[i]})).sort((a,b)=>b.dayNtlVlm-a.dayNtlVlm).slice(0,10);
  id('hl').innerHTML=table(['Perp','Harga','24j','Funding/jam','OI'],l.map(x=>[esc(x.c),n(x.markPx,4),pc((x.markPx/x.prevDayPx-1)*100),(x.funding*100).toFixed(4)+'%','$'+big(x.openInterest*x.markPx)]));
 }catch(e){id('hl').innerHTML=table([],[])}
 const res=await Promise.allSettled(['SOL/USDC','WETH/USDC','WBTC/USDC'].map(q=>J('https://api.dexscreener.com/latest/dex/search?q='+q)));
 const pairs=res.flatMap(r=>r.value?.pairs||[]).filter(p=>p.liquidity?.usd>1e6).sort((a,b)=>b.volume.h24-a.volume.h24).slice(0,12);
 id('dex').innerHTML=table(['Pasangan','DEX / chain','Harga USD','24j','Volume','Likuiditas'],pairs.map(p=>[`<a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.baseToken.symbol)}/${esc(p.quoteToken.symbol)}</a>`,esc(p.dexId+' / '+p.chainId),n(p.priceUsd),pc(p.priceChange?.h24||0),'$'+big(p.volume.h24),'$'+big(p.liquidity.usd)]));
}
const EV_FOMC = [
  {date:'2026-01-28',time:'19:00',name:'FOMC Rate Decision',flag:'🇺🇸'},
  {date:'2026-03-18',time:'18:00',name:'FOMC Rate Decision',flag:'🇺🇸',sep:true},
  {date:'2026-04-29',time:'18:00',name:'FOMC Rate Decision',flag:'🇺🇸'},
  {date:'2026-06-17',time:'18:00',name:'FOMC Rate Decision',flag:'🇺🇸',sep:true},
  {date:'2026-07-29',time:'18:00',name:'FOMC Rate Decision',flag:'🇺🇸'},
  {date:'2026-09-16',time:'18:00',name:'FOMC Rate Decision',flag:'🇺🇸',sep:true},
  {date:'2026-10-28',time:'18:00',name:'FOMC Rate Decision',flag:'🇺🇸'},
  {date:'2026-12-09',time:'19:00',name:'FOMC Rate Decision',flag:'🇺🇸',sep:true},
  {date:'2027-01-27',time:'19:00',name:'FOMC Rate Decision',flag:'🇺🇸'},
  {date:'2027-03-17',time:'18:00',name:'FOMC Rate Decision',flag:'🇺🇸',sep:true},
];
const EV_ECB = [
  {date:'2026-01-25',time:'13:15',name:'ECB Rate Decision',flag:'🇪🇺'},
  {date:'2026-03-19',time:'13:15',name:'ECB Rate Decision',flag:'🇪🇺'},
  {date:'2026-04-30',time:'12:15',name:'ECB Rate Decision',flag:'🇪🇺'},
  {date:'2026-06-11',time:'12:15',name:'ECB Rate Decision',flag:'🇪🇺'},
  {date:'2026-07-23',time:'12:15',name:'ECB Rate Decision',flag:'🇪🇺'},
  {date:'2026-09-10',time:'12:15',name:'ECB Rate Decision',flag:'🇪🇺'},
  {date:'2026-10-29',time:'13:15',name:'ECB Rate Decision',flag:'🇪🇺'},
  {date:'2026-12-17',time:'13:15',name:'ECB Rate Decision',flag:'🇪🇺'},
];
const EV_BOE = [
  {date:'2026-02-05',time:'12:00',name:'BOE Rate Decision',flag:'🇬🇧'},
  {date:'2026-03-19',time:'12:00',name:'BOE Rate Decision',flag:'🇬🇧'},
  {date:'2026-04-30',time:'11:00',name:'BOE Rate Decision',flag:'🇬🇧'},
  {date:'2026-06-18',time:'11:00',name:'BOE Rate Decision',flag:'🇬🇧'},
  {date:'2026-07-30',time:'11:00',name:'BOE Rate Decision',flag:'🇬🇧'},
  {date:'2026-09-17',time:'11:00',name:'BOE Rate Decision',flag:'🇬🇧'},
  {date:'2026-11-05',time:'12:00',name:'BOE Rate Decision',flag:'🇬🇧'},
  {date:'2026-12-17',time:'12:00',name:'BOE Rate Decision',flag:'🇬🇧'},
];
const EV_SNB = [
  {date:'2026-03-19',time:'08:30',name:'SNB Rate Decision',flag:'🇨🇭'},
  {date:'2026-06-18',time:'07:30',name:'SNB Rate Decision',flag:'🇨🇭'},
  {date:'2026-09-24',time:'07:30',name:'SNB Rate Decision',flag:'🇨🇭'},
  {date:'2026-12-10',time:'08:30',name:'SNB Rate Decision',flag:'🇨🇭'},
];
const EV_BOJ = [
  {date:'2026-01-23',time:'03:00',name:'BOJ Rate Decision',flag:'🇯🇵'},
  {date:'2026-03-19',time:'03:00',name:'BOJ Rate Decision',flag:'🇯🇵'},
  {date:'2026-04-28',time:'03:00',name:'BOJ Rate Decision',flag:'🇯🇵'},
  {date:'2026-06-16',time:'03:00',name:'BOJ Rate Decision',flag:'🇯🇵'},
  {date:'2026-07-31',time:'03:00',name:'BOJ Rate Decision',flag:'🇯🇵'},
  {date:'2026-09-18',time:'03:00',name:'BOJ Rate Decision',flag:'🇯🇵'},
  {date:'2026-10-30',time:'03:00',name:'BOJ Rate Decision',flag:'🇯🇵'},
  {date:'2026-12-18',time:'03:00',name:'BOJ Rate Decision',flag:'🇯🇵'},
];
const EV_RBA = [
  {date:'2026-02-03',time:'03:30',name:'RBA Rate Decision',flag:'🇦🇺'},
  {date:'2026-03-17',time:'03:30',name:'RBA Rate Decision',flag:'🇦🇺'},
  {date:'2026-05-05',time:'04:30',name:'RBA Rate Decision',flag:'🇦🇺'},
  {date:'2026-06-16',time:'04:30',name:'RBA Rate Decision',flag:'🇦🇺'},
  {date:'2026-08-11',time:'04:30',name:'RBA Rate Decision',flag:'🇦🇺'},
  {date:'2026-09-29',time:'04:30',name:'RBA Rate Decision',flag:'🇦🇺'},
  {date:'2026-11-03',time:'03:30',name:'RBA Rate Decision',flag:'🇦🇺'},
  {date:'2026-12-08',time:'03:30',name:'RBA Rate Decision',flag:'🇦🇺'},
];
const EV_BOC = [
  {date:'2026-01-28',time:'14:45',name:'BOC Rate Decision',flag:'🇨🇦'},
  {date:'2026-03-18',time:'13:45',name:'BOC Rate Decision',flag:'🇨🇦'},
  {date:'2026-04-29',time:'13:45',name:'BOC Rate Decision',flag:'🇨🇦'},
  {date:'2026-06-10',time:'13:45',name:'BOC Rate Decision',flag:'🇨🇦'},
  {date:'2026-07-15',time:'13:45',name:'BOC Rate Decision',flag:'🇨🇦'},
  {date:'2026-09-02',time:'13:45',name:'BOC Rate Decision',flag:'🇨🇦'},
  {date:'2026-10-28',time:'13:45',name:'BOC Rate Decision',flag:'🇨🇦'},
  {date:'2026-12-09',time:'14:45',name:'BOC Rate Decision',flag:'🇨🇦'},
];
const EV_NFP = [
  {date:'2026-01-09',time:'13:30',name:'Nonfarm Payrolls (NFP)',flag:'🇺🇸'},
  {date:'2026-02-06',time:'13:30',name:'Nonfarm Payrolls (NFP)',flag:'🇺🇸'},
  {date:'2026-03-06',time:'13:30',name:'Nonfarm Payrolls (NFP)',flag:'🇺🇸'},
  {date:'2026-04-03',time:'12:30',name:'Nonfarm Payrolls (NFP)',flag:'🇺🇸'},
  {date:'2026-05-08',time:'12:30',name:'Nonfarm Payrolls (NFP)',flag:'🇺🇸'},
  {date:'2026-06-05',time:'12:30',name:'Nonfarm Payrolls (NFP)',flag:'🇺🇸'},
  {date:'2026-07-02',time:'12:30',name:'Nonfarm Payrolls (NFP)',flag:'🇺🇸'},
  {date:'2026-08-07',time:'12:30',name:'Nonfarm Payrolls (NFP)',flag:'🇺🇸'},
  {date:'2026-09-04',time:'12:30',name:'Nonfarm Payrolls (NFP)',flag:'🇺🇸'},
  {date:'2026-10-02',time:'12:30',name:'Nonfarm Payrolls (NFP)',flag:'🇺🇸'},
  {date:'2026-11-06',time:'13:30',name:'Nonfarm Payrolls (NFP)',flag:'🇺🇸'},
  {date:'2026-12-04',time:'13:30',name:'Nonfarm Payrolls (NFP)',flag:'🇺🇸'},
];
const EV_CPI = [
  {date:'2026-01-13',time:'13:30',name:'US CPI (Inflation)',flag:'🇺🇸'},
  {date:'2026-02-11',time:'13:30',name:'US CPI (Inflation)',flag:'🇺🇸'},
  {date:'2026-03-11',time:'12:30',name:'US CPI (Inflation)',flag:'🇺🇸'},
  {date:'2026-04-10',time:'12:30',name:'US CPI (Inflation)',flag:'🇺🇸'},
  {date:'2026-05-12',time:'12:30',name:'US CPI (Inflation)',flag:'🇺🇸'},
  {date:'2026-06-10',time:'12:30',name:'US CPI (Inflation)',flag:'🇺🇸'},
  {date:'2026-07-14',time:'12:30',name:'US CPI (Inflation)',flag:'🇺🇸'},
  {date:'2026-08-12',time:'12:30',name:'US CPI (Inflation)',flag:'🇺🇸'},
  {date:'2026-09-11',time:'12:30',name:'US CPI (Inflation)',flag:'🇺🇸'},
  {date:'2026-10-14',time:'12:30',name:'US CPI (Inflation)',flag:'🇺🇸'},
  {date:'2026-11-10',time:'13:30',name:'US CPI (Inflation)',flag:'🇺🇸'},
  {date:'2026-12-10',time:'13:30',name:'US CPI (Inflation)',flag:'🇺🇸'},
];
const EV_PPI = [
  {date:'2026-01-14',time:'13:30',name:'US PPI (Producer Prices)',flag:'🇺🇸'},
  {date:'2026-02-12',time:'13:30',name:'US PPI (Producer Prices)',flag:'🇺🇸'},
  {date:'2026-03-12',time:'12:30',name:'US PPI (Producer Prices)',flag:'🇺🇸'},
  {date:'2026-04-14',time:'12:30',name:'US PPI (Producer Prices)',flag:'🇺🇸'},
  {date:'2026-05-13',time:'12:30',name:'US PPI (Producer Prices)',flag:'🇺🇸'},
  {date:'2026-06-11',time:'12:30',name:'US PPI (Producer Prices)',flag:'🇺🇸'},
  {date:'2026-07-15',time:'12:30',name:'US PPI (Producer Prices)',flag:'🇺🇸'},
  {date:'2026-08-13',time:'12:30',name:'US PPI (Producer Prices)',flag:'🇺🇸'},
  {date:'2026-09-10',time:'12:30',name:'US PPI (Producer Prices)',flag:'🇺🇸'},
  {date:'2026-10-15',time:'12:30',name:'US PPI (Producer Prices)',flag:'🇺🇸'},
  {date:'2026-11-13',time:'13:30',name:'US PPI (Producer Prices)',flag:'🇺🇸'},
  {date:'2026-12-15',time:'13:30',name:'US PPI (Producer Prices)',flag:'🇺🇸'},
];
const EV_PCE = [
  {date:'2026-01-29',time:'13:30',name:'US Core PCE (Fed favorite)',flag:'🇺🇸'},
  {date:'2026-02-26',time:'13:30',name:'US Core PCE (Fed favorite)',flag:'🇺🇸'},
  {date:'2026-03-27',time:'12:30',name:'US Core PCE (Fed favorite)',flag:'🇺🇸'},
  {date:'2026-04-30',time:'12:30',name:'US Core PCE (Fed favorite)',flag:'🇺🇸'},
  {date:'2026-05-28',time:'12:30',name:'US Core PCE (Fed favorite)',flag:'🇺🇸'},
  {date:'2026-06-25',time:'12:30',name:'US Core PCE (Fed favorite)',flag:'🇺🇸'},
  {date:'2026-07-30',time:'12:30',name:'US Core PCE (Fed favorite)',flag:'🇺🇸'},
  {date:'2026-08-26',time:'12:30',name:'US Core PCE (Fed favorite)',flag:'🇺🇸'},
  {date:'2026-09-30',time:'12:30',name:'US Core PCE (Fed favorite)',flag:'🇺🇸'},
  {date:'2026-10-29',time:'12:30',name:'US Core PCE (Fed favorite)',flag:'🇺🇸'},
  {date:'2026-11-25',time:'13:30',name:'US Core PCE (Fed favorite)',flag:'🇺🇸'},
  {date:'2026-12-23',time:'13:30',name:'US Core PCE (Fed favorite)',flag:'🇺🇸'},
];
const EV_RETAIL = [
  {date:'2026-01-15',time:'13:30',name:'US Retail Sales',flag:'🇺🇸'},
  {date:'2026-02-17',time:'13:30',name:'US Retail Sales',flag:'🇺🇸'},
  {date:'2026-03-16',time:'12:30',name:'US Retail Sales',flag:'🇺🇸'},
  {date:'2026-04-16',time:'12:30',name:'US Retail Sales',flag:'🇺🇸'},
  {date:'2026-05-14',time:'12:30',name:'US Retail Sales',flag:'🇺🇸'},
  {date:'2026-06-17',time:'12:30',name:'US Retail Sales',flag:'🇺🇸'},
  {date:'2026-07-16',time:'12:30',name:'US Retail Sales',flag:'🇺🇸'},
  {date:'2026-08-14',time:'12:30',name:'US Retail Sales',flag:'🇺🇸'},
  {date:'2026-09-16',time:'12:30',name:'US Retail Sales',flag:'🇺🇸'},
  {date:'2026-10-15',time:'12:30',name:'US Retail Sales',flag:'🇺🇸'},
  {date:'2026-11-17',time:'13:30',name:'US Retail Sales',flag:'🇺🇸'},
  {date:'2026-12-16',time:'13:30',name:'US Retail Sales',flag:'🇺🇸'},
];
const ALL_SCHEDULED = [].concat(EV_FOMC,EV_ECB,EV_BOE,EV_SNB,EV_BOJ,EV_RBA,EV_BOC,EV_NFP,EV_CPI,EV_PPI,EV_PCE,EV_RETAIL);

const REM_PRIORITY = ['Initial Jobless Claims','Nonfarm Payrolls (NFP)','US CPI (Inflation)',
  'FOMC Rate Decision','ECB Rate Decision','BOE Rate Decision','SNB Rate Decision',
  'BOJ Rate Decision','RBA Rate Decision','BOC Rate Decision','US PPI (Producer Prices)',
  'US Core PCE (Fed favorite)','US Retail Sales','Options Expiry (Bulanan)'];

function remDateOnly(d){ return new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate())); }
function remDaysBetween(a,b){ return Math.round((remDateOnly(b)-remDateOnly(a))/86400000); }

function nextJoblessClaims(fromUTCMidnight){
  const d = new Date(fromUTCMidnight);
  const diff = (4 - d.getUTCDay() + 7) % 7;
  d.setUTCDate(d.getUTCDate() + diff);
  return d;
}
function lastFridayOfMonth(year, monthIndex0){
  const d = new Date(Date.UTC(year, monthIndex0+1, 0));
  const back = (d.getUTCDay() - 5 + 7) % 7;
  d.setUTCDate(d.getUTCDate() - back);
  return d;
}
function nextOptionsExpiry(fromUTCMidnight){
  let y = fromUTCMidnight.getUTCFullYear(), m = fromUTCMidnight.getUTCMonth();
  let cand = lastFridayOfMonth(y,m);
  if(remDateOnly(cand) < remDateOnly(fromUTCMidnight)){
    m += 1; if(m>11){ m=0; y+=1; }
    cand = lastFridayOfMonth(y,m);
  }
  return cand;
}


function calendar(){
 const now=new Date(),t0=Date.UTC(now.getUTCFullYear(),now.getUTCMonth(),now.getUTCDate());
 const all=ALL_SCHEDULED.map(x=>({...x,d:new Date(`${x.date}T${x.time}:00Z`)}));
 all.push({name:'Initial Jobless Claims',flag:'🇺🇸',d:nextJoblessClaims(new Date(t0))},{name:'Options Expiry (bulanan)',flag:'📈',d:nextOptionsExpiry(new Date(t0))});
 const up=all.filter(x=>x.d>=t0).sort((a,b)=>a.d-b.d).slice(0,6);
 const html=up.map(x=>`<div class="box"><small>${x.d.toLocaleDateString('id-ID',{timeZone:'UTC',dateStyle:'medium'})}</small><br><b>${x.flag} ${esc(x.name)}</b></div>`).join('');
 id('cal').innerHTML=html;id('agenda').innerHTML=html;
}
const SHOCKS=[
  {emoji:'🏅',title:'GOLD Naik',sub:'XAU/USD rallies',dir:'up',
   ctx:'Gold naik biasanya karena: (1) real yield turun, (2) USD melemah, atau (3) risk-off / geopolitical stress. Masing-masing punya ripple effect berbeda tapi pattern umum bisa dipegang.',
   chain:[{a:'USDJPY',d:'dn',w:'Dollar melemah → JPY menguat → USDJPY turun'},{a:'DXY',d:'dn',w:'Gold & DXY biasanya inverse: dollar lemah = gold kuat'},{a:'BTC',d:'up',w:'Real yield turun → gold & BTC diuntungkan sebagai "hard money"'},{a:'SILVER',d:'up',w:'Silver ikuti gold, tapi multiplier lebih besar'},{a:'US10Y',d:'dn',w:'Real yield turun (penyebab utama gold naik) → 10Y yield turun'},{a:'SPY/QQQ',d:'neutral',w:'Mixed: jika gold naik karena risk-off, equities turun; jika karena USD lemah, equities bisa naik'}]},
  {emoji:'💵',title:'DXY Naik',sub:'Dollar Strengthens',dir:'up',
   ctx:'"Dollar Wrecking Ball" — DXY naik menekan hampir semua aset yang dihargai dalam USD. Sinyal risk-off paling broad di pasar global.',
   chain:[{a:'GOLD',d:'dn',w:'Gold dihargai USD → dollar kuat = gold mahal bagi pembeli non-USD'},{a:'BTC/ETH',d:'dn',w:'Crypto juga dihargai USD + DXY naik = risk-off mood'},{a:'OIL',d:'dn',w:'Oil dihargai USD → lebih mahal bagi pembeli luar AS'},{a:'EURUSD',d:'dn',w:'Pair ini langsung inverse DXY — korelasi -2, paling kuat'},{a:'AUDUSD',d:'dn',w:'AUD = risk currency → DXY naik + risk-off = double pressure'},{a:'USDJPY',d:'up',w:'USD menguat terhadap JPY → USDJPY naik'}]},
  {emoji:'😱',title:'VIX Naik',sub:'Fear Index Spikes',dir:'up',
   ctx:'"Fear Mode" — semua investor mode survive. Pattern paling konsisten: risk currencies dijual, safe havens dibeli. Pair yang paling gerak adalah cross antara risk vs safe haven.',
   chain:[{a:'AUDJPY',d:'dn',w:'AUD (risk) dijual + JPY (safe haven) dibeli = turun paling kuat dari semua pair'},{a:'AUDCHF',d:'dn',w:'Same logic: AUD dijual, CHF dibeli → double whammy'},{a:'GOLD',d:'up',w:'Classic safe haven: saat semua dijual, gold dibeli'},{a:'BTC/ALT',d:'dn',w:'Crypto = risk asset paling high-beta → dijual pertama'},{a:'USDJPY',d:'dn',w:'JPY dibeli kuat sebagai safe haven → USDJPY turun tajam'},{a:'COPPER',d:'dn',w:'Copper = barometer ekonomi → fear naik = demand outlook crash'}]},
  {emoji:'📈',title:'US10Y Naik',sub:'Treasury Yield Rises',dir:'up',
   ctx:'"Higher for Longer" — 10Y yield naik artinya inflasi expectations naik atau ekonomi kuat. Dampaknya beda tergantung penyebab tapi ada core patterns.',
   chain:[{a:'GOLD',d:'dn',w:'Real yield naik → opportunity cost memegang gold naik → gold turun. Korelasi terkuat.'},{a:'QQQ',d:'dn',w:'Growth stocks: future earnings di-discount lebih besar saat rate naik'},{a:'USDJPY',d:'up',w:'Diferensial rate US vs Japan melebar → USDJPY naik kuat'},{a:'BTC',d:'dn',w:'Higher rates = competition for capital → BTC "zero yield" kurang menarik'},{a:'EURUSD',d:'dn',w:'US yield lebih menarik → USD diperkuat → EURUSD turun'},{a:'USDCHF',d:'up',w:'US yield lebih tinggi dari Swiss yield → USD lebih menarik'}]},
  {emoji:'🏦',title:'Fed Rate Naik',sub:'FOMC Hike',dir:'up',
   ctx:'"Don\'t Fight the Fed" — sinyal paling langsung dan kuat. Saat Fed hike, semua asset class bergerak serentak dan cepat.',
   chain:[{a:'BTC/ALT',d:'dn',w:'Crypto: tidak ada yield + high risk premium → semua dijual'},{a:'EURUSD',d:'dn',w:'Rate differential melebar: US rates > ECB → USD dominan'},{a:'USDJPY',d:'up',w:'Japan hampir tidak pernah hike → diferensial melebar → USDJPY naik kuat'},{a:'QQQ',d:'dn',w:'Tech/growth stocks: valuasi future cash flows hancur'},{a:'GOLD',d:'dn',w:'Rate naik → USD kuat + real yield naik → double pressure gold'},{a:'USDCAD',d:'up',w:'Jika BOC tidak ikuti Fed → USDCAD naik'}]},
  {emoji:'🔩',title:'COPPER Naik',sub:'"Dr. Copper" Rallies',dir:'up',
   ctx:'"Dr. Copper" punya PhD di economics karena bisa prediksi arah ekonomi global. Copper naik = demand industri real meningkat, bukan hanya sentiment.',
   chain:[{a:'AUDUSD',d:'up',w:'Australia eksportir copper terbesar → AUD langsung naik saat copper naik'},{a:'AUDJPY',d:'up',w:'AUD naik + JPY melemah (risk-on) → AUDJPY naik kuat'},{a:'EURAUD',d:'dn',w:'AUD outperform → EURAUD turun (denominator AUD menguat)'},{a:'OIL',d:'up',w:'Copper naik = global growth kuat = demand energi naik'},{a:'SPY/QQQ',d:'up',w:'Ekonomi sehat → earnings bagus → equities naik'},{a:'GOLD',d:'dn',w:'Copper naik = risk-on = keluar dari safe haven ke risk assets'}]},
  {emoji:'🏛️',title:'Fed QE (WALCL Naik)',sub:'Balance Sheet Expansion',dir:'up',
   ctx:'"Printer Goes Brrr" — kondisi paling bullish untuk semua risk assets. Likuiditas banjir mencari return.',
   chain:[{a:'BTC',d:'up',w:'BTC paling sensitif terhadap likuiditas global — rally besar biasanya follow QE'},{a:'GOLD',d:'up',w:'QE = inflasi expectations naik = gold naik sebagai hedge'},{a:'AUDJPY',d:'up',w:'Risk-on → carry trades aktif → AUD naik vs JPY'},{a:'AUDCHF',d:'up',w:'AUD naik, CHF (safe haven) melemah saat likuiditas banjir'},{a:'SPY/QQQ',d:'up',w:'Equities rally kuat — QE = bull market equities secara historis'},{a:'USDJPY',d:'dn',w:'USD melemah karena supply USD meningkat → USDJPY turun'}]},
  {emoji:'⚡',title:'NFP Beat',sub:'Jobs Stronger Than Expected',dir:'up',
   ctx:'"Hot Jobs = Hot Dollar" — NFP adalah event terbesar di FX setiap bulan. Beat ekspektasi → pasar prediksi Fed hawkish.',
   chain:[{a:'DXY',d:'up',w:'Ekonomi kuat → Fed hawkish → USD langsung menguat'},{a:'USDJPY',d:'up',w:'USD kuat + Japan tidak hike rate → USDJPY spike'},{a:'GOLD',d:'dn',w:'USD kuat + rate expectations naik → gold tertekan'},{a:'BTC',d:'dn',w:'"Fed tidak akan pivot" → crypto turun'},{a:'AUDUSD',d:'dn',w:'USD menguat → AUD turun terhadap USD'},{a:'SPY',d:'neutral',w:'Mixed: ekonomi kuat = earnings bagus, tapi rate naik = valuasi tertekan'}]},
  {emoji:'🛢️',title:'OIL Naik',sub:'WTI/Brent Rally',dir:'up',
   ctx:'"Black Gold Effect" — oil naik punya efek berbeda per negara: eksportir (CAD) untung, importir (JP) rugi.',
   chain:[{a:'USDCAD',d:'dn',w:'Canada eksportir oil → CAD menguat → USDCAD turun'},{a:'CADJPY',d:'up',w:'CAD (oil) menguat + JPY (importir oil) melemah → CADJPY naik'},{a:'USDJPY',d:'up',w:'Japan importir oil terbesar → trade deficit naik → JPY melemah'},{a:'AUDUSD',d:'up',w:'Australia eksportir energy komoditas → AUD ikut naik'},{a:'CPI',d:'up',w:'Oil naik = tekanan inflasi → Fed terpaksa stay hawkish lebih lama'},{a:'SPY',d:'neutral',w:'Tergantung penyebab: demand-driven = bagus; supply-shock = buruk'}]},
  {emoji:'🇨🇳',title:'China PMI Lemah',sub:'China Slowdown Signal',dir:'dn',
   ctx:'"China is the Demand Engine" — China konsumen terbesar hampir semua komoditas. Slowdown China = demand turun = ripple ke seluruh dunia.',
   chain:[{a:'COPPER',d:'dn',w:'China konsumsi ~50% copper dunia → PMI lemah → copper crash'},{a:'AUDUSD',d:'dn',w:'Australia 30%+ ekspor ke China → AUD langsung turun'},{a:'OIL',d:'dn',w:'China konsumen oil terbesar → demand outlook turun'},{a:'EURJPY',d:'dn',w:'Global risk-off → JPY dibeli sebagai safe haven'},{a:'GOLD',d:'up',w:'Slowdown = resesi risk = safe haven buying'},{a:'IRON',d:'dn',w:'Iron ore hampir 100% demand dari China → crash'}]},
  {emoji:'🇯🇵',title:'BOJ Hawkish',sub:'Japan Rate Hike Surprise',dir:'up',
   ctx:'"Yen Nuke" — BOJ unexpectedly hawkish bisa trigger carry trade unwinding global. Efek sangat besar dan cepat karena yen carry trade sangat masif.',
   chain:[{a:'USDJPY',d:'dn',w:'JPY menguat drastis → USDJPY bisa turun 200-400 pips dalam menit'},{a:'AUDJPY',d:'dn',w:'Carry trade unwinding → pair vs JPY semua crash serentak'},{a:'CADJPY',d:'dn',w:'Sama: semua carry trade vs JPY dijual serentak'},{a:'BTC/ALT',d:'dn',w:'Carry unwind = massive deleveraging = semua risk assets dijual'},{a:'SPY',d:'dn',w:'Global risk-off saat yen carry unwind → equities AS tertekan'},{a:'GOLD',d:'up',w:'Safe haven bid naik saat volatilitas melonjak'}]},
  {emoji:'📊',title:'CPI Beat',sub:'Inflation Surprise Higher',dir:'up',
   ctx:'"Sticky Inflation" — inflasi beat = Fed tidak bisa pivot = "higher for longer" semakin mungkin.',
   chain:[{a:'DXY',d:'up',w:'Inflasi tinggi → Fed hawkish → USD menguat'},{a:'USDJPY',d:'up',w:'US hawkish vs Japan dovish → diferensial melebar'},{a:'GOLD',d:'neutral',w:'Short-term: naik sebagai hedge. Medium-term: turun jika rate naik'},{a:'BTC',d:'dn',w:'No pivot expected → BTC tertekan'},{a:'SPY/QQQ',d:'dn',w:'Inflasi sticky → P/E compression → growth stocks turun'},{a:'EURUSD',d:'dn',w:'USD kuat → EUR tertekan'}]},
];

const SERIES=@@SERIES@@,FD=@@FRED@@;
const IND_GROUPS=[
  {id:'crypto',label:'Crypto',inds:[
    {id:'TOTAL',desc:'Total crypto mkt cap naik'},
    {id:'TOTAL2',desc:'Crypto ex-BTC naik'},
    {id:'TOTAL3',desc:'Crypto ex-BTC & ETH naik'},
    {id:'OTHERS',desc:'Alt caps naik'},
    {id:'OTHERS.D',desc:'Alt dominance naik'},
  ]},
  {id:'fxsent',label:'FX & Sentiment',inds:[
    {id:'DXY',desc:'Dollar Index (DXY) naik'},
    {id:'VIX',desc:'Fear gauge (VIX) naik'},
    {id:'MOVE',desc:'Bond volatility (MOVE) naik'},
  ]},
  {id:'bonds',label:'Bonds',inds:[
    {id:'US02Y',desc:'US 2Y yield naik'},
    {id:'US10Y',desc:'US 10Y yield naik'},
  ]},
  {id:'macro',label:'Macro / Fed',inds:[
    {id:'WALCL',desc:'Fed balance sheet naik'},
    {id:'RRPONTSY',desc:'Reverse repo naik'},
    {id:'PCEPILFE',desc:'Core PCE naik'},
    {id:'CPIAUCSL',desc:'CPI naik'},
    {id:'WTREGEN',desc:'Treasury reserves naik'},
    {id:'UNRATE',desc:'Unemployment naik'},
    {id:'FEDFUNDS',desc:'Fed funds rate naik'},
    {id:'M2SL',desc:'M2 money supply naik'},
    {id:'GDPC1',desc:'Real GDP naik'},
    {id:'RECPROUS',desc:'Recession probability naik'},
    {id:'T5YIE',desc:'5Y breakeven inflation naik'},
    {id:'HG1',desc:'Copper futures naik'},
  ]},
];

const C={
  'TOTAL':{BTC:2,ETH:2,ALT:2},
  'TOTAL2':{BTC:0,ETH:2,ALT:2},
  'TOTAL3':{BTC:0,ETH:0,ALT:2},
  'OTHERS':{BTC:-1,ETH:0,ALT:2},
  'OTHERS.D':{BTC:-1,ETH:0,ALT:2},
  'DXY':{BTC:-1,ETH:-1,ALT:-1,GOLD:-2,SILVER:-1,OIL:-1,COPPER:-1,EURUSD:-2,USDJPY:1,EURJPY:0,EURAUD:1,AUDJPY:-1,CADJPY:-1,EURCAD:0,AUDCAD:0,AUDUSD:-2,GBPCAD:0,USDCAD:1,GBPUSD:-1,EURGBP:0,USDCHF:1,NZDJPY:-1,AUDCHF:-2,AUDNZD:0,CHFJPY:0,EURCHF:0,EURNZD:1,GBPAUD:1,SPY:0,QQQ:-1},
  'VIX':{BTC:-2,ETH:-2,ALT:-2,GOLD:1,SILVER:0,OIL:-1,COPPER:-2,EURUSD:-1,USDJPY:-2,EURJPY:-2,EURAUD:1,AUDJPY:-2,CADJPY:-2,EURCAD:1,AUDCAD:-1,AUDUSD:-1,GBPCAD:-1,USDCAD:1,GBPUSD:-1,EURGBP:1,USDCHF:-1,NZDJPY:-2,AUDCHF:-2,AUDNZD:0,CHFJPY:-1,EURCHF:-1,EURNZD:1,GBPAUD:1,SPY:-2,QQQ:-2},
  'MOVE':{BTC:-1,ETH:-1,ALT:-1,GOLD:0,SILVER:-1,OIL:-1,COPPER:-1,EURUSD:-1,USDJPY:0,EURJPY:-1,EURAUD:0,AUDJPY:-1,CADJPY:-1,EURCAD:0,AUDCAD:-1,AUDUSD:-1,GBPCAD:-1,USDCAD:1,GBPUSD:-1,EURGBP:0,USDCHF:0,NZDJPY:-1,AUDCHF:-1,AUDNZD:0,CHFJPY:0,EURCHF:-1,EURNZD:0,GBPAUD:0,SPY:-1,QQQ:-1},
  'US02Y':{BTC:-1,ETH:-1,ALT:-1,GOLD:-1,SILVER:-1,OIL:0,COPPER:0,EURUSD:-2,USDJPY:2,EURJPY:1,EURAUD:1,AUDJPY:1,CADJPY:1,EURCAD:-1,AUDCAD:-1,AUDUSD:-1,GBPCAD:-1,USDCAD:1,GBPUSD:-1,EURGBP:0,USDCHF:2,NZDJPY:1,AUDCHF:-1,AUDNZD:0,CHFJPY:1,EURCHF:1,EURNZD:0,GBPAUD:0,SPY:-1,QQQ:-2},
  'US10Y':{BTC:-1,ETH:-1,ALT:-1,GOLD:-2,SILVER:-1,OIL:0,COPPER:0,EURUSD:-1,USDJPY:2,EURJPY:1,EURAUD:0,AUDJPY:1,CADJPY:1,EURCAD:-1,AUDCAD:-1,AUDUSD:-1,GBPCAD:0,USDCAD:1,GBPUSD:-1,EURGBP:0,USDCHF:1,NZDJPY:1,AUDCHF:-1,AUDNZD:0,CHFJPY:1,EURCHF:0,EURNZD:0,GBPAUD:0,SPY:-1,QQQ:-2},
  'WALCL':{BTC:2,ETH:2,ALT:2,GOLD:2,SILVER:2,OIL:1,COPPER:1,EURUSD:1,USDJPY:-1,EURJPY:1,EURAUD:-1,AUDJPY:2,CADJPY:1,EURCAD:0,AUDCAD:1,AUDUSD:2,GBPCAD:1,USDCAD:-1,GBPUSD:1,EURGBP:0,USDCHF:-1,NZDJPY:2,AUDCHF:2,AUDNZD:0,CHFJPY:1,EURCHF:1,EURNZD:1,GBPAUD:-1,SPY:2,QQQ:2},
  'RRPONTSY':{BTC:-1,ETH:-1,ALT:-1,GOLD:-1,SILVER:-1,OIL:0,COPPER:-1,EURUSD:-1,USDJPY:1,EURJPY:-1,EURAUD:0,AUDJPY:-1,CADJPY:-1,EURCAD:0,AUDCAD:-1,AUDUSD:-1,GBPCAD:-1,USDCAD:1,GBPUSD:-1,EURGBP:0,USDCHF:1,NZDJPY:-1,AUDCHF:-1,AUDNZD:0,CHFJPY:0,EURCHF:-1,EURNZD:-1,GBPAUD:0,SPY:-1,QQQ:-1},
  'PCEPILFE':{BTC:-1,ETH:-1,ALT:-1,GOLD:0,SILVER:0,OIL:1,COPPER:0,EURUSD:-1,USDJPY:1,EURJPY:0,EURAUD:0,AUDJPY:0,CADJPY:0,EURCAD:0,AUDCAD:0,AUDUSD:-1,GBPCAD:0,USDCAD:1,GBPUSD:-1,EURGBP:0,USDCHF:1,NZDJPY:0,AUDCHF:-1,AUDNZD:0,CHFJPY:0,EURCHF:0,EURNZD:0,GBPAUD:0,SPY:-1,QQQ:-1},
  'CPIAUCSL':{BTC:-1,ETH:-1,ALT:-1,GOLD:1,SILVER:1,OIL:1,COPPER:1,EURUSD:-1,USDJPY:1,EURJPY:0,EURAUD:0,AUDJPY:0,CADJPY:0,EURCAD:0,AUDCAD:0,AUDUSD:-1,GBPCAD:0,USDCAD:0,GBPUSD:-1,EURGBP:0,USDCHF:0,NZDJPY:0,AUDCHF:-1,AUDNZD:0,CHFJPY:0,EURCHF:0,EURNZD:0,GBPAUD:0,SPY:-1,QQQ:-1},
  'WTREGEN':{BTC:-1,ETH:-1,ALT:-1,GOLD:-1,SILVER:-1,OIL:0,COPPER:-1,EURUSD:-1,USDJPY:1,EURJPY:-1,EURAUD:0,AUDJPY:-1,CADJPY:-1,EURCAD:0,AUDCAD:-1,AUDUSD:-1,GBPCAD:-1,USDCAD:1,GBPUSD:-1,EURGBP:0,USDCHF:1,NZDJPY:-1,AUDCHF:-1,AUDNZD:0,CHFJPY:0,EURCHF:-1,EURNZD:0,GBPAUD:0,SPY:-1,QQQ:-1},
  'UNRATE':{BTC:-1,ETH:-1,ALT:-1,GOLD:1,SILVER:0,OIL:-1,COPPER:-2,EURUSD:0,USDJPY:-1,EURJPY:-1,EURAUD:0,AUDJPY:-2,CADJPY:-2,EURCAD:1,AUDCAD:-1,AUDUSD:-1,GBPCAD:0,USDCAD:1,GBPUSD:0,EURGBP:0,USDCHF:-1,NZDJPY:-2,AUDCHF:-1,AUDNZD:0,CHFJPY:-1,EURCHF:-1,EURNZD:0,GBPAUD:0,SPY:-1,QQQ:-1},
  'FEDFUNDS':{BTC:-2,ETH:-2,ALT:-2,GOLD:-1,SILVER:-1,OIL:0,COPPER:0,EURUSD:-2,USDJPY:2,EURJPY:1,EURAUD:1,AUDJPY:1,CADJPY:1,EURCAD:-1,AUDCAD:-1,AUDUSD:-2,GBPCAD:-1,USDCAD:2,GBPUSD:-1,EURGBP:0,USDCHF:2,NZDJPY:1,AUDCHF:-1,AUDNZD:0,CHFJPY:1,EURCHF:1,EURNZD:-1,GBPAUD:0,SPY:-1,QQQ:-2},
  'M2SL':{BTC:2,ETH:2,ALT:2,GOLD:2,SILVER:1,OIL:1,COPPER:1,EURUSD:1,USDJPY:-1,EURJPY:0,EURAUD:-1,AUDJPY:1,CADJPY:1,EURCAD:0,AUDCAD:1,AUDUSD:1,GBPCAD:1,USDCAD:-1,GBPUSD:1,EURGBP:0,USDCHF:-1,NZDJPY:1,AUDCHF:1,AUDNZD:0,CHFJPY:0,EURCHF:0,EURNZD:0,GBPAUD:-1,SPY:2,QQQ:2},
  'GDPC1':{BTC:1,ETH:1,ALT:1,GOLD:-1,SILVER:1,OIL:2,COPPER:2,EURUSD:0,USDJPY:1,EURJPY:1,EURAUD:-1,AUDJPY:2,CADJPY:2,EURCAD:-1,AUDCAD:0,AUDUSD:1,GBPCAD:-1,USDCAD:-1,GBPUSD:1,EURGBP:0,USDCHF:1,NZDJPY:1,AUDCHF:1,AUDNZD:1,CHFJPY:1,EURCHF:1,EURNZD:-1,GBPAUD:-1,SPY:2,QQQ:2},
  'RECPROUS':{BTC:-2,ETH:-2,ALT:-2,GOLD:2,SILVER:-1,OIL:-2,COPPER:-2,EURUSD:-1,USDJPY:-2,EURJPY:-2,EURAUD:1,AUDJPY:-2,CADJPY:-2,EURCAD:1,AUDCAD:-1,AUDUSD:-1,GBPCAD:-1,USDCAD:1,GBPUSD:-1,EURGBP:1,USDCHF:-1,NZDJPY:-2,AUDCHF:-2,AUDNZD:0,CHFJPY:-1,EURCHF:-1,EURNZD:1,GBPAUD:1,SPY:-2,QQQ:-2},
  'T5YIE':{BTC:1,ETH:0,ALT:0,GOLD:2,SILVER:1,OIL:1,COPPER:1,EURUSD:0,USDJPY:1,EURJPY:0,EURAUD:0,AUDJPY:0,CADJPY:0,EURCAD:0,AUDCAD:0,AUDUSD:0,GBPCAD:0,USDCAD:0,GBPUSD:0,EURGBP:0,USDCHF:0,NZDJPY:0,AUDCHF:0,AUDNZD:0,CHFJPY:0,EURCHF:0,EURNZD:0,GBPAUD:0,SPY:-1,QQQ:-1},
  'HG1':{BTC:1,ETH:1,ALT:0,GOLD:-1,SILVER:1,OIL:1,COPPER:2,EURUSD:1,USDJPY:1,EURJPY:1,EURAUD:-2,AUDJPY:2,CADJPY:1,EURCAD:-1,AUDCAD:1,AUDUSD:2,GBPCAD:0,USDCAD:-1,GBPUSD:1,EURGBP:0,USDCHF:0,NZDJPY:1,AUDCHF:2,AUDNZD:1,CHFJPY:1,EURCHF:0,EURNZD:-1,GBPAUD:-2,SPY:1,QQQ:1},
};

const REASONS={
  BTC:{TOTAL:'Kapitalisasi total naik → fresh money masuk ke crypto.',DXY:'Dollar kuat → BTC sebagai risk asset tertekan.',VIX:'Fear naik → BTC dijual pertama sebagai high-beta risk asset.',WALCL:'Fed cetak uang → likuiditas banjir → BTC naik kuat.',FEDFUNDS:'Rate naik → cost of capital naik, BTC tidak punya yield → dijual.',M2SL:'M2 naik → uang beredar → BTC naik (lag 6-12 bulan).',RECPROUS:'Resesi risk → semua risk assets dijual, BTC paling parah.'},
  ETH:{DXY:'Dollar kuat → ETH tertekan.',VIX:'Fear tinggi → ETH dijual, lebih volatile dari BTC.',WALCL:'Likuiditas banjir → ETH naik, seringkali lebih kencang dari BTC.',FEDFUNDS:'Rate naik → ETH lebih tertekan karena dianggap lebih berisiko.'},
  ALT:{TOTAL:'Alt season → altcoins outperform.',VIX:'Fear tinggi → altcoin paling cepat dijual.',FEDFUNDS:'Rate naik → alts paling tidak disukai (paling berisiko).',WALCL:'Likuiditas banjir → alts bisa naik 3-10x lebih kencang dari BTC.'},
  GOLD:{DXY:'Gold dihargai USD → dollar kuat = gold turun. Korelasi negatif terkuat.',VIX:'Fear naik → gold naik sebagai safe haven klasik.',US10Y:'Real yield naik → opportunity cost memegang gold naik → gold turun.',WALCL:'QE → inflasi expectations naik → gold naik sebagai hedge.',RECPROUS:'Resesi → investor beli gold sebagai aset aman.',T5YIE:'Breakeven inflasi naik → real yield turun → gold paling diuntungkan.',FEDFUNDS:'Rate naik → USD kuat + real yield naik → double pressure gold.'},
  SILVER:{DXY:'Silver dihargai USD → dollar kuat → silver turun.',WALCL:'Likuiditas banjir → silver naik, lebih agresif dari gold.'},
  OIL:{DXY:'Oil dihargai USD → dollar kuat → oil turun.',GDPC1:'GDP naik → permintaan energi global naik → oil naik.',RECPROUS:'Resesi → permintaan oil turun drastis.',VIX:'Risk-off → demand outlook turun → oil turun.'},
  COPPER:{DXY:'Copper dihargai USD → dollar kuat → copper turun.',GDPC1:'GDP naik → konstruksi & manufaktur naik → copper melonjak.',RECPROUS:'Resesi → permintaan industri collapse → copper crash.'},
  SPY:{VIX:'Fear naik → equities dijual. VIX dan SPY selalu berlawanan.',WALCL:'QE → likuiditas naik → saham AS naik kuat.',FEDFUNDS:'Rate naik → valuasi (P/E) tertekan → SPY turun.'},
  QQQ:{DXY:'Dollar kuat → earnings tech tertekan + growth premium turun.',VIX:'Fear naik → tech dijual duluan, QQQ lebih volatile dari SPY.',WALCL:'Likuiditas banjir → QQQ naik kencang, tech = beta tertinggi.',FEDFUNDS:'Rate naik → growth stocks sangat terdampak (DCF jauh ke depan).'},
};
function getReason(id,ind,s,dir){
  if(!s||s===0)return null;
  const m=REASONS[id];
  if(m&&m[ind])return dir===1?m[ind]:`${ind} turun → efek kebalikan: ${id} cenderung ${s>0?'naik':'turun'}.`;
  if(id.length===6){
    const sc=s,bull=sc>0,st=Math.abs(sc)===2;
    if(ind==='DXY')return `Dollar ${dir===1?'menguat':'melemah'} → ${id} ${bull?'naik':'turun'}${st?' kuat':''}.`;
    if(ind==='VIX'&&['AUDJPY','CADJPY','NZDJPY','AUDCHF'].includes(id))return `Fear ${dir===1?'naik':'turun'} → ${id.slice(0,3)} (risk) ${bull?'dibeli':'dijual'}, ${id.slice(3,6)} (safe haven) ${bull?'dijual':'dibeli'}.`;
    if(ind==='WALCL'||ind==='M2SL')return `Likuiditas ${dir===1?'banjir':'ketat'} → ${id} ${bull?'naik':'turun'}${st?' kuat':''}.`;
    return `Korelasi historis: ${id} ${bull?'naik':'turun'}${st?' kuat':''} saat ${ind} ${dir===1?'naik':'turun'}.`;
  }
  return null;
}

const INSIGHTS={
  'TOTAL+1':['TOTAL','Total Crypto Bullish','Mkt cap total naik → fresh money masuk. BTC, ETH, alts semua cenderung naik.'],
  'TOTAL-1':['TOTAL','Total Crypto Bearish','Mkt cap turun → uang keluar dari crypto. Waspadai breakdown support.'],
  'DXY+1':['DXY','Dollar Wrecking Ball','DXY naik → hampir semua aset risiko tertekan. "Master switch" pasar global.'],
  'DXY-1':['DXY','Dollar Melemah — Risk On','DXY turun → komoditas, EM FX, crypto, equities cenderung naik.'],
  'VIX+1':['VIX','Maximum Fear — Risk Off','VIX naik → jual crypto, saham, commodity. Uang masuk gold, JPY, CHF.'],
  'VIX-1':['VIX','Fear Turun — Risk On','VIX turun → risk assets kembali dibeli.'],
  'US02Y+1':['US02Y','2Y Yield Naik — Fed Hawkish','Fed akan lebih agresif → USD menguat, gold & crypto turun.'],
  'US10Y+1':['US10Y','10Y Yield Naik — Higher for Longer','Growth stocks (QQQ) dan gold paling terdampak. USDJPY naik.'],
  'US10Y-1':['US10Y','10Y Yield Turun — Kondisi Melonggar','Cost of capital turun → growth stocks dan gold naik.'],
  'WALCL+1':['WALCL','Fed QE — Likuiditas Banjir','Fed cetak uang → semua risk assets naik. Kondisi paling bullish.'],
  'WALCL-1':['WALCL','Fed QT — Likuiditas Menyusut','Fed menarik likuiditas → tekanan ke semua risk assets.'],
  'FEDFUNDS+1':['FEDFUNDS','Fed Rate Naik — Pengetatan','USD spike, crypto tertekan, USDJPY naik. "Don\'t fight the Fed."'],
  'FEDFUNDS-1':['FEDFUNDS','Fed Rate Turun — Pivot','Cost of capital turun → crypto, gold, equities semua rally.'],
  'M2SL+1':['M2SL','M2 Naik — Money Supply Bertambah','Lebih banyak uang → BTC dan gold naik (lag 6-12 bulan).'],
  'RECPROUS+1':['RECPROUS','⚠ Resesi Probability Naik','Alarm terbesar: gold naik, semua risk assets turun, JPY & CHF kuat.'],
  'T5YIE+1':['T5YIE','Inflasi Expectation Naik','Breakeven naik → real yield turun → gold sangat diuntungkan.'],
  'HG1+1':['HG1','Copper Naik — Global Growth Bullish','Copper barometer ekonomi dunia. AUD naik tajam, equities naik.'],
  'HG1-1':['HG1','Copper Turun — Global Growth Lemah','Demand global melemah → risk-off → AUD turun, JPY menguat.'],
};

const SECTIONS=[
  {label:'Crypto',icon:'◈',cols:3,assets:[{id:'BTC'},{id:'ETH'},{id:'ALT',sub:'Altcoins'}]},
  {label:'Commodities',icon:'⬢',cols:4,assets:[{id:'GOLD',sub:'XAU/USD'},{id:'SILVER',sub:'XAG/USD'},{id:'OIL',sub:'WTI Crude'},{id:'COPPER',sub:'HG Futures'}]},
  {label:'FX Major Pairs',icon:'⇄',cols:4,assets:['EURUSD','USDJPY','GBPUSD','AUDUSD','USDCAD','USDCHF','NZDJPY','USDJPY'].filter((v,i,a)=>a.indexOf(v)===i).concat(['EURJPY','EURAUD','AUDJPY','CADJPY','EURCAD','AUDCAD','GBPCAD','EURGBP','NZDJPY','AUDCHF','AUDNZD','CHFJPY','EURCHF','EURNZD','GBPAUD']).filter((v,i,a)=>a.indexOf(v)===i).map(id=>({id}))},
  {label:'Equity Index',icon:'▦',cols:2,assets:[{id:'SPY',sub:'S&P 500 ETF'},{id:'QQQ',sub:'Nasdaq 100 ETF'}]},
];
SECTIONS[2].assets=[...new Map(SECTIONS[2].assets.map(a=>[a.id,a])).values()];

const ST={group:'fxsent',ind:'DXY',dir:1};
function getScore(id){const v=(C[ST.ind]||{})[id];return v===undefined?null:v*ST.dir;}
function pct(s){if(s===null)return null;return{2:84,1:67,0:50,'-1':67,'-2':84}[String(s)];}


let pick='all',trig=0,range=63,asset='S&P 500';
const path=(a,w,h)=>{const lo=Math.min(...a),sp=Math.max(...a)-lo||1;return a.map((v,i)=>`${i?'L':'M'}${(i/(a.length-1||1)*w).toFixed(1)} ${(h-4-(v-lo)/sp*(h-8)).toFixed(1)}`).join('')};
function score(a){
 if(pick!=='all'){const v=(C[pick]||{})[a];return v===undefined?null:v*FD[pick].dir}
 const l=Object.keys(FD).filter(k=>C[k]&&C[k][a]!==undefined&&FD[k].dir);
 return l.length?l.reduce((t,k)=>t+C[k][a]*FD[k].dir,0)/l.length:null;
}
const word=x=>x>=1?'Naik kuat':x>=.25?'Cenderung naik':x<=-1?'Turun kuat':x<=-.25?'Cenderung turun':'Belum jelas';
function macro(){
 if(!Object.keys(FD).length){id('flow').innerHTML='<p>Data FRED belum berhasil diambil. Cek log Actions.</p>';return}
 id('ind').innerHTML=`<button data-p="all" aria-pressed="${pick==='all'}"><b>Gabungan</b><small>${Object.keys(FD).length} indikator</small></button>`+Object.entries(FD).map(([k,f])=>`<button data-p="${k}" aria-pressed="${pick===k}"><small>${k}${f.yoy?' (YoY %)':''}</small><b class="${f.dir>0?'up':f.dir<0?'down':''}">${f.dir>0?'▲':f.dir<0?'▼':'■'} ${n(f.v)}</b><svg viewBox="0 0 100 30" preserveAspectRatio="none"><path class="draw" pathLength="1" d="${path(f.s,100,30)}"/></svg><small>${f.date}</small></button>`).join('');
 id('flow').innerHTML=SECTIONS.map(sec=>`<div class="box"><h3>${sec.label}</h3>`+sec.assets.map(a=>({a:a.id,x:score(a.id)})).filter(o=>o.x!==null).sort((p,q)=>q.x-p.x).map((o,i)=>{const why=pick!=='all'&&o.x?getReason(o.a,pick,o.x,FD[pick].dir):'';
  return `<div class="bar"><span>${o.a}</span><div><i class="${o.x<0?'neg':'pos'}" style="width:${Math.min(Math.abs(o.x),2)*25}%;animation-delay:${i*40}ms"></i></div><b class="${o.x>0?'up':o.x<0?'down':''}">${word(o.x)}</b></div>${why?`<small class="why">${esc(why)}</small>`:''}`}).join('')+'</div>').join('');
 $('[data-p]').forEach(b=>b.onclick=()=>{pick=b.dataset.p;macro()});
}
function fredview(){
 const keep=pick;pick='all';
 const l=SECTIONS.flatMap(s=>s.assets).map(a=>({a:a.id,x:score(a.id)})).filter(o=>o.x!==null).sort((p,q)=>q.x-p.x);pick=keep;
 const dir=k=>!FD[k]?'-':FD[k].dir>0?'naik':FD[k].dir<0?'turun':'tetap',list=a=>a.map(o=>o.a).join(', ')||'-';
 id('fredview').innerHTML=l.length?`<p>Likuiditas: neraca Fed ${dir('WALCL')}, reverse repo ${dir('RRPONTSY')}, kas Treasury ${dir('WTREGEN')}. Inflasi CPI ${dir('CPIAUCSL')}, pengangguran ${dir('UNRATE')}, yield 10Y ${dir('US10Y')}.</p><p><b class="up">Paling didukung:</b> ${list(l.filter(o=>o.x>0).slice(0,5))}<br><b class="down">Paling tertekan:</b> ${list(l.filter(o=>o.x<0).slice(-5).reverse())}</p>`:'<p>Data FRED belum tersedia.</p>';
}
const MOVES=@@MOVES@@;
function renderShocks(){
 const x=SHOCKS[trig],H=x.chain.length*66,col=d=>d==='up'?'#2fbf71':d==='dn'?'#f0616d':'#8d99ab';
 id('trig').innerHTML=SHOCKS.map((t,i)=>`<button data-t="${i}" aria-pressed="${i===trig}">${t.emoji} ${t.title}</button>`).join('');
 id('shocks').innerHTML=`<div class="box"><p>${x.ctx}</p><div class="scroll"><svg class="map" viewBox="0 0 900 ${H}">`+x.chain.map((r,i)=>{const y=i*66+33;return `<path class="flow" stroke="${col(r.d)}" d="M190 ${H/2}C300 ${H/2} 290 ${y} 400 ${y}"/><g style="animation-delay:${i*90}ms"><rect x="400" y="${y-24}" width="150" height="48" rx="10" stroke="${col(r.d)}"/><text x="475" y="${y+5}" text-anchor="middle">${r.d==='up'?'▲':r.d==='dn'?'▼':'↔'} ${r.a}</text><foreignObject x="565" y="${y-30}" width="330" height="62"><div>${r.w}</div></foreignObject></g>`}).join('')+`<rect x="10" y="${H/2-40}" width="180" height="80" rx="14" class="core"/><text x="100" y="${H/2+5}" text-anchor="middle" class="core-t">${x.title}</text></svg></div></div>`;
 $('[data-t]').forEach(b=>b.onclick=()=>{trig=+b.dataset.t;renderShocks()});
}
function bigChart(){
 const all=SERIES[asset]||Object.values(SERIES)[0];if(!all||!id('big'))return;
 const a=all.slice(-range),ch=(a[a.length-1]/a[0]-1)*100,c=ch<0?'#f0616d':'#2fbf71',d=path(a,1000,300);
 id('big').innerHTML=`<div class="row">${[[22,'1 bulan'],[63,'3 bulan'],[252,'1 tahun']].map(([v,l])=>`<button data-r="${v}" aria-pressed="${v===range}">${l}</button>`).join('')}</div><h2>${esc(asset)} <span id="val">${n(a[a.length-1])}</span> ${pc(ch)}</h2><svg id="bs" viewBox="0 0 1000 300" preserveAspectRatio="none" style="color:${c}"><path d="${d}L1000 300L0 300Z" style="fill:${c};opacity:.12;stroke:none"/><path class="draw" pathLength="1" d="${d}"/><line id="cross" y1="0" y2="300" x1="-9" x2="-9"/></svg><small>Arahkan kursor untuk melihat harga. Klik kartu di bawah untuk ganti aset.</small>`;
 $('[data-r]').forEach(b=>b.onclick=()=>{range=+b.dataset.r;bigChart()});
 id('bs').onpointermove=e=>{const r=id('bs').getBoundingClientRect(),i=Math.max(0,Math.min(a.length-1,Math.round((e.clientX-r.left)/r.width*(a.length-1)))),px=i/(a.length-1)*1000;id('cross').setAttribute('x1',px);id('cross').setAttribute('x2',px);id('val').textContent=n(a[i])};
}
function show(){
 const v=['brief','market','shock','macro','outlook'].includes(location.hash.slice(1))?location.hash.slice(1):'today';
 $('[data-page]').forEach(p=>p.hidden=p.dataset.page!==v);
 $('[data-v]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.v===v));
 if(done[v])return;done[v]=1;
 if(v==='market'){cex();dex();setInterval(()=>{if(!id('heat').closest('[data-page]').hidden){cex();dex()}},60000)}
 
}
function filter(){
 const k=id('q').value.toLowerCase();
 $('[data-cat]').forEach(s=>{let n=0;s.querySelectorAll('article').forEach(x=>{x.hidden=!x.textContent.toLowerCase().includes(k);if(!x.hidden)n++});s.hidden=!n||(cat&&s.dataset.cat!==cat)});
 $('[data-c]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.c===cat));
}
$('[data-v]').forEach(b=>b.onclick=()=>{location.hash=b.dataset.v;scrollTo(0,0)});
$('[data-c]').forEach(b=>b.onclick=()=>{cat=b.dataset.c;filter()});
id('q').oninput=filter;
id('theme').onclick=()=>{try{localStorage.setItem('light',get()==='1'?'0':'1')}catch(e){}location.reload()};
renderShocks();macro();fredview();bigChart();$('[data-a]').forEach(c=>c.onclick=()=>{asset=c.dataset.a;bigChart();id('big').scrollIntoView({behavior:'smooth'})});onhashchange=show;calendar();show();filter();prices();setInterval(prices,120000);
if('serviceWorker' in navigator)navigator.serviceWorker.register('sw.js');
</script>"""

SW = """self.addEventListener('fetch',e=>{if(e.request.method!=='GET'||!e.request.url.startsWith(self.location.origin))return;
e.respondWith(fetch(e.request).then(r=>{const c=r.clone();caches.open('arus').then(x=>x.put(e.request,c));return r}).catch(()=>caches.match(e.request)))});"""

def png(n):
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    rows = b""
    for y in range(n):
        rows += b"\0" + b"".join(
            b"\xff\xff\xff" if any(abs(y/n - h - 0.05*((x/n*4) % 1)) < 0.035 for h in (0.32, 0.48, 0.64)) and 0.2 < x/n < 0.8
            else b"\x2b\x2f\xd4" for x in range(n))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))

STOP = set("the a an and or of to in on for with is are its how new from at by as ai your you we it this that what why can will more now".split())

def side(items):
    recent = [i for i in items if i[0] > time.time() - 3 * 86400 and i[1] != "arXiv"]
    words = [{w for w in re.findall(r"[a-z0-9][a-z0-9.-]+[a-z0-9]", i[2].lower()) if w not in STOP} for i in recent]
    freq = {}
    for ws in words:
        for w in ws:
            freq[w] = freq.get(w, 0) + 1
    ranked = sorted(zip(recent, words), key=lambda p: -sum(freq[w] - 1 for w in p[1]) / (len(p[1]) + 3))
    top = "".join(f"<li>{link(i)}<small>{html.escape(i[1])}</small></li>" for i, _ in ranked[:7])
    hot = sorted((w for w in freq if freq[w] > 1), key=lambda w: -freq[w])[:14]
    chips = "".join(f'<button class="kw">{html.escape(w)}</button>' for w in hot)
    return f"<section><h3>Sedang ramai</h3><ol>{top}</ol></section><section><h3>Kata kunci hangat</h3>{chips}</section>"

def stats(items):
    day = [i for i in items if i[0] > time.time() - 86400]
    count = {t: sum(t in topics(i) for i in day) for t in TOPICS}
    hot = max(count, key=count.get)
    model = next((i for i in items if i[1] != "arXiv" and "Model baru" in topics(i)), None)
    boxes = [("Berita 24 jam", str(len(day))), ("Sumber aktif", f"{len({i[1] for i in items})}/{len(FEEDS)}"),
             ("Topik terpanas", hot if count[hot] else "-")]
    out = "".join(f"<div><small>{k}</small><b>{html.escape(v)}</b></div>" for k, v in boxes)
    return out + (f"<div><small>Kabar model terakhir</small>{link(model)}</div>" if model else "")

def main():
    data, failed = {}, []
    for cat, feeds in CATS.items():
        data[cat] = []
        for name, url in feeds.items():
            try:
                got = fetch(name, url)
                if not got:
                    raise ValueError("kosong")
                data[cat] += got[:15]
            except Exception as ex:
                print(f"{name}: {ex}", file=sys.stderr)
                failed.append(name)
        data[cat].sort(reverse=True)
    if not any(data.values()):
        sys.exit("Semua feed gagal; situs lama dibiarkan.")
    out = Path("public")
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(render(data, failed), encoding="utf-8")
    (out / "sw.js").write_text(SW)
    for n in (192, 512):
        (out / f"icon-{n}.png").write_bytes(png(n))
    (out / "manifest.json").write_text(json.dumps({"name": "Hola Bitches", "short_name": "Hola", "start_url": "./", "display": "standalone",
        "background_color": "#090d13", "theme_color": "#090d13",
        "icons": [{"src": f"icon-{n}.png", "sizes": f"{n}x{n}", "type": "image/png"} for n in (192, 512)]}))
    print("situs ditulis")

if __name__ == "__main__":
    main()
