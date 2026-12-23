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
    r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0 (compatible; ai-news-reader/1.0)"})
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
 "World": {"BBC": "https://feeds.bbci.co.uk/news/world/rss.xml", "Al Jazeera": "https://www.aljazeera.com/xml/rss/all.xml", "The Guardian": "https://www.theguardian.com/world/rss"},
 "Indonesia": {"Antara": "https://en.antaranews.com/rss/news.xml"},
 "Politik": {"NPR": "https://feeds.npr.org/1014/rss.xml"},
 "Economy & Markets": {"BBC Business": "https://feeds.bbci.co.uk/news/business/rss.xml", "CNBC": "https://www.cnbc.com/id/100003114/device/rss/rss.html"},
 "Crypto": {"CoinDesk": "https://www.coindesk.com/arc/outboundfeeds/rss/", "Decrypt": "https://decrypt.co/feed"},
 "FRED": {"FRED News": "https://fred.stlouisfed.org/news/rss"},
 "Tech & AI": {"OpenAI": "https://openai.com/news/rss.xml", "Google DeepMind": "https://deepmind.google/blog/rss.xml", "Hugging Face": "https://huggingface.co/blog/feed.xml",
   "TechCrunch": "https://techcrunch.com/category/artificial-intelligence/feed/", "Ars Technica": "https://arstechnica.com/ai/feed/", "The Verge": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml"},
}
STOP = set("the a an and or of to in on for with is are its how new from at by as after over says said will be has have his her their this that what why who more than amid into could not can you yang dan di ke dari untuk dengan".split())
E = html.escape

def a(i, cls=""):
    return f'<a class="{cls}" href="{E(i[3])}" target="_blank" rel="noopener">{E(i[2])}</a>'

def src(i):
    return f'<em>{E(i[1])}, {datetime.fromtimestamp(i[0], WIB):%d %b %H:%M}</em>'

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
 ("Interest rates", r"\b(rates?|fed|ecb|central bank|suku bunga)\b", "USD, gold, stocks, crypto", "Signals of higher rates usually weigh on risk assets; lower rates do the opposite."),
 ("Inflation", r"\b(inflation|cpi|ppi|inflasi)\b", "USD, bonds, gold", "Above-forecast inflation raises the odds of rates staying high."),
 ("War & geopolitics", r"\b(war|strikes?|missile|ceasefire|sanctions?|military|perang)\b", "Oil, gold, stocks", "Escalation tends to lift oil and gold; ceasefires ease the pressure."),
 ("Regulation", r"\b(sec|law|bill|court|regulat\w+|lawsuit|ban)\b", "Affected sectors", "Check whether this is in force or only proposed."),
 ("ETFs & institutions", r"\b(etf|institution\w*|fund|treasury)\b", "BTC, ETH, stocks", "Large flows can support demand; check the size."),
 ("AI & chips", r"\b(ai|chips?|nvidia|openai|anthropic)\b", "NVDA, QQQ, semiconductors", "Shapes expectations for tech capital spending."),
]
UP = r"\b(surg\w+|jump\w*|rall\w+|gains?|rises?|soar\w*|record|approv\w+|ceasefire|naik|menguat)\b"
DOWN = r"\b(falls?|drops?|plunge\w*|crash\w*|kills?|attack\w*|strikes?|lawsuit|ban\w*|cuts? jobs|hack\w*|turun|melemah)\b"

def analyze(i):
    t = f"{i[2]} {i[4]}"
    score = len(re.findall(UP, t, re.I)) - len(re.findall(DOWN, t, re.I))
    tone = "positive" if score > 0 else "negative" if score < 0 else "neutral"
    theme = next((x for x in THEMES if re.search(x[1], t, re.I)), None)
    return tone, theme

def story(i):
    tone, th = analyze(i)
    tag = f'<em class="tag">{E(th[0])}</em>' if th else ""
    note = f'<small>Watch: {E(th[2])}. {E(th[3])}</small>' if th else ""
    return (f'<article><details><summary><time>{datetime.fromtimestamp(i[0], WIB).strftime("%H:%M" if time.time() - i[0] < 86400 else "%d %b")}</time><i class="dot {tone}"></i>'
            f'<span>{E(i[2])}</span>{tag}<em>{E(i[1])}</em></summary><div class="more"><p>{E(i[4])}</p>{note} {a(i)}</div></details></article>')

def section(c, v):
    v = v[:15]
    h = next((i for i in v if i[5]), v[0])
    rest = [i for i in v if i is not h]
    img = f'<img src="{E(h[5])}" alt="" referrerpolicy="no-referrer" onerror="this.remove()">' if h[5] else ""
    top = "".join(f"<article>{src(i)}{a(i)}</article>" for i in rest[:4])
    return (f'<section data-cat="{E(c)}"><h2>{E(c)}</h2><article class="hero">{img}<div><h3>{a(h)}</h3>{src(h)}</div></article>'
            f'<div class="top4">{top}</div>' + "".join(story(i) for i in rest[4:]) + "</section>")

def pulse(data):
    rows = []
    for c, v in data.items():
        t = [analyze(i)[0] for i in v[:12]]
        rows.append(f"<div><b>{E(c)}</b><br><span class='up'>{t.count('positive')} positive</span> · <span class='down'>{t.count('negative')} negative</span> · {t.count('neutral')} neutral</div>")
    return "".join(rows)

CATS["Indonesia"] = CATS.pop("Indonesia")

