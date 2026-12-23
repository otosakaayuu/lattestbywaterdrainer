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
 "World": {"BBC": "https://feeds.bbci.co.uk/news/world/rss.xml", "Al Jazeera": "https://www.aljazeera.com/xml/rss/all.xml", "The Guardian": "https://www.theguardian.com/world/rss"},
 "Indonesia": {"Antara": "https://en.antaranews.com/rss/news.xml"},
 "Politik": {"NPR": "https://feeds.npr.org/1014/rss.xml"},
 "Economy & Markets": {"BBC Business": "https://feeds.bbci.co.uk/news/business/rss.xml", "CNBC": "https://www.cnbc.com/id/100003114/device/rss/rss.html"},
 "Crypto": {"CoinDesk": "https://www.coindesk.com/arc/outboundfeeds/rss/", "Decrypt": "https://decrypt.co/feed"},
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
    return (f'<article><details><summary><time>{datetime.fromtimestamp(i[0], WIB):%H:%M}</time><i class="dot {tone}"></i>'
            f'<span>{E(i[2])}</span>{tag}<em>{E(i[1])}</em></summary><div class="more"><p>{E(i[4])}</p>{note} {a(i)}</div></details></article>')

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

def load_market():
    for name, sym in [x for g in GROUPS.values() for x in g] + [("QQQ", "QQQ")]:
        try:
            r = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/" + requests.utils.quote(sym),
                             params={"range": "3mo", "interval": "1d"}, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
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
    return f'<div class="charts two">{big}</div><div class="box"><h2>Relative strength, past month</h2>{bars}</div>{groups}<small>3-month charts from Yahoo Finance, as of the last site update.</small>'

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

SHOCKS_EN = [{'title': 'Gold rises', 'ctx': 'Usually driven by lower real yields, a weaker USD, or risk-off and geopolitical stress. Each ripples differently.', 'chain': [{'a': 'USDJPY', 'd': 'dn', 'w': 'Weaker dollar lifts JPY'}, {'a': 'DXY', 'd': 'dn', 'w': 'Gold and the dollar usually move inversely'}, {'a': 'BTC', 'd': 'up', 'w': 'Lower real yields favour hard-money assets'}, {'a': 'SILVER', 'd': 'up', 'w': 'Follows gold with more leverage'}, {'a': 'US10Y', 'd': 'dn', 'w': 'Falling real yields pull the 10Y down'}, {'a': 'SPY/QQQ', 'd': 'neutral', 'w': 'Down if risk-off, up if driven by a weak dollar'}]}, {'title': 'DXY rises', 'ctx': 'The dollar wrecking ball: pressure on most USD-priced assets and a broad risk-off signal.', 'chain': [{'a': 'GOLD', 'd': 'dn', 'w': 'Costlier for non-USD buyers'}, {'a': 'BTC/ETH', 'd': 'dn', 'w': 'USD-priced and hit by risk-off'}, {'a': 'OIL', 'd': 'dn', 'w': 'Costlier outside the US'}, {'a': 'EURUSD', 'd': 'dn', 'w': 'Direct inverse of DXY'}, {'a': 'AUDUSD', 'd': 'dn', 'w': 'Risk currency under double pressure'}, {'a': 'USDJPY', 'd': 'up', 'w': 'Dollar gains against the yen'}]}, {'title': 'VIX rises', 'ctx': 'Fear mode: risk currencies are sold and safe havens bought.', 'chain': [{'a': 'AUDJPY', 'd': 'dn', 'w': 'Risk currency sold, haven bought'}, {'a': 'AUDCHF', 'd': 'dn', 'w': 'Same logic against the franc'}, {'a': 'GOLD', 'd': 'up', 'w': 'Classic safe haven'}, {'a': 'BTC/ALT', 'd': 'dn', 'w': 'High-beta assets sold first'}, {'a': 'USDJPY', 'd': 'dn', 'w': 'Haven demand for yen'}, {'a': 'COPPER', 'd': 'dn', 'w': 'Demand outlook deteriorates'}]}, {'title': 'US10Y rises', 'ctx': 'Higher for longer: rising inflation expectations or a strong economy.', 'chain': [{'a': 'GOLD', 'd': 'dn', 'w': 'Higher opportunity cost of holding gold'}, {'a': 'QQQ', 'd': 'dn', 'w': 'Future earnings discounted harder'}, {'a': 'USDJPY', 'd': 'up', 'w': 'US-Japan rate gap widens'}, {'a': 'BTC', 'd': 'dn', 'w': 'Yield competes with a zero-yield asset'}, {'a': 'EURUSD', 'd': 'dn', 'w': 'US yields attract capital'}, {'a': 'USDCHF', 'd': 'up', 'w': 'US yields exceed Swiss yields'}]}, {'title': 'Fed hikes rates', 'ctx': "Don't fight the Fed: a direct, fast signal across every asset class.", 'chain': [{'a': 'BTC/ALT', 'd': 'dn', 'w': 'No yield and a high risk premium'}, {'a': 'EURUSD', 'd': 'dn', 'w': 'Rate gap favours the dollar'}, {'a': 'USDJPY', 'd': 'up', 'w': 'US-Japan rate gap widens'}, {'a': 'QQQ', 'd': 'dn', 'w': 'Long-duration valuations compress'}, {'a': 'GOLD', 'd': 'dn', 'w': 'Strong dollar and higher real yields'}, {'a': 'USDCAD', 'd': 'up', 'w': 'If the BoC does not follow'}]}, {'title': 'Copper rallies', 'ctx': 'Dr. Copper: rising prices point to real industrial demand and global growth.', 'chain': [{'a': 'AUDUSD', 'd': 'up', 'w': 'Commodity exporter benefits'}, {'a': 'AUDJPY', 'd': 'up', 'w': 'Risk-on lifts AUD, weakens JPY'}, {'a': 'EURAUD', 'd': 'dn', 'w': 'AUD outperforms'}, {'a': 'OIL', 'd': 'up', 'w': 'Stronger growth, more energy demand'}, {'a': 'SPY/QQQ', 'd': 'up', 'w': 'Healthier earnings'}, {'a': 'GOLD', 'd': 'dn', 'w': 'Rotation out of havens'}]}, {'title': 'Fed QE (WALCL up)', 'ctx': 'Balance sheet expansion floods markets with liquidity, historically bullish for risk assets.', 'chain': [{'a': 'BTC', 'd': 'up', 'w': 'Highly sensitive to global liquidity'}, {'a': 'GOLD', 'd': 'up', 'w': 'Inflation hedge demand'}, {'a': 'AUDJPY', 'd': 'up', 'w': 'Carry trades return'}, {'a': 'AUDCHF', 'd': 'up', 'w': 'Haven franc weakens'}, {'a': 'SPY/QQQ', 'd': 'up', 'w': 'Liquidity supports equities'}, {'a': 'USDJPY', 'd': 'dn', 'w': 'More dollar supply'}]}, {'title': 'NFP beat', 'ctx': 'Stronger jobs than expected lead markets to price a more hawkish Fed.', 'chain': [{'a': 'DXY', 'd': 'up', 'w': 'Hawkish repricing'}, {'a': 'USDJPY', 'd': 'up', 'w': 'Strong dollar, patient BoJ'}, {'a': 'GOLD', 'd': 'dn', 'w': 'Dollar and rate expectations rise'}, {'a': 'BTC', 'd': 'dn', 'w': 'Fed pivot priced out'}, {'a': 'AUDUSD', 'd': 'dn', 'w': 'Dollar strength'}, {'a': 'SPY', 'd': 'neutral', 'w': 'Better earnings but higher discount rates'}]}, {'title': 'Oil rallies', 'ctx': 'Effects differ by country: exporters gain, importers lose.', 'chain': [{'a': 'USDCAD', 'd': 'dn', 'w': 'Canadian dollar strengthens'}, {'a': 'CADJPY', 'd': 'up', 'w': 'Exporter gains, importer loses'}, {'a': 'USDJPY', 'd': 'up', 'w': "Japan's trade deficit widens"}, {'a': 'AUDUSD', 'd': 'up', 'w': 'Energy exporter benefits'}, {'a': 'CPI', 'd': 'up', 'w': 'Inflation pressure keeps the Fed hawkish'}, {'a': 'SPY', 'd': 'neutral', 'w': 'Good if demand-driven, bad if supply shock'}]}, {'title': 'Weak China PMI', 'ctx': 'China is the main demand engine for commodities, so a slowdown ripples worldwide.', 'chain': [{'a': 'COPPER', 'd': 'dn', 'w': 'China uses about half of world supply'}, {'a': 'AUDUSD', 'd': 'dn', 'w': 'Heavy export exposure to China'}, {'a': 'OIL', 'd': 'dn', 'w': 'Demand outlook falls'}, {'a': 'EURJPY', 'd': 'dn', 'w': 'Yen bought in risk-off'}, {'a': 'GOLD', 'd': 'up', 'w': 'Recession hedging'}, {'a': 'IRON', 'd': 'dn', 'w': 'Demand is concentrated in China'}]}, {'title': 'Hawkish BoJ surprise', 'ctx': 'Can trigger a fast global unwind of yen carry trades.', 'chain': [{'a': 'USDJPY', 'd': 'dn', 'w': 'Sharp yen rally'}, {'a': 'AUDJPY', 'd': 'dn', 'w': 'Carry unwind'}, {'a': 'CADJPY', 'd': 'dn', 'w': 'Carry unwind'}, {'a': 'BTC/ALT', 'd': 'dn', 'w': 'Deleveraging hits risk assets'}, {'a': 'SPY', 'd': 'dn', 'w': 'Global risk-off'}, {'a': 'GOLD', 'd': 'up', 'w': 'Haven bid as volatility jumps'}]}, {'title': 'CPI beat', 'ctx': 'Sticky inflation makes a Fed pivot less likely.', 'chain': [{'a': 'DXY', 'd': 'up', 'w': 'Hawkish Fed expectations'}, {'a': 'USDJPY', 'd': 'up', 'w': 'Policy gap widens'}, {'a': 'GOLD', 'd': 'neutral', 'w': 'Hedge bid first, pressure if rates rise'}, {'a': 'BTC', 'd': 'dn', 'w': 'No pivot expected'}, {'a': 'SPY/QQQ', 'd': 'dn', 'w': 'Valuations compress'}, {'a': 'EURUSD', 'd': 'dn', 'w': 'Dollar strength'}]}]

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
        return js + "const SHOCKS=" + json.dumps(SHOCKS_EN) + ";" + f"const DIR={json.dumps(dirs)},ASOF={json.dumps(max(v['date'] for v in m.values()))};"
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
    run = "".join(f'<section data-cat="{E(c)}"><h2>{E(c)}</h2>' + "".join(story(i) for i in v[:15]) + "</section>" for c, v in data.items() if v)
    o = odds()
    parts = {"DATE": f"{datetime.now(WIB):%d %b %Y, %H:%M} WIB" + (f". Failed feeds: {', '.join(failed)}" if failed else ""),
        "TREND": trend, "SUM": summary(data), "BOARD": board(), "MARKET": market_html(), "PULSE": pulse(data), "IDX": json.dumps(indices() + [[n, MARKET[k][0], MARKET[k][1], MARKET[k][3]] for n, k in (("GOLD", "Gold"), ("OIL (Brent)", "Brent Oil")) if k in MARKET]), "COVER": cover, "LEADH": a(lead[0]), "LEADP": E(lead[0][4]), "LEADS": src(lead[0]),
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
main>[data-page]:not([data-page=today]){max-width:82rem;margin:0 auto 3rem}
.ph{padding:1.8rem 0 1rem;border-bottom:1px solid var(--l);margin-bottom:1.2rem} .ph h2{font-size:2rem!important;color:var(--fg)!important;margin:0!important}
[data-page]:not([data-page=today]) :is(.box,.ch){border-radius:6px} [data-page]:not([data-page=today]) .box{padding:1.3rem}
[data-page]:not([data-page=today]) th{color:var(--dim);font-weight:600;border-bottom:2px solid var(--l)} [data-page]:not([data-page=today]) td{padding:.55rem .5rem;font-variant-numeric:tabular-nums}
tbody tr:hover td{background:color-mix(in srgb,var(--a) 7%,transparent)}
[data-page]:not([data-page=today]) button{border-radius:5px} .run section{background:var(--card);border:1px solid var(--l);border-radius:6px;padding:0 1.2rem;margin-bottom:1.2rem} .run section h2{color:var(--fg);padding-top:1rem;margin:0} .run article:last-child{border:0}
</style>
<div class="w head"><div><h1>Hola Bitches</h1><small>thx me latter</small></div><div><small>@@DATE@@</small> <button id="theme">Dark / light</button></div></div>
<nav><div class="w row"><button data-v="today">Today</button><button data-v="brief">Full briefing</button><button data-v="market">Markets</button><button data-v="signal">Signals &amp; simulator</button><button data-v="shock">Correlation shocks</button><button data-v="macro">Outlook</button></div></nav>
<main class="w">
<div data-page="today"><div class="nums" id="nums"></div><div class="trend">@@TREND@@</div>
<div class="hero">@@COVER@@<div><em>Today's focus</em><h1>@@LEADH@@</h1></div></div><div class="top4">@@TOP@@</div>
<div class="cols"><div>
<div class="box lead"><h2>Top story at a glance</h2><p>@@LEADP@@</p>@@LEADS@@<p><b>Coverage:</b> @@COUNT@@</p><ul>@@OLDER@@</ul></div>

<h2>Latest news</h2>@@WIRES@@</div>
<aside>@@ODDS@@<section class="box"><h2>Upcoming events</h2><div id="agenda"></div></section></aside></div></div>
<div data-page="brief" class="run"><header class="ph"><h2>Full briefing</h2><p>Every headline by topic. Open a story for its summary.</p></header><div class="row"><button data-c="">All</button>@@CHIPS@@</div><p><input id="q" type="search" placeholder="Search headlines" aria-label="Search headlines"></p>@@RUN@@</div>
<div data-page="market"><header class="ph"><h2>Markets</h2><p>Indices, stocks, macro and live crypto.</p></header><div class="row" id="tvtabs"></div><div class="box" id="tv"></div>@@MARKET@@<h2>Live crypto</h2><div class="grid"><div class="box"><h3>Prices across exchanges</h3><div id="cex"></div></div><div class="box"><h3>Hyperliquid</h3><div id="hl"></div></div><div class="box wide"><h3>Most active DEX pairs</h3><div id="dex"></div></div></div></div>
<div data-page="signal"><header class="ph"><h2>Signals and simulator</h2><p>How macro indicators lean for each asset.</p></header><div class="row" id="mode"></div><div id="inds"></div><p id="snote"></p><div class="grid" id="sig"></div></div>
<div data-page="shock"><header class="ph"><h2>Correlation shocks</h2><p>What usually moves when one variable jumps.</p></header><div class="row" id="shtabs"></div><div class="box scroll" id="shbody"></div></div>
<div data-page="macro"><header class="ph"><h2>Outlook</h2><p>The market read, its drivers and what comes next.</p></header>@@SUM@@<h2>Next on the calendar</h2><div id="cal" class="grid"></div></div>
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
const TV=[['Stock heatmap','stock-heatmap',{dataSource:'SPX500',blockSize:'market_cap_basic',blockColor:'change',grouping:'sector',hasTopBar:true}],
['Crypto heatmap','crypto-coins-heatmap',{dataSource:'Crypto',blockSize:'market_cap_calc',blockColor:'change',hasTopBar:true}],
['Economic calendar','events',{countryFilter:'us,eu,gb,jp,cn,id',importanceFilter:'0,1'}],
['Forex strength','forex-heat-map',{currencies:['USD','EUR','GBP','JPY','AUD','CAD','CHF','CNY','IDR']}],
['Crypto screener','screener',{market:'crypto',screener_type:'crypto_mkt',displayCurrency:'USD'}],
['Chart','advanced-chart',{symbol:'OANDA:XAUUSD',interval:'60',allow_symbol_change:true}]];
function btns(el,names,on,fn){el.innerHTML='';names.forEach((t,i)=>{const b=document.createElement('button');b.textContent=t;b.setAttribute('aria-pressed',i===on);b.onclick=()=>fn(i);el.appendChild(b)})}
function tv(k){btns(id('tvtabs'),TV.map(x=>x[0]),k,tv);const box=id('tv');box.innerHTML='<div class="tradingview-widget-container" style="height:600px"><div class="tradingview-widget-container__widget" style="height:100%"></div></div>';
 const c=document.createElement('script');c.async=true;c.src='https://s3.tradingview.com/external-embedding/embed-widget-'+TV[k][1]+'.js';
 c.textContent=JSON.stringify({width:'100%',height:600,colorTheme:document.documentElement.classList.contains('light')?'light':'dark',theme:'dark',locale:'en',...TV[k][2]});box.firstChild.appendChild(c)}
let sim=false,si='DXY',sd=1;
function signal(){btns(id('mode'),['Live data','Simulator'],+sim,i=>{sim=!!i;signal()});
 const box=id('inds');box.innerHTML='';
 if(sim){IND_GROUPS.forEach(g=>g.inds.forEach(x=>{const b=document.createElement('button');b.textContent=x.id;b.title=x.desc;b.setAttribute('aria-pressed',x.id===si);b.onclick=()=>{si=x.id;signal()};box.appendChild(b)}));
  const d=document.createElement('button');d.textContent=sd>0?'If it rises ▲':'If it falls ▼';d.className=sd>0?'up':'down';d.onclick=()=>{sd=-sd;signal()};box.appendChild(d)}
 id('snote').textContent=sim?`Scenario: ${si} ${sd>0?'rises':'falls'}`:`Combined direction of all FRED indicators, data as of ${ASOF}. Score from -1 to +1. Not investment advice.`;
 id('sig').innerHTML=SECTIONS.map(sec=>'<div class="box"><h2>'+sec.label+'</h2><table>'+sec.assets.map(a=>{let sum=0,max=0;
  for(const k in C){const d=sim?(k===si?sd:0):(DIR[k]||0),v=(C[k][a.id]||0)*d;sum+=v;max+=sim?(d?2:0):Math.abs(v)}
  const r=max?sum/max:0,l=r>=.3?'LONG':r<=-.3?'SHORT':'NEUTRAL',cl=r>=.3?'up':r<=-.3?'down':'';
  return `<tr><td><b>${a.id}</b></td><td><span class="meter"><i style="${r<0?'right':'left'}:50%;width:${Math.abs(r)*50}%;background:${r<0?'#f0616d':'#2fbf71'}"></i></span></td><td>${r>0?'+':''}${r.toFixed(2)}</td><td class="${cl}">${l}</td></tr>`}).join('')+'</table></div>').join('')}
function shock(k){if(!SHOCKS.length){id('shbody').textContent='Data failed to load.';return}
 btns(id('shtabs'),SHOCKS.map(x=>x.title),k,shock);const x=SHOCKS[k];
 id('shbody').innerHTML=`<h2>${x.title}</h2><p>${x.ctx}</p><table><tr><th>Asset</th><th>Direction</th><th style="text-align:left">Why</th></tr>${x.chain.map(c=>`<tr><td><b>${c.a}</b></td><td class="${c.d==='up'?'up':c.d==='dn'?'down':''}">${c.d==='up'?'▲ Up':c.d==='dn'?'▼ Down':'Mixed'}</td><td style="text-align:left;white-space:normal">${c.w}</td></tr>`).join('')}</table>`}
function show(){
 const v=['brief','market','macro','signal','shock'].includes(location.hash.slice(1))?location.hash.slice(1):'today';
 $('[data-page]').forEach(p=>p.hidden=p.dataset.page!==v);
 $('[data-v]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.v===v));
 if(done[v])return;done[v]=1;
 if(v==='market')tv(0);if(v==='signal')signal();if(v==='shock')shock(0);
 if(v==='market'){cex();dex();setInterval(()=>{if(location.hash==='#market'){cex();dex()}},60000)}
 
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