GROUPS = {
 "Indices": [("S&P 500","^GSPC"),("Nasdaq","^IXIC"),("Dow Jones","^DJI"),("Nikkei","^N225"),("IHSG","^JKSE"),("VIX","^VIX")],
 "Tech stocks": [("Nvidia","NVDA"),("Apple","AAPL"),("Microsoft","MSFT"),("Alphabet","GOOGL"),("Amazon","AMZN"),("Tesla","TSLA")],
 "Macro": [("Dollar Index","DX-Y.NYB"),("Yield US 10Y","^TNX"),("Gold","GC=F"),("Brent Oil","BZ=F"),("EUR/USD","EURUSD=X"),("USD/IDR","IDR=X")],
 "Crypto": [("Bitcoin","BTC-USD"),("Ethereum","ETH-USD"),("Solana","SOL-USD")],
}
MARKET = {}
SERIES = {}

def load_market():
    for name, sym in [x for g in GROUPS.values() for x in g] + [("QQQ", "QQQ")]:
        try:
            r = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/" + requests.utils.quote(sym),
                             params={"range": "1y", "interval": "1d"}, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            res = r.json()["chart"]["result"][0]
            s = [[(t + res["meta"].get("gmtoffset", 0)) // 86400, round(c, 4)] for t, c in zip(res["timestamp"], res["indicators"]["quote"][0]["close"]) if c]
            p = [c for _, c in s]
            if len(p) > 22:
                MARKET[name] = (p[-1], (p[-1]/p[-2]-1)*100, (p[-1]/p[-22]-1)*100, p[-63:])
                SERIES[name] = s
        except Exception as ex:
            print(name, ex, file=sys.stderr)

def indices():
    return [[n, MARKET[n][0], MARKET[n][1], MARKET[n][3]] for n in ("S&P 500", "QQQ") if n in MARKET]

def chart(name, big=False):
    last, day, month, p = MARKET[name]
    lo, span = min(p), (max(p) - min(p)) or 1
    pts = " ".join(f"{i/(len(p)-1)*300:.1f},{92-(v-lo)/span*84:.1f}" for i, v in enumerate(p))
    c = "#2fbf71" if month >= 0 else "#f0616d"
    gid = "g" + re.sub(r"\W", "", name) + ("b" if big else "")
    return (f'<div class="ch{" big" if big else ""}"><small>{E(name)}</small><strong>{last:,.2f}</strong>'
            f'<span class="{"down" if day < 0 else "up"}">{day:+.2f}% >today</span>> <small>{month:+.1f}% 1M</small>'
            f'<svg viewBox="0 0 300 100" preserveAspectRatio="none" style="color:{c}"><defs><linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="{c}" stop-opacity=".45"/><stop offset="1" stop-color="{c}" stop-opacity="0"/></linearGradient></defs>'
            f'<polygon style="fill:url(#{gid});stroke:none" points="0,100 {pts} 300,100"/><polyline vector-effect="non-scaling-stroke" points="{pts}"/></svg></div>')

def market_html():
    if not MARKET:
        return "<p>Market data could not be loaded. Check the Actions log.</p>"
    big = "".join(chart(n, True) for n in ("S&P 500", "Nasdaq") if n in MARKET)
    rank = sorted((v[2], n) for n, v in MARKET.items() if n not in ("VIX", "Yield US 10Y", "QQQ"))[::-1]
    top = max((abs(x) for x, _ in rank), default=1) or 1
    bars = "".join(f'<div class="bar"><span>{E(n)}</span><div><i class="{"neg" if x < 0 else "pos"}" style="width:{abs(x)/top*50:.1f}%"></i></div><b class="{"down" if x < 0 else "up"}">{x:+.1f}%</b></div>' for x, n in rank)
    groups = "".join(f'<h2>{g}</h2><div class="charts">' + "".join(chart(n) for n, _ in l if n in MARKET) + "</div>" for g, l in GROUPS.items())
    heat = "".join(f'<div class="kpi q" style="border-top:0;background:color-mix(in srgb,{"#2fbf71" if v[1] >= 0 else "#f0616d"} {min(abs(v[1])*18+8, 60):.0f}%,var(--card))"><small style="color:var(--fg)">{E(n)}</small><b>{v[1]:+.2f}%</b></div>' for n, v in sorted(MARKET.items(), key=lambda x: -x[1][1]))
    return f'<h2>Today’s heatmap</h2><div class="tiles">{heat}</div><div class="charts two">{big}</div><div class="box"><h2>Relative strength, past month</h2>{bars}</div>{groups}<small>3-month charts from Yahoo Finance, as of the last site update.</small>'

def verdict(data):
    rows, score = [], 0
    def add(name, point, text):
        nonlocal score
        score += point
        cls, label = ("up", "Supportive") if point > 0 else ("down", "Headwind") if point < 0 else ("", "Neutral")
        rows.append(f'<tr><td>{name}</td><td class="{cls}">{label}</td><td>{text}</td></tr>')
    for name, good_up, limit in (("S&P 500", 1, 1), ("Nasdaq", 1, 1), ("Bitcoin", 1, 5), ("Dollar Index", -1, 1), ("Yield US 10Y", -1, 2), ("Brent Oil", -1, 5)):
        if name in MARKET:
            m = MARKET[name][2]
            add(name, good_up * (1 if m > limit else -1 if m < -limit else 0), f"{m:+.1f}% over 1 month")
    if "VIX" in MARKET:
        v = MARKET["VIX"][0]
        add("VIX", 1 if v < 17 else -1 if v > 22 else 0, f"level {v:.1f}")
    if len(rows) < 4:
        mood, line = "Inconclusive", "Not enough market data."
    elif score >= 2:
        mood, line = "Risk-on", "Markets are leaning toward taking risk."
    elif score <= -2:
        mood, line = "Risk-off", "Markets are defensive and avoiding risk."
    else:
        mood, line = "Mixed", "Signals conflict, with no clear direction yet."
    news = [i for c, v in data.items() if c != "Indonesia" for i in v[:15]]
    found = [analyze(i) for i in news]
    count = {}
    for _, th in found:
        if th:
            count[th[0]] = count.get(th[0], 0) + 1
    hot = sorted(count.items(), key=lambda x: -x[1])[:3]
    pos, neg = sum(t == "positive" for t, _ in found), sum(t == "negative" for t, _ in found)
    watch = "".join(f"<li><b>{E(n)}</b> ({c} stories): {next(t[3] for t in THEMES if t[0] == n)}</li>" for n, c in hot)
    themes = ", ".join(n.lower() for n, _ in hot) or "unclear"
    short = (f'<div class="box lead"><small>Current bottom line</small><h2>{mood}</h2><p>{line} International news is dominated by {E(themes)}, '
             f'with {pos} positive and {neg} negative headlines.</p></div>')
    full = (short + f'<div class="box scroll"><h2>What drives the call</h2><table><tr><th>Indicator</th><th>Effect on risk assets</th><th>Reading</th></tr>{"".join(rows)}</table></div>'
            f'<div class="box"><h2>What to watch</h2><ul>{watch}</ul></div><small>Generated by simple rules from prices and news keywords. Not investment advice.</small>')
    return short, full

RAW = "https://raw.githubusercontent.com/otosakaayuu/Macro-Correlation/main/"

def board():
    """Data sinyal MacroBoard, ditanam langsung ke halaman."""
    try:
        def get(path):
            r = requests.get(RAW + path, timeout=30)
            r.raise_for_status()
            return r.text
        src_ = get("index.html")
        js = "".join(src_[src_.index(f"const {n}="):].split("\n" + end, 1)[0] + "\n" + end + "\n"
                     for n, end in (("IND_GROUPS", "];"), ("C", "};"), ("SECTIONS", "];")))
        m = json.loads(get("data/macro.json"))["indicators"]
        dirs = {k: v.get("dir", 0) for k, v in m.items()}
        js = js.replace(" naik'", " rising'")
        return js + f"const DIR={json.dumps(dirs)},ASOF={json.dumps(max(v['date'] for v in m.values()))};"
    except Exception as e:
        print("board failed:", e)
        return "const IND_GROUPS=[],C={},SECTIONS=[],SHOCKS=[],DIR={},ASOF='unavailable';"

def summary(data):
    moves = sorted((v[1], n) for n, v in MARKET.items())
    lst = lambda l: "".join(f'<tr><td>{E(n)}</td><td class="{"down" if d < 0 else "up"}">{d:+.2f}%</td></tr>' for d, n in l)
    themes = {}
    for c, v in data.items():
        if c != "Indonesia":
            for i in v[:15]:
                th = analyze(i)[1]
                if th:
                    themes.setdefault(th[0], (th, []))[1].append(i)
    cards = "".join(f'<div class="box"><h2>{E(n)} <small>{len(l)} stories</small></h2><p>{E(th[3])}</p><p><small>Watch: {E(th[2])}</small></p><ul>'
                    + "".join(f"<li>{a(i)}</li>" for i in l[:3]) + "</ul></div>"
                    for n, (th, l) in sorted(themes.items(), key=lambda x: -len(x[1][1]))[:4])
    return (f'<div class="grid"><div class="box"><h2>Top gainers today</h2><table>{lst([m for m in moves[::-1] if m[0] > 0][:5])}</table></div>'
            f'<div class="box"><h2>Top losers today</h2><table>{lst([m for m in moves if m[0] < 0][:5])}</table></div></div>'
            f'<h2>Stories moving markets</h2><div class="grid">{cards}</div>')

def render(data, failed):
    load_market()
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
    trend = "".join(f'<a href="{E(g[0][3])}" target="_blank" rel="noopener">{E(g[0][2][:48])} <b>{len({i[1] for i in g})} outlets</b></a>' for g in groups[:7])
    older = "".join(f"<li>{src(i)} {a(i)}</li>" for i in lead[1:5])
    wires = "".join(f'<article><h3>{a(g[0])}</h3><p>{E(g[0][4])}</p>{src(g[0])}'
                    + (f'<details><summary>{len(g)-1} related reports</summary><ul>' + "".join(f"<li>{src(i)} {a(i)}</li>" for i in g[1:6]) + "</ul></details>" if len(g) > 1 else "")
                    + "</article>" for g in groups[5:13])
    chips = "".join(f'<button data-c="{E(c)}">{E(c)}</button>' for c in data)
    run = "".join(section(c, v) for c, v in data.items() if v)
    o = odds()
    parts = {"DATE": f"{datetime.now(WIB):%d %b %Y, %H:%M} WIB" + (f". Failed feeds: {', '.join(failed)}" if failed else ""),
        "TREND": trend, "DATA": json.dumps({"s": SERIES, "g": {g: [n for n, _ in l] for g, l in GROUPS.items()}}), "BOARD": board(), "PULSE": pulse(data), "IDX": json.dumps(indices() + [[n, MARKET[k][0], MARKET[k][1], MARKET[k][3]] for n, k in (("GOLD", "Gold"), ("OIL (Brent)", "Brent Oil")) if k in MARKET]), "COVER": cover, "LEADH": a(lead[0]), "LEADP": E(lead[0][4]), "LEADS": src(lead[0]),
        "COUNT": f"{len(lead)} articles from {len({i[1] for i in lead})} outlets", "OLDER": older,
        "TOP": "".join(f"<div>{src(g[0])}{a(g[0])}</div>" for g in top), "WIRES": wires, "CHIPS": chips, "RUN": run,
        "ODDS": f"<section class='box'><h2>Polymarket odds</h2><ul>{o}</ul><em>Market prices at last update, not certainties.</em></section>" if o else ""}
    return re.sub(r"@@(\w+)@@", lambda m: parts[m[1]], PAGE)

PAGE = r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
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
.tone{font-size:12px} .positive{color:#2fbf71} .negative{color:#f0616d}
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
.run summary{display:flex;gap:.7rem;align-items:center;color:var(--fg);font-size:14px;list-style:none} .run summary span{flex:1} .run summary time,.run summary em{font-size:12px;color:var(--dim);white-space:nowrap}
.run article{display:block;padding:.45rem 0} .dot{width:7px;height:7px;border-radius:50%;background:var(--l);flex:none} .dot.positive{background:#2fbf71} .dot.negative{background:#f0616d} .tag{border:1px solid var(--l);border-radius:4px;padding:0 .4rem}
.more{padding:.4rem 0 .4rem 4rem} .more a{color:var(--a);display:block} @media(max-width:40rem){.run summary em{display:none}.more{padding-left:0}}
#inds,.row{margin:.6rem 0} #inds button{margin:0 .3rem .3rem 0} .meter{display:block;position:relative;width:100%;min-width:5rem;height:.6rem;background:var(--l)} .meter i{position:absolute;top:0;bottom:0}
main>[data-page]:not([data-page=today]){margin-bottom:3rem}
.ph{display:flex;flex-direction:column;justify-content:flex-end;min-height:11rem;padding:1.2rem 1.5rem;margin:1rem 0 1.5rem;border-radius:12px;background:linear-gradient(120deg,#0b3b34,#122033);color:#fff} .ph h2{font-size:2.2rem;margin:0} .ph p{color:#ddd}

[data-page]:not([data-page=today]) th{color:var(--dim);font-weight:600;border-bottom:2px solid var(--l)} [data-page]:not([data-page=today]) td{padding:.55rem .5rem;font-variant-numeric:tabular-nums}
tbody tr:hover td{background:color-mix(in srgb,var(--a) 7%,transparent)}
.run section{margin-bottom:2.5rem} .run section>h2{color:var(--fg);font-size:1.6rem}
.run article.hero{display:flex;padding:0;border:0} .hero h3{font-size:1.6rem;margin:0}
.run .top4 article{border:0;border-left:1px solid var(--l);padding:0 0 0 .8rem} .top4 article em{display:block}
@media(max-width:60rem){.hero h3{font-size:1.2rem}}
select{font:inherit;background:var(--card);color:var(--fg);border:1px solid var(--l);border-radius:5px;padding:.3rem .6rem}
.q{font-variant-numeric:tabular-nums}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(9rem,1fr));gap:.6rem;margin-bottom:1.2rem}
.kpi{background:var(--card);border:1px solid var(--l);border-top:2px solid var(--a);border-radius:8px;padding:.7rem}.kpi b{display:block;font-size:1.6rem}
.dv{position:relative;height:.5rem;background:var(--l);border-radius:3px;min-width:5rem}.dv i{position:absolute;top:0;bottom:0;border-radius:3px}.dv:after{content:"";position:absolute;left:50%;top:-3px;bottom:-3px;width:1px;background:var(--dim)}
.sg{display:grid;grid-template-columns:5rem 1fr 3.2rem 4.6rem;gap:.6rem;align-items:center;padding:.4rem 0;border-bottom:1px solid var(--l)}
.bd{font-size:11px;text-align:center;border:1px solid currentColor;border-radius:4px}
.hm{border-collapse:separate;border-spacing:2px;font-size:11px}.hm td,.hm th{text-align:center!important;padding:.4rem .2rem!important;border:0;min-width:2.8rem}
</style>
<div class="w head"><div><h1>Hola Bitches</h1><small>thx me latter</small></div><div><small>@@DATE@@</small> <button id="theme">Dark / light</button></div></div>
<nav><div class="w row"><button data-v="today">Today</button><button data-v="brief">Full briefing</button><button data-v="market">Markets</button><button data-v="signal">Signals</button><button data-v="shock">Correlation shocks</button><button data-v="macro">Outlook</button></div></nav>
<main class="w">
<div class="nums" id="nums"></div>
<div data-page="today"><div class="trend">@@TREND@@</div>
<div class="hero">@@COVER@@<div><em>Today's focus</em><h1>@@LEADH@@</h1></div></div><div class="top4">@@TOP@@</div>
<div class="cols"><div>
<div class="box lead"><h2>Top story at a glance</h2><p>@@LEADP@@</p>@@LEADS@@<p><b>Coverage:</b> @@COUNT@@</p><ul>@@OLDER@@</ul></div>

<h2>Latest news</h2>@@WIRES@@</div>
<aside>@@ODDS@@<section class="box"><h2>Upcoming events</h2><div id="agenda"></div></section></aside></div></div>
<div data-page="brief" class="run"><header class="ph"><h2>Full briefing</h2><p>Every headline by topic. Open a story for its summary.</p></header><div class="row"><button data-c="">All</button>@@CHIPS@@</div><p><input id="q" type="search" placeholder="Search headlines" aria-label="Search headlines"></p>@@RUN@@</div>
<div data-page="market"><header class="ph"><h2>Markets</h2><p>Indices, stocks, macro and live crypto.</p></header><div class="row" id="tvtabs"></div><div id="mk"></div></div>
<div data-page="signal"><header class="ph"><h2>Signals</h2><p>How macro indicators lean for each asset.</p></header><p id="snote"></p><div class="grid" id="sig"></div></div>
<div data-page="shock"><header class="ph"><h2>Correlation shocks</h2><p>Rolling correlation, PCA, network structure and shock propagation.</p></header><div id="qc"></div></div>
<div data-page="macro"><header class="ph"><h2>Outlook</h2><p>The market read, its drivers and what comes next.</p></header><div id="out"></div><h2>Next on the calendar</h2><div id="cal" class="grid"></div></div>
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
const table=(h,r)=>r.length?`<table><tr>${h.map(x=>`<th>${x}</th>`).join('')}</tr>${r.map(x=>`<tr>${x.map(y=>`<td>${y}</td>`).join('')}</tr>`).join('')}</table>`:'<small>Data is unavailable right now.</small>';
function card(name,price,ch,p,note){
 const lo=Math.min(...p),w=Math.max(...p)-lo||1,pts=p.map((y,i)=>`${i/(p.length-1)*100},${32-(y-lo)/w*30}`).join(' ');
 return `<div class="${ch<0?'down':'up'}"><small>${name}</small><strong>${n(price)}</strong>${pc(ch)}<svg viewBox="0 0 100 34" preserveAspectRatio="none"><polyline vector-effect="non-scaling-stroke" points="${pts}"/></svg><small>${note}</small></div>`;
}
async function prices(){
 const out=IDX.map(x=>card(x[0],x[1],x[2],x[3],'At last site update, Yahoo Finance'));
 for(const c of ['BTC'])try{
  const [t,k]=await Promise.all([J(`${BN}ticker/24hr?symbol=${c}USDT`),J(`${BN}klines?symbol=${c}USDT&interval=1h&limit=48`)]);
  out.push(card(c,t.lastPrice,+t.priceChangePercent,k.map(x=>+x[4]),'Live, Binance'));
 }catch(e){out.push(`<div><small>${c}</small><br>Unavailable</div>`)}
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
 id('cex').innerHTML=table(['Coin','Binance','OKX','Bybit','Coinbase (USD)','Spread'],rows);
}
async function dex(){
 try{
  const [meta,ctx]=await J('https://api.hyperliquid.xyz/info',{method:'POST',headers:{'Content-Type':'application/json'},body:'{"type":"metaAndAssetCtxs"}'});
  const l=meta.universe.map((u,i)=>({c:u.name,...ctx[i]})).sort((a,b)=>b.dayNtlVlm-a.dayNtlVlm).slice(0,10);
  id('hl').innerHTML=table(['Perp','Price','24h','Funding/hr','OI'],l.map(x=>[esc(x.c),n(x.markPx,4),pc((x.markPx/x.prevDayPx-1)*100),(x.funding*100).toFixed(4)+'%','$'+big(x.openInterest*x.markPx)]));
 }catch(e){id('hl').innerHTML=table([],[])}
 const res=await Promise.allSettled(['SOL/USDC','WETH/USDC','WBTC/USDC'].map(q=>J('https://api.dexscreener.com/latest/dex/search?q='+q)));
 const pairs=res.flatMap(r=>r.value?.pairs||[]).filter(p=>p.liquidity?.usd>1e6).sort((a,b)=>b.volume.h24-a.volume.h24).slice(0,12);
 id('dex').innerHTML=table(['Pair','DEX / chain','USD price','24h','Volume','Liquidity'],pairs.map(p=>[`<a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.baseToken.symbol)}/${esc(p.quoteToken.symbol)}</a>`,esc(p.dexId+' / '+p.chainId),n(p.priceUsd),pc(p.priceChange?.h24||0),'$'+big(p.volume.h24),'$'+big(p.liquidity.usd)]));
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
  'US Core PCE (Fed favorite)','US Retail Sales','Options Expiry (monthly)'];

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
 all.push({name:'Initial Jobless Claims',flag:'🇺🇸',d:nextJoblessClaims(new Date(t0))},{name:'Options Expiry (monthly)',flag:'📈',d:nextOptionsExpiry(new Date(t0))});
 const up=all.filter(x=>x.d>=t0).sort((a,b)=>a.d-b.d).slice(0,6);
 const html=up.map(x=>`<div class="box"><small>${x.d.toLocaleDateString('en-GB',{timeZone:'UTC',dateStyle:'medium'})}</small><br><b>${x.flag} ${esc(x.name)}</b></div>`).join('');
 id('cal').innerHTML=html;id('agenda').innerHTML=html;
}
@@BOARD@@
const DATA=@@DATA@@;
function btns(el,names,on,fn){el.innerHTML='';names.forEach((t,i)=>{const b=document.createElement('button');b.textContent=t;b.setAttribute('aria-pressed',i===on);b.onclick=()=>fn(i);el.appendChild(b)})}
const S=DATA.s,G=DATA.g;
const mean=a=>a.reduce((s,x)=>s+x,0)/a.length,sd=a=>{const m=mean(a);return Math.sqrt(mean(a.map(x=>(x-m)**2)))||1e-9};
const px=k=>S[k].map(x=>x[1]),ret=p=>p.slice(1).map((v,i)=>Math.log(v/p[i]));
const chg=(p,d)=>(p.at(-1)/p[Math.max(0,p.length-1-d)]-1)*100,sma=(p,d)=>mean(p.slice(-d));
function st(k){const p=px(k),r=ret(p),v=sd(r.slice(-21));return{k,last:p.at(-1),d:chg(p,1),w:chg(p,5),m:chg(p,21),q:chg(p,63),vol:v*Math.sqrt(k in {Bitcoin:1,Ethereum:1,Solana:1}?365:252)*100,dd:(p.at(-1)/Math.max(...p)-1)*100,z:(p.at(-1)-sma(p,50))/sd(p.slice(-50)),mom:Math.log(p.at(-1)/p.at(-Math.min(64,p.length)))/(v*Math.sqrt(63)),t:(p.at(-1)>sma(p,50))+(sma(p,50)>sma(p,200)),ma:sma(p,50)}}
const box=(h,b,note='')=>`<div class="box scroll"><h2>${h}</h2>${note?`<p>${note}</p>`:''}${b}</div>`;
const num=(x,s='')=>`<span class="${x<0?'down':'up'}">${x>0?'+':''}${x.toFixed(2)}${s}</span>`;
function widget(el,name,cfg){const w=document.createElement('div');w.className='box tradingview-widget-container';w.innerHTML='<div class="tradingview-widget-container__widget" style="height:520px"></div>';
 const c=document.createElement('script');c.async=true;c.src='https://s3.tradingview.com/external-embedding/embed-widget-'+name+'.js';
 c.textContent=JSON.stringify({width:'100%',height:520,colorTheme:document.documentElement.classList.contains('light')?'light':'dark',locale:'en',...cfg});w.appendChild(c);el.appendChild(w)}
const MT=[['Equities',['Indices','Tech stocks'],'stock-heatmap',{dataSource:'SPX500',blockSize:'market_cap_basic',blockColor:'change',grouping:'sector',hasTopBar:true}],
['Crypto',['Crypto'],'crypto-coins-heatmap',{dataSource:'Crypto',blockSize:'market_cap_calc',blockColor:'change'}],
['Rates, commodities & FX',['Macro'],'forex-cross-rates',{currencies:['USD','EUR','GBP','JPY','AUD','CNY','IDR']}]];
function market(k=0){const[,groups,w,cfg]=MT[k];btns(id('tvtabs'),MT.map(x=>x[0]),k,market);
 const names=groups.flatMap(g=>G[g]).filter(n=>S[n]),a=names.map(st),el=id('mk');
 el.innerHTML=box('Risk and return monitor',table(['Asset','Last','1D','1W','1M','3M','Ann. vol (21D)','From 1Y high','Z vs 50D'],a.map(x=>[x.k,n(x.last),num(x.d,'%'),num(x.w,'%'),num(x.m,'%'),num(x.q,'%'),x.vol.toFixed(1)+'%',num(x.dd,'%'),num(x.z)])))
 +`<p><b>Breadth:</b> ${a.filter(x=>x.last>x.ma).length} of ${a.length} above their 50-day average.</p>`
 +(k===1?box('Order book depth (Binance spot)','<div id="depth">Loading…</div>','Resting liquidity near mid price. Positive imbalance means more bids than asks.')+box('Hyperliquid perps','<div id="hl"></div>')+box('Prices across exchanges','<div id="cex"></div>')+box('Most active DEX pairs','<div id="dex"></div>'):'');
 widget(el,w,cfg);if(k===1){cex();dex();depth()}}
async function depth(){const rows=[];for(const c of['BTC','ETH','SOL'])try{const b=await J(`${BN}depth?symbol=${c}USDT&limit=5000`),mid=(+b.bids[0][0]+ +b.asks[0][0])/2;
 const sum=(s,pc)=>s.filter(x=>Math.abs(x[0]/mid-1)<=pc).reduce((t,x)=>t+x[0]*x[1],0);
 for(const pc of[.001,.005,.01]){const B=sum(b.bids,pc),A=sum(b.asks,pc),full=Math.abs(b.bids.at(-1)[0]/mid-1)>=pc&&Math.abs(b.asks.at(-1)[0]/mid-1)>=pc;rows.push([c,'±'+pc*100+'%'+(full?'':' (partial)'),'$'+big(B),'$'+big(A),num((B-A)/(B+A)*100,'%')])}}catch(e){}
 if(id('depth'))id('depth').innerHTML=table(['Coin','Band','Bids','Asks','Imbalance'],rows)}
const dv=x=>{const v=Math.max(-1,Math.min(1,x));return`<div class="dv"><i style="${v<0?'right':'left'}:50%;width:${Math.abs(v)*50}%;background:${v<0?'#f0616d':'#2fbf71'}"></i></div>`};
const kpi=(l,v,c='')=>`<div class="kpi q"><small>${l}</small><b class="${c}">${v}</b></div>`;
function signal(){let L=0,Sh=0,N=0;const h=SECTIONS.map(s=>{const rows=s.assets.map(a=>{let u=0,m=0;for(const k in C){const v=(C[k][a.id]||0)*(DIR[k]||0);u+=v;m+=Math.abs(v)}return{id:a.id,r:m?u/m:0}}).sort((a,b)=>b.r-a.r);
 return box(s.label,rows.map(({id,r})=>{const t=r>=.3?'LONG':r<=-.3?'SHORT':'NEUTRAL';t=='LONG'?L++:t=='SHORT'?Sh++:N++;return`<div class="sg q"><b>${id}</b>${dv(r)}<span>${num(r)}</span><span class="bd ${r>=.3?'up':r<=-.3?'down':''}">${t}</span></div>`}).join(''))}).join('');
 id('sig').innerHTML=`<div class="tiles wide">${kpi('Long',L,'up')}${kpi('Short',Sh,'down')}${kpi('Neutral',N)}</div>`+h;id('snote').textContent=`Direction of all FRED indicators, data as of ${ASOF}. Score from -1 to +1. Not investment advice.`}
const CA=['S&P 500','Nasdaq','Nikkei','IHSG','VIX','Dollar Index','Yield US 10Y','Gold','Brent Oil','EUR/USD','Bitcoin','Ethereum'].filter(k=>S[k]);
// returns on dates shared by all assets
function panel(){const m=CA.map(k=>new Map(S[k])),days=[...m[0].keys()].filter(d=>m.every(x=>x.has(d)));return m.map(x=>ret(days.map(d=>x.get(d))))}
const corr=(a,b)=>{const x=mean(a),y=mean(b);return mean(a.map((v,i)=>(v-x)*(b[i]-y)))/sd(a)/sd(b)};
const matrix=R=>R.map(a=>R.map(b=>corr(a,b)));
function eig1(M){let v=M.map(()=>1),l=0;for(let i=0;i<60;i++){const w=M.map(r=>r.reduce((s,x,j)=>s+x*v[j],0));l=Math.hypot(...w);v=w.map(x=>x/l)}return l/M.length}
function mst(M){const inT=[0],e=[];while(inT.length<M.length){let b;for(const i of inT)M[i].forEach((c,j)=>{if(!inT.includes(j)){const d=Math.sqrt(Math.max(0,2*(1-c)));if(!b||d<b[2])b=[i,j,d,c]}});inT.push(b[1]);e.push(b)}return e}
let src0=0,k0=-2;
function shock(){if(CA.length<3){id('qc').textContent='Not enough data.';return}
 const R=panel(),now=R.map(r=>r.slice(-30)),M=matrix(now),L=matrix(R),N=CA.length;
 const heat=`<table class="hm q"><tr><th></th>${CA.map(k=>`<th>${k}</th>`).join('')}</tr>${M.map((r,i)=>`<tr><td>${CA[i]}</td>${r.map(c=>`<td style="background:rgba(${c<0?'240,97,109':'47,191,113'},${Math.abs(c)*.75})">${c.toFixed(2)}</td>`).join('')}</tr>`).join('')}</table>`;
 const pos=CA.map((_,i)=>[300+230*Math.cos(i/N*6.283),210+165*Math.sin(i/N*6.283)]);
 const net=`<svg viewBox="0 0 600 420" style="height:auto;max-width:44rem;stroke-width:1">${mst(M).map(([i,j,,c])=>`<line x1="${pos[i][0]}" y1="${pos[i][1]}" x2="${pos[j][0]}" y2="${pos[j][1]}" stroke="${c<0?'#f0616d':'#2fbf71'}" stroke-width="${1+Math.abs(c)*6}"/>`).join('')}${pos.map((p,i)=>`<circle cx="${p[0]}" cy="${p[1]}" r="6" fill="currentColor"/><text x="${p[0]}" y="${p[1]-12}" text-anchor="middle" fill="currentColor" stroke="none" font-size="13">${CA[i]}</text>`).join('')}</svg>`;
 const br=[];M.forEach((r,i)=>r.forEach((c,j)=>{if(j>i)br.push([CA[i]+' / '+CA[j],c,L[i][j],c-L[i][j]])}));br.sort((a,b)=>Math.abs(b[3])-Math.abs(a[3]));
 const hist=[];for(let t=30;t<=R[0].length;t+=3)hist.push(eig1(matrix(R.map(r=>r.slice(t-30,t)))));const ar=eig1(M),pct=hist.filter(x=>x<=ar).length/hist.length*100;
 const move=sd(now[src0])*k0;
 id('qc').innerHTML=`<div class="tiles">${kpi('PC1 variance',(ar*100).toFixed(0)+'%')}${kpi('1Y percentile',pct.toFixed(0),pct>70?'down':'up')}${kpi('Average |ρ|',mean(br.map(x=>Math.abs(x[1]))).toFixed(2))}${kpi('Breaks above 0.4',br.filter(x=>Math.abs(x[3])>.4).length)}${kpi('Regime',pct>70?'Herding':pct<30?'Dispersed':'Normal')}</div>`
 +box('Absorption ratio, past year',`<svg viewBox="0 0 300 100" preserveAspectRatio="none" style="height:9rem;color:var(--a)"><polyline vector-effect="non-scaling-stroke" points="${hist.map((v,i)=>`${i/(hist.length-1||1)*300},${95-(v-Math.min(...hist))/((Math.max(...hist)-Math.min(...hist))||1)*90}`).join(' ')}"/></svg>`,'Share of variance in the first component. Rising means diversification is weakening.')
 +box('Conditional shock propagation',`<p><select id="ss">${CA.map((k,i)=>`<option value="${i}" ${i==src0?'selected':''}>${k}</option>`).join('')}</select> <select id="sk">${[-3,-2,-1,1,2,3].map(k=>`<option ${k==k0?'selected':''} value="${k}">${k>0?'+':''}${k} sigma</option>`).join('')}</select> = ${(move*100).toFixed(2)}% daily move</p>`+table(['Asset','Expected move','Beta','Correlation','R²'],CA.map((k,j)=>[k,j,M[src0][j]*sd(now[j])/sd(now[src0])]).filter(x=>x[1]!=src0).map(([k,j,b])=>[k,b*move*100,b,M[src0][j]]).sort((a,b)=>Math.abs(b[1])-Math.abs(a[1])).map(([k,e,b,c])=>[k,num(e,'%'),b.toFixed(2),c.toFixed(2),(c*c).toFixed(2)])),'Linear estimate from the last 30 shared sessions. Low R² means a weak relationship. Yield is measured as a relative change.')
 +box('Correlation matrix, 30 sessions',heat)+box('Minimum spanning tree',net,'The strongest links by distance √(2(1−ρ)). Green is positive, red is negative.')
 +box('Largest correlation breaks',br.slice(0,8).map(x=>`<div class="sg q" style="grid-template-columns:minmax(9rem,14rem) 1fr 3.5rem 7rem"><span>${x[0]}</span>${dv(x[3])}<span>${num(x[3])}</span><small>1Y ${x[2].toFixed(2)} → ${x[1].toFixed(2)}</small></div>`).join(''),'Current 30-session correlation against the 1-year level.');
 id('ss').onchange=e=>{src0=+e.target.value;shock()};id('sk').onchange=e=>{k0=+e.target.value;shock()}}
function outlook(){const F=[['Equity trend','S&P 500',1],['Growth leadership','Nasdaq',1],['Volatility','VIX',-1],['Dollar','Dollar Index',-1],['Rates','Yield US 10Y',-1],['Oil impulse','Brent Oil',-1],['Crypto risk appetite','Bitcoin',1]].filter(f=>S[f[1]]).map(([name,k,s])=>{const x=st(k),score=Math.max(-1,Math.min(1,s*(.6*x.mom+.4*x.z/2)));return{name,x,score}});
 if(F.length<4){id('out').innerHTML=box('Outlook','Not enough market data.');return}
 const c=Math.round(mean(F.map(f=>f.score))*100),reg=c>=25?'Risk-on':c<=-25?'Risk-off':'Neutral / transition',agree=F.filter(f=>Math.sign(f.score)===Math.sign(c)).length;
 const s=[...F].sort((a,b)=>b.score-a.score),all=Object.values(G).flat().filter(k=>S[k]&&k!=='VIX'&&k!=='Yield US 10Y').map(st).sort((a,b)=>b.mom-a.mom);
 const lv=all.filter(x=>['S&P 500','Bitcoin','Gold','Dollar Index','Brent Oil'].includes(x.k));
 const col=c>=25?'#2fbf71':c<=-25?'#f0616d':'#e0b040',an=Math.PI*(1-(c+100)/200);
 id('out').innerHTML=`<div class="grid"><div class="box" style="text-align:center"><svg viewBox="0 0 200 115" style="height:auto;max-width:22rem"><path d="M20 100A80 80 0 0 1 180 100" stroke="var(--l)" stroke-width="14"/><line x1="100" y1="100" x2="${100+70*Math.cos(an)}" y2="${100-70*Math.sin(an)}" stroke="${col}" stroke-width="4"/><circle cx="100" cy="100" r="6" fill="${col}" stroke="none"/></svg><h1 style="color:${col}">${c>0?'+':''}${c}</h1><h3>${reg}</h3><p>${agree} of ${F.length} factors agree. Support: ${s[0].name}. Drag: ${s.at(-1).name}.</p></div>`
 +box('Factor attribution',s.map(f=>`<div class="sg q" style="grid-template-columns:9rem 1fr 3.5rem"><span>${f.name}</span>${dv(f.score)}<span>${num(f.score)}</span></div>`).join(''),'60% volatility-adjusted 3M momentum plus 40% distance from the 50D average, capped at ±1.')+'</div>'
 +box('Levels that change the view',table(['Asset','Last','50D average','Gap','Trigger'],lv.map(x=>[x.k,n(x.last),n(x.ma),num((x.last/x.ma-1)*100,'%'),`A close ${x.last>x.ma?'below':'above'} ${n(x.ma)} flips the short-term trend`])))
 +box('Cross-asset momentum ranking',table(['Asset','Risk-adjusted momentum','Trend','Ann. vol'],all.map(x=>[x.k,num(x.mom),['Down','Mixed','Up'][x.t],x.vol.toFixed(1)+'%'])),'A rules-based read of price data, not investment advice.')}
function show(){
 const v=['brief','market','macro','signal','shock'].includes(location.hash.slice(1))?location.hash.slice(1):'today';
 $('[data-page]').forEach(p=>p.hidden=p.dataset.page!==v);
 $('[data-v]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.v===v));
 if(done[v])return;done[v]=1;
 if(v==='market'){market(0);setInterval(()=>{if(location.hash==='#market'&&id('hl')){cex();dex();depth()}},60000)}
 if(v==='signal')signal();if(v==='shock')shock();if(v==='macro')outlook();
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
onhashchange=show;calendar();show();filter();prices();setInterval(prices,120000);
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
                    raise ValueError("empty feed")
                data[cat] += got[:15]
            except Exception as ex:
                print(f"{name}: {ex}", file=sys.stderr)
                failed.append(name)
        data[cat].sort(reverse=True)
    if not any(data.values()):
        sys.exit("All feeds failed; keeping the previous site.")
    out = Path("public")
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(render(data, failed), encoding="utf-8")
    (out / "sw.js").write_text(SW)
    for n in (192, 512):
        (out / f"icon-{n}.png").write_bytes(png(n))
    (out / "manifest.json").write_text(json.dumps({"name": "Hola Bitches", "short_name": "Hola", "start_url": "./", "display": "standalone",
        "background_color": "#090d13", "theme_color": "#090d13",
        "icons": [{"src": f"icon-{n}.png", "sizes": f"{n}x{n}", "type": "image/png"} for n in (192, 512)]}))
    print("site written")

if __name__ == "__main__":
    main()
