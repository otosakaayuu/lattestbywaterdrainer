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
    for e in feedparser.parse(r.content).entries[:50]:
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
 "Indonesia": {"Antara": "https://www.antaranews.com/rss/terkini.xml"},
 "Politics": {"NPR": "https://feeds.npr.org/1014/rss.xml"},
 "Economy and markets": {"BBC Business": "https://feeds.bbci.co.uk/news/business/rss.xml", "CNBC": "https://www.cnbc.com/id/100003114/device/rss/rss.html"},
 "Crypto": {"CoinDesk": "https://www.coindesk.com/arc/outboundfeeds/rss/", "Decrypt": "https://decrypt.co/feed"},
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
            if re.search(r" vs\.? |Spread|O/U", m["question"]):
                continue
            if 0.05 < float(p[0]) < 0.95:
                out.append(f'<li>{E(m["question"])} <b>{E(names[0])} {float(p[0]):.0%}</b></li>')
        return "".join(out[:8])
    except Exception as ex:
        print("odds:", ex, file=sys.stderr)
        return ""

# analisa otomatis berbasis kata kunci
THEMES = [
 ("Interest rates", r"\b(rates?|fed|ecb|central bank)\b", "USD, gold, equities, crypto", "Higher-rate signals usually pressure risk assets; cuts tend to help."),
 ("Inflation", r"\b(inflation|cpi|ppi)\b", "USD, bonds, gold", "Hotter inflation raises the odds that rates stay high."),
 ("Geopolitics", r"\b(war|strikes?|missile|ceasefire|sanctions?|military)\b", "Oil, gold, equities", "Escalation tends to lift oil and gold; ceasefires ease them."),
 ("Regulation", r"\b(sec|law|bill|court|regulat\w+|lawsuit|ban)\b", "Affected sector", "Check whether it is in force or only proposed."),
 ("ETFs and institutions", r"\b(etf|institution\w*|fund|treasury)\b", "BTC, ETH, equities", "Large flows can support demand; check the size."),
 ("AI and chips", r"\b(ai|chips?|nvidia|openai|anthropic)\b", "NVDA, Nasdaq, semiconductors", "Shifts expectations for technology capital spending."),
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
    note = f'<div class="an" title="{E(th[3])}"><b>{th[0]}</b> · Watch: {th[2]}<br>{th[3]}</div>' if th else ""
    img = f'<img src="{E(i[5])}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">' if i[5] else ""
    pic = f'<div class="nimg" style="--h:{140 + zlib.crc32(i[1].encode()) % 80}"><span>{E(i[1])}</span>{img}</div>'
    return (f'<article data-tone="{tone}">{pic}<div><h3>{a(i)}</h3><p>{E(i[4])}</p>{src(i)} <span class="tone {tone}">{dict(positif="Positive",netral="Neutral",negatif="Negative")[tone]}</span></div>{note}</article>')

def pulse(data):
    rows = []
    for c, v in data.items():
        t = [analyze(i)[0] for i in v[:12]]
        rows.append(f"<div><b>{E(c)}</b><br><span class='up'>{t.count('positif')} positive</span> · <span class='down'>{t.count('negatif')} negative</span> · {t.count('netral')} neutral</div>")
    return "".join(rows)

CATS.pop("Indonesia", None)

GROUPS = {
 "Indeks": [("S&P 500","^GSPC"),("Nasdaq","^IXIC"),("Dow Jones","^DJI"),("Nikkei","^N225"),("IHSG","^JKSE"),("VIX","^VIX")],
 "Saham teknologi": [("Nvidia","NVDA"),("Apple","AAPL"),("Microsoft","MSFT"),("Alphabet","GOOGL"),("Amazon","AMZN"),("Tesla","TSLA")],
 "Makro": [("Indeks dolar","DX-Y.NYB"),("Yield US 10Y","^TNX"),("Emas","GC=F"),("Minyak Brent","BZ=F"),("EUR/USD","EURUSD=X"),("USD/IDR","IDR=X")],
 "Kripto": [("Bitcoin","BTC-USD"),("Ethereum","ETH-USD"),("Solana","SOL-USD")],
}
MARKET = {}
ETF = {}
def add(group, pairs):
    GROUPS.setdefault(group, []).extend(tuple(p.split(":")) for p in pairs.split(","))
add("Indeks", "Russell 2000:^RUT,FTSE 100:^FTSE,DAX:^GDAXI,Hang Seng:^HSI,Shanghai:000001.SS,KOSPI:^KS11")
add("US sectors", "Technology:XLK,Financials:XLF,Energy:XLE,Health care:XLV,Consumer disc.:XLY,Staples:XLP,Industrials:XLI,Utilities:XLU,Materials:XLB,Real estate:XLRE,Communication:XLC")
add("Saham teknologi", "Meta:META,AMD:AMD,Broadcom:AVGO,TSMC:TSM,Netflix:NFLX,Palantir:PLTR,Micron:MU,Intel:INTC,Oracle:ORCL")
add("Other stocks", "Coinbase:COIN,Strategy:MSTR,JPMorgan:JPM,Exxon:XOM,Berkshire:BRK-B,Visa:V,Eli Lilly:LLY,Walmart:WMT")
add("Makro", "Silver:SI=F,Copper:HG=F,Natural gas:NG=F,WTI crude:CL=F,GBP/USD:GBPUSD=X,USD/JPY:JPY=X,AUD/USD:AUDUSD=X,USD/CNY:CNY=X")
add("Kripto", "XRP:XRP-USD,BNB:BNB-USD,Dogecoin:DOGE-USD,Cardano:ADA-USD,Avalanche:AVAX-USD,Chainlink:LINK-USD")
add("Bitcoin ETFs", "IBIT:IBIT,FBTC:FBTC,GBTC:GBTC,ARKB:ARKB,BITB:BITB")

add("Kripto", "TRON:TRX-USD,Litecoin:LTC-USD,Bitcoin Cash:BCH-USD,Polkadot:DOT-USD,Cosmos:ATOM-USD,Stellar:XLM-USD,Zcash:ZEC-USD,Hedera:HBAR-USD,Ethereum Classic:ETC-USD,Filecoin:FIL-USD,NEAR:NEAR-USD,Aave:AAVE-USD")
add("Saham teknologi", "ServiceNow:NOW,Palo Alto:PANW,Lam Research:LRCX,KLA:KLAC,Marvell:MRVL,CoreWeave:CRWV,Nebius:NBIS,SanDisk:SNDK,Western Digital:WDC,Seagate:STX,Cloudflare:NET,Datadog:DDOG,Airbnb:ABNB,Spotify:SPOT,Alibaba:BABA")
add("Other stocks", "Morgan Stanley:MS,Wells Fargo:WFC,Citigroup:C,American Express:AXP,PayPal:PYPL,SoFi:SOFI,Home Depot:HD,Nike:NKE,Starbucks:SBUX,PepsiCo:PEP,Procter & Gamble:PG,Merck:MRK,AbbVie:ABBV,GE Aerospace:GE,RTX:RTX,Ford:F,GM:GM,Toyota:TM,Circle:CRCL,CleanSpark:CLSK")

def hyperliquid_daily():
    for coin in ("HYPE", "SUI", "UNI", "APT", "ARB", "TAO"):
        try:
            now = int(time.time() * 1000)
            r = requests.post("https://api.hyperliquid.xyz/info", timeout=20, json={"type": "candleSnapshot", "req": {"coin": coin, "interval": "1d", "startTime": now - 366 * 86400000, "endTime": now}})
            r.raise_for_status()
            p = [float(k["c"]) for k in r.json()]
            if len(p) > 22:
                MARKET[coin] = (p[-1], (p[-1]/p[-2]-1)*100, (p[-1]/p[-22]-1)*100, p)
                if (coin, coin) not in GROUPS["Kripto"]:
                    GROUPS["Kripto"].insert(3 if coin == "HYPE" else len(GROUPS["Kripto"]), (coin, coin))
        except Exception as ex:
            print("hl", coin, ex, file=sys.stderr)

def load_market():
    for name, sym in [x for g in GROUPS.values() for x in g] + [("QQQ", "QQQ")]:
        try:
            r = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/" + requests.utils.quote(sym),
                             params={"range": "1y", "interval": "1d"}, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            quote = r.json()["chart"]["result"][0]["indicators"]["quote"][0]
            p = [x for x in quote["close"] if x]
            if sym in ("IBIT", "FBTC", "GBTC", "ARKB", "BITB"):
                ETF[name] = [c * v for c, v in zip(quote["close"], quote.get("volume") or []) if c and v][-30:]
            if len(p) > 22:
                MARKET[name] = (p[-1], (p[-1]/p[-2]-1)*100, (p[-1]/p[-22]-1)*100, p)
        except Exception as ex:
            print(name, ex, file=sys.stderr)

    hyperliquid_daily()

def indices():
    return [[t, MARKET[n][0], MARKET[n][1], MARKET[n][3][-48:]] for n, t in (("S&P 500","S&P 500"), ("QQQ","QQQ"), ("Emas","Gold"), ("Minyak Brent","Brent oil")) if n in MARKET]

FRED = {"WALCL":("WALCL",4,0),"RRPONTSY":("RRPONTSY",20,0),"WTREGEN":("WTREGEN",4,0),"M2SL":("M2SL",3,12),"FEDFUNDS":("FEDFUNDS",3,0),
 "CPIAUCSL":("CPIAUCSL",3,12),"PCEPILFE":("PCEPILFE",3,12),"UNRATE":("UNRATE",3,0),"GDPC1":("GDPC1",1,4),"RECPROUS":("RECPROUS",3,0),"T5YIE":("T5YIE",20,0),
 "US02Y":("DGS2",20,0),"US10Y":("DGS10",20,0),"VIX":("VIXCLS",5,0),"DXY":("DTWEXBGS",20,0),"HG1":("PCOPPUSDM",3,0)}
# perubahan di bawah ini dianggap datar (sama dengan MacroBoard)
FLAT = {"DXY":.3,"VIX":.5,"US02Y":.05,"US10Y":.05,"WALCL":5000,"RRPONTSY":5,"PCEPILFE":.05,"CPIAUCSL":.05,"WTREGEN":5000,
 "UNRATE":.05,"FEDFUNDS":.05,"M2SL":20,"GDPC1":.1,"RECPROUS":.1,"T5YIE":.03,"HG1":50}
MACRO = {}
CURVE = []

def load_curve():
    for label, sid in (("1M","DGS1MO"),("3M","DGS3MO"),("6M","DGS6MO"),("1Y","DGS1"),("2Y","DGS2"),("5Y","DGS5"),("10Y","DGS10"),("30Y","DGS30")):
        try:
            r = requests.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd=2024-01-01", timeout=30)
            r.raise_for_status()
            v = [float(x.split(",")[1]) for x in r.text.strip().split("\n")[1:] if x.split(",")[1].strip() not in ("", ".")]
            CURVE.append([label, v[-1], v[-22], v[-252]])
        except Exception as ex:
            print(sid, ex, file=sys.stderr)

def load_macro():
    for code, (sid, back, yoy) in FRED.items():
        try:
            for attempt in range(3):
                r = requests.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd=2023-01-01", timeout=30)
                if r.ok:
                    break
                time.sleep(3 + attempt * 5)
            r.raise_for_status()
            rows = []
            for line in r.text.strip().split("\n")[1:]:
                d, v = line.split(",")[:2]
                if v.strip() not in ("", "."):
                    rows.append((d, float(v)))
            if yoy:
                by = dict(rows)  # bandingkan tanggal yang sama setahun lalu, bukan mundur sekian baris
                year_ago = lambda d: f"{int(d[:4]) - 1}{d[4:]}"
                rows = [(d, (x / by[year_ago(d)] - 1) * 100) for d, x in rows if year_ago(d) in by]
            v, prev = rows[-1][1], rows[-1-back][1]
            MACRO[code] = {"v": round(v, 2), "prev": round(prev, 2), "date": rows[-1][0], "yoy": bool(yoy),
                           "dir": 0 if abs(v - prev) <= (.05 if code == "M2SL" else FLAT.get(code, 0)) else (v > prev) - (v < prev), "s": [round(x[1], 3) for x in rows[-40:]]}
        except Exception as ex:
            print(code, ex, file=sys.stderr)

def verdict(data):
    rows, score = [], 0
    def mom(n): return MARKET[n][2] if n in MARKET else None
    for name, good_up, limit in (("S&P 500",1,1),("Nasdaq",1,1),("Bitcoin",1,5),("Indeks dolar",-1,1),("Yield US 10Y",-1,2),("Minyak Brent",-1,5),("VIX",0,0)):
        if name not in MARKET: continue
        if name == "VIX":
            x = MARKET[name][0]; pt = 1 if x < 17 else -1 if x > 22 else 0; val = f"{x:.1f}"
        else:
            x = mom(name); pt = good_up * (1 if x > limit else -1 if x < -limit else 0); val = f"{x:+.1f}% / 1M"
        score += pt
        label = {"Indeks dolar":"US Dollar Index","Yield US 10Y":"US 10Y yield","Minyak Brent":"Brent crude"}.get(name, name)
        rows.append(f'<tr><td>{label}</td><td>{val}</td><td class="{"up" if pt>0 else "down" if pt<0 else ""}">{"Supportive" if pt>0 else "Headwind" if pt<0 else "Neutral"}</td></tr>')
    mood = "Not enough data" if len(rows) < 4 else "Risk-on" if score >= 2 else "Risk-off" if score <= -2 else "Mixed"
    line = {"Risk-on":"Conditions favour risk assets.","Risk-off":"Conditions favour caution and defensive assets.","Mixed":"Signals conflict; there is no clear direction.","Not enough data":"Market data is unavailable."}[mood]
    found = [analyze(i) for v in data.values() for i in v[:15]]
    count = {}
    for _, th in found:
        if th: count[th[0]] = count.get(th[0], 0) + 1
    hot = sorted(count.items(), key=lambda x: -x[1])[:4]
    short = f'<div class="box lead"><small>Market regime</small><h2>{mood}</h2><p>{line} Score {score:+d} across {len(rows)} indicators.</p></div>'
    ang = max(-85, min(85, score * 17))
    gauge = f'<div class="box gauge"><svg viewBox="0 0 200 115"><path d="M15 100A85 85 0 0 1 57 26" stroke="#e5707a"/><path d="M60 24A85 85 0 0 1 140 24" stroke="#d9a520"/><path d="M143 26A85 85 0 0 1 185 100" stroke="#4cc38a"/><line x1="100" y1="100" x2="100" y2="30" class="needle" style="--r:{ang}deg"/></svg><h2>{mood}</h2><p>{line}</p></div>'
    views = []
    for cls, names in (("US equities",["S&P 500","Nasdaq","Dow Jones"]),("Technology",["Nvidia","Apple","Microsoft","Alphabet","Amazon","Tesla"]),("Crypto",["Bitcoin","Ethereum","Solana"]),("Gold",["Emas"]),("US dollar",["Indeks dolar"]),("Oil",["Minyak Brent"])):
        l = [n for n in names if n in MARKET]
        if not l: continue
        m1 = sum(MARKET[n][2] for n in l)/len(l)
        above = sum(MARKET[n][0] > sum(MARKET[n][3][-50:])/len(MARKET[n][3][-50:]) for n in l)
        bias = "Bullish" if m1 > 2 and above*2 > len(l) else "Bearish" if m1 < -2 and above*2 <= len(l) else "Neutral"
        views.append(f'<tr><td>{cls}</td><td class="{"up" if bias=="Bullish" else "down" if bias=="Bearish" else ""}">{bias}</td><td>{m1:+.1f}%</td><td>{above} of {len(l)} above 50-day average</td></tr>')
    tone = ""
    for c, v in data.items():
        t = [analyze(i)[0] for i in v[:15]]
        if t: tone += f'<div class="stack"><span>{E(c)}</span><div>' + "".join(f'<i class="{k}" style="flex:{t.count(k)}">{t.count(k) or ""}</i>' for k in ("positif","netral","negatif")) + "</div></div>"
    cat = "".join(f"<li><b>{E(n)}</b> ({c} headlines). {next(t[3] for t in THEMES if t[0]==n)}</li>" for n, c in hot)
    full = (f'<div class="grid">{gauge}<div class="box scroll"><h3>Asset class view (1 month)</h3><table><tr><th>Class</th><th>Bias</th><th>1M</th><th>Trend breadth</th></tr>{"".join(views)}</table></div></div>'
        f'<div class="grid"><div class="box scroll"><h3>Regime scorecard</h3><table><tr><th>Indicator</th><th>Reading</th><th>Effect</th></tr>{"".join(rows)}</table></div><div class="box"><h3>Liquidity and macro (FRED)</h3><div id="fredview"></div></div></div>'
        f'<div class="grid"><div class="box"><h3>Dominant news drivers</h3><ul>{cat}</ul></div><div class="box"><h3>News tone by desk</h3>{tone}<small>Green positive, grey neutral, red negative.</small></div></div>'
        '<div class="grid"><div class="box"><h3 class="up">What turns it risk-on</h3><ul><li>VIX below 17.</li><li>Dollar and 10Y yield falling over a month.</li><li>Equities and Bitcoin rising together.</li></ul></div><div class="box"><h3 class="down">What turns it risk-off</h3><ul><li>VIX above 22.</li><li>Dollar and yields rising together.</li><li>An oil spike above 5% in a month.</li></ul></div></div>'
        '<small>Rules-based summary of prices and headline keywords. Not investment advice.</small>')
    return short, full

def predictions():
    out = []
    num = lambda m, *k: next((float(m[x]) for x in k if m.get(x) not in (None, "")), 0.0)
    try:
        cursor = ""
        for _ in range(4):
            r = requests.get("https://api.elections.kalshi.com/trade-api/v2/events", timeout=30,
                             params={"status": "open", "with_nested_markets": "true", "limit": 200, "cursor": cursor})
            r.raise_for_status()
            j = r.json()
            for ev in j["events"]:
                for m in ev.get("markets") or []:
                    scale = 100 if "last_price_dollars" in m else 1
                    p = num(m, "last_price_dollars", "last_price") * scale
                    prev = num(m, "previous_price_dollars", "previous_price") * scale
                    out.append({"src": "Kalshi", "cat": ev.get("category") or "Other", "ev": ev.get("title", ""), "name": m.get("yes_sub_title") or m.get("title", ""),
                                "p": round(p), "d": round(p - prev) if prev else 0, "vol": num(m, "volume_24h_fp", "volume_24h"), "oi": num(m, "open_interest_fp", "open_interest")})
            cursor = j.get("cursor")
            if not cursor: break
    except Exception as ex:
        print("kalshi:", ex, file=sys.stderr)
    try:
        r = requests.get("https://gamma-api.polymarket.com/events", timeout=30,
                         params={"closed": "false", "order": "volume24hr", "ascending": "false", "limit": 80})
        r.raise_for_status()
        for ev in r.json():
            tag = (ev.get("tags") or [{}])[0].get("label") or "Other"
            for m in ev.get("markets") or []:
                if m.get("closed") or not m.get("outcomePrices"): continue
                out.append({"src": "Polymarket", "cat": tag, "ev": ev.get("title", ""), "name": m.get("groupItemTitle") or m.get("question", ""),
                            "p": round(float(json.loads(m["outcomePrices"])[0]) * 100), "d": round(num(m, "oneDayPriceChange") * 100),
                            "vol": num(m, "volume24hr"), "oi": num(m, "liquidityNum", "liquidity")})
    except Exception as ex:
        print("polymarket:", ex, file=sys.stderr)
    top = []
    for src in ("Kalshi", "Polymarket"):
        top += sorted((x for x in out if x["src"] == src and 1 < x["p"] < 99 and x["vol"] + x["oi"] > 0), key=lambda x: -(x["vol"] + x["oi"] / 10))[:220]
    return json.dumps(top).replace("<", "\\u003c")

for cat, extra in {
 "World": {"NYT World": "https://rss.nytimes.com/services/xml/rss/nyt/World.xml", "NPR World": "https://feeds.npr.org/1004/rss.xml", "DW": "https://rss.dw.com/rdf/rss-en-world"},
 "Politics": {"BBC Politics": "https://feeds.bbci.co.uk/news/politics/rss.xml", "The Hill": "https://thehill.com/news/feed/"},
 "Economy and markets": {"MarketWatch": "https://feeds.content.dowjones.io/public/rss/mw_topstories", },
 "Crypto": {"Cointelegraph": "https://cointelegraph.com/rss", "The Block": "https://www.theblock.co/rss.xml"},
 "Tech & AI": {"Wired": "https://www.wired.com/feed/tag/ai/latest/rss", "MIT Tech Review": "https://www.technologyreview.com/feed/"},
}.items():
    CATS.setdefault(cat, {}).update(extra)

PLACES = r"""United States of America|\bU\.?S\.?\b|America|Trump|Washington;China|Chin(a|ese)|Beijing;Russia|Russia|Moscow|Kremlin;Ukraine|Ukrain|Kyiv;Israel|Israel;Iran|Iran|Tehran;Palestine|Gaza|Palestin|West Bank;Lebanon|Leban|Hezbollah;Syria|Syria;India|India;Pakistan|Pakistan;Afghanistan|Afghan;Japan|Japan|Tokyo;South Korea|South Korea;North Korea|North Korea;Taiwan|Taiwan;United Kingdom|\bUK\b|Britain|British;France|France|French;Germany|German;Italy|Ital;Spain|Spain|Spanish;Poland|Poland|Polish;Turkey|Turkey|Turkish;Saudi Arabia|Saudi;Yemen|Yemen|Houthi;Iraq|Iraq;Egypt|Egypt;Sudan|Sudan;Nigeria|Nigeria;Kenya|Kenya;South Africa|South Africa;Dem. Rep. Congo|Congo;Ethiopia|Ethiopia;Brazil|Brazil;Argentina|Argentin;Mexico|Mexic;Venezuela|Venezuela;Colombia|Colombia;Cuba|Cuba;Canada|Canad;Australia|Australia;Indonesia|Indonesia;Philippines|Philippin;Thailand|Thai;Myanmar|Myanmar;Vietnam|Vietnam;Serbia|Serbia;Bolivia|Bolivia"""

def places(items):
    out = {}
    for spec in PLACES.split(";"):
        name, pattern = spec.split("|", 1)
        hit = [i for i in items if re.search(pattern, i[2])]
        if hit:
            out[name] = {"n": len(hit), "l": [[i[2], i[3], i[1]] for i in hit[:8]]}
    return json.dumps(out).replace("<", "\\u003c")

def timelines(groups):
    big = [g for g in groups if len({i[1] for i in g}) >= 3][:6]
    return "".join(f'<details class="box"{" open" if n < 2 else ""}><summary><b>{E(g[0][2])}</b><small>{len(g)} updates · {len({i[1] for i in g})} sources</small></summary><ol class="tline">'
                   + "".join(f"<li>{src(i)}<br>{a(i)}</li>" for i in sorted(g[:12])) + "</ol></details>" for n, g in enumerate(big)) or "<p>No story has three or more sources yet.</p>"

for cat, extra in {
 "World": {"Guardian US": "https://www.theguardian.com/us-news/rss", "France 24": "https://www.france24.com/en/rss", "UN News": "https://news.un.org/feed/subscribe/en/news/all/rss.xml"},
 "Politics": {"Guardian Politics": "https://www.theguardian.com/politics/rss", "Politico": "https://rss.politico.com/politics-news.xml"},
 "Economy and markets": {"Federal Reserve": "https://www.federalreserve.gov/feeds/press_all.xml", "ECB": "https://www.ecb.europa.eu/rss/press.html", "Guardian Business": "https://www.theguardian.com/business/rss", "OilPrice": "https://oilprice.com/rss/main"},
 "Crypto": {"Bitcoin Magazine": "https://bitcoinmagazine.com/feed", "The Defiant": "https://thedefiant.io/feed"},
 "Tech & AI": {"Ars Technica Tech": "https://feeds.arstechnica.com/arstechnica/technology-lab", "The Register": "https://www.theregister.com/headlines.atom"},
}.items():
    CATS.setdefault(cat, {}).update(extra)

def btc_m2():
    try:
        r = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=M2SL&cosd=2017-01-01", timeout=30)
        r.raise_for_status()
        m2 = {d[:7]: float(v) / 1000 for d, v in (x.split(",")[:2] for x in r.text.strip().split("\n")[1:]) if v.strip() not in ("", ".")}
        r = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/BTC-USD", params={"range": "10y", "interval": "1mo"}, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        j = r.json()["chart"]["result"][0]
        btc = {datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m"): c for t, c in zip(j["timestamp"], j["indicators"]["quote"][0]["close"]) if c}
        return json.dumps({"m2": sorted(m2.items()), "btc": btc})
    except Exception as ex:
        print("btc_m2:", ex, file=sys.stderr)
        return "null"

# ---------- US macro brief ----------
def fred_rows(sid):
    start = (datetime.now(WIB) - timedelta(days=4 * 365)).strftime("%Y-%m-%d")
    r = requests.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd={start}", timeout=30)
    r.raise_for_status()
    rows = []
    for line in r.text.strip().split("\n")[1:]:
        d, v = line.split(",")[:2]
        if v.strip() not in ("", "."):
            rows.append((d, float(v)))
    if not rows:
        raise ValueError(f"{sid} empty")
    return rows

def asof(rows, date):
    v = None
    for d, x in rows:
        if d > date:
            break
        v = x
    return v

def yoy(rows):
    m = {d[:7]: v for d, v in rows}
    return [(d, (v / m[f"{int(d[:4]) - 1}{d[4:7]}"] - 1) * 100) for d, v in rows if f"{int(d[:4]) - 1}{d[4:7]}" in m]

def chart_data(title, series, zero=False):
    cut = (datetime.now(WIB) - timedelta(days=2 * 365)).strftime("%Y-%m-%d")
    out = []
    for name, rows in series:
        rows = [r for r in rows if r[0] >= cut]
        step = max(1, len(rows) // 120)
        out.append({"name": name, "pts": [[d, round(v, 3)] for d, v in rows[::-1][::step][::-1]]})
    return {"title": title, "series": out, "zero": zero}

def rates():
    ff, y2, y10, m3 = (fred_rows(s) for s in ("DFF", "DGS2", "DGS10", "DGS3MO"))
    spread = lambda a, b: [(d, v - asof(b, d)) for d, v in a if asof(b, d) is not None]
    s3, s2 = spread(y10, m3), spread(y10, y2)
    normal = s3[-1][1] > 0
    return {"name": "Rates", "tone": "sup" if normal else "cau", "label": "Normal curve" if normal else "Inverted curve",
            "num": f"{s3[-1][1]:+.2f}", "sub": "10Y − 3M spread", "date": y10[-1][0],
            "text": ("The curve is not inverted, so it shows no recession warning. " if normal else "The curve is inverted, which has often come before a recession. ")
                    + ("2Y is above the Fed rate: markets expect rates to stay high." if y2[-1][1] > ff[-1][1] else "2Y is below the Fed rate: markets expect cuts."),
            "stats": [f"Fed funds {ff[-1][1]:.2f}%", f"2Y {y2[-1][1]:.2f}%", f"10Y {y10[-1][1]:.2f}%", f"10Y−2Y {s2[-1][1]:+.2f}"],
            "charts": [chart_data("Rates (%)", [("Fed funds", ff), ("2Y", y2), ("10Y", y10)]), chart_data("Curve spread", [("10Y−3M", s3), ("10Y−2Y", s2)], True)]}

def liquidity():
    # FRED units: WALCL, WDTGAL, WSHOSHO = $ millions; RRPONTSYD = $ billions
    walcl, tga, rrp = (fred_rows(s) for s in ("WALCL", "WDTGAL", "RRPONTSYD"))
    net, tgab, rrpb = [], [], []
    for d, v in walcl:
        t, x = asof(tga, d), asof(rrp, d)
        if t is None or x is None:
            continue
        net.append((d, v / 1000 - t / 1000 - x))
        tgab.append((d, t / 1000))
        rrpb.append((d, x))
    ch = net[-1][1] - net[-5][1]
    tone, label = ("sup", "Rising") if ch > 50 else ("cau", "Falling") if ch < -50 else ("neu", "Flat")
    money = lambda v: f"{'+' if v >= 0 else '−'}${abs(v):,.0f}B"
    stats = [f"TGA ${tgab[-1][1]:,.0f}B ({money(tgab[-1][1] - tgab[-5][1])} / 4w)", f"Reverse repo ${rrpb[-1][1]:,.0f}B"]
    try:
        so, ef = fred_rows("SOFR"), fred_rows("EFFR")
        d, v = so[-1]
        stats.append(f"SOFR−EFFR {(v - asof(ef, d)) * 100:+.0f}bp")
    except Exception as ex:
        print("sofr:", ex, file=sys.stderr)
    try:
        stats.append(f"Fed holdings ${fred_rows('WSHOSHO')[-1][1] / 1e6:.2f}T")
    except Exception as ex:
        print("soma:", ex, file=sys.stderr)
    try:
        r = requests.get("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v2/accounting/od/debt_to_penny", timeout=30,
                         params={"sort": "-record_date", "page[size]": 260, "fields": "record_date,tot_pub_debt_out_amt"})
        r.raise_for_status()
        stats.append(f"US debt ${float(r.json()['data'][0]['tot_pub_debt_out_amt']) / 1e12:.2f}T")
    except Exception as ex:
        print("debt:", ex, file=sys.stderr)
    return {"name": "Liquidity", "tone": tone, "label": label, "num": f"${net[-1][1] / 1000:.2f}T", "sub": f"{money(ch)} in 4 weeks", "date": net[-1][0],
            "text": "Net liquidity = Fed balance sheet − TGA − reverse repo. When it rises, stocks and crypto usually get support.", "stats": stats,
            "charts": [chart_data("Net liquidity ($B)", [("Net liquidity", net)]), chart_data("TGA and reverse repo ($B)", [("TGA", tgab), ("Reverse repo", rrpb)])]}

def inflation():
    pce, core, cpi = (yoy(fred_rows(s)) for s in ("PCEPILFE", "CPILFESL", "CPIAUCSL"))
    now, ago = pce[-1][1], pce[-4][1]
    trend = "rising" if now - ago > 0.05 else "falling" if ago - now > 0.05 else "flat"
    tone, label = ("cau", "High") if now > 3 else ("sup", "Contained") if now <= 2.5 else ("neu", "Above target")
    charts = [chart_data("Inflation, year on year (%)", [("Core PCE", pce), ("Core CPI", core), ("CPI", cpi)])]
    stats = [f"Core CPI {core[-1][1]:.1f}%", f"CPI {cpi[-1][1]:.1f}%", "Fed target 2%"]
    try:
        be = fred_rows("T5YIE")
        stats.append(f"5Y breakeven {be[-1][1]:.2f}%")
        charts.append(chart_data("5Y inflation expectation (%)", [("Breakeven", be)]))
    except Exception as ex:
        print("t5yie:", ex, file=sys.stderr)
    return {"name": "Inflation", "tone": tone, "label": label, "num": f"{now:.1f}%", "sub": f"Core PCE, {trend}", "date": pce[-1][0], "stats": stats, "charts": charts,
            "text": "Inflation well above target keeps the Fed from cutting, which weighs on risk assets." if now > 2.5 else "Inflation is near target, so the Fed has more room to cut."}

def labor():
    un, sahm, pay, claims = (fred_rows(s) for s in ("UNRATE", "SAHMREALTIME", "PAYEMS", "ICSA"))
    avg3 = [(pay[i][0], (pay[i][1] - pay[i - 3][1]) / 3) for i in range(3, len(pay))]
    s, p = sahm[-1][1], avg3[-1][1]
    tone, label = ("cau", "Weakening") if s >= 0.5 or p < 0 else ("sup", "Solid") if s < 0.3 else ("neu", "Slowing")
    return {"name": "Jobs", "tone": tone, "label": label, "num": f"{un[-1][1]:.1f}%", "sub": "Unemployment rate", "date": un[-1][0],
            "text": "A Sahm reading of 0.50 or higher has usually meant a recession has started.",
            "stats": [f"Sahm {s:+.2f}", f"Payrolls {p:+,.0f}K / month (3m avg)", f"Claims {sum(v for _, v in claims[-4:]) / 4000:,.0f}K / week (4w avg)"],
            "charts": [chart_data("Unemployment (%)", [("Unemployment", un)]), chart_data("Payrolls, 3m average (K)", [("Payrolls", avg3)], True), chart_data("Initial jobless claims", [("Claims", claims)])]}

def risk():
    vix, hy, nfci, usd = (fred_rows(s) for s in ("VIXCLS", "BAMLH0A0HYM2", "NFCI", "DTWEXBGS"))
    v, h, f = vix[-1][1], hy[-1][1], nfci[-1][1]
    tone, label = ("cau", "Stressed") if v > 25 or h > 6 or f > 0 else ("sup", "Calm") if v < 20 and h < 4.5 else ("neu", "Watchful")
    q = (usd[-1][1] / usd[-64][1] - 1) * 100
    charts = [chart_data("VIX", [("VIX", vix)]), chart_data("High-yield spread", [("HY spread", hy)]), chart_data("Broad dollar index", [("Dollar", usd)])]
    try:
        charts.append(chart_data("S&P 500", [("S&P 500", fred_rows("SP500"))]))
    except Exception as ex:
        print("sp500:", ex, file=sys.stderr)
    return {"name": "Risk", "tone": tone, "label": label, "num": f"{v:.1f}", "sub": "VIX", "date": vix[-1][0], "charts": charts,
            "text": {"sup": "Markets are calm. Good for prices, but bad news can surprise them.", "cau": "Stress is showing; risk assets tend to swing more.", "neu": "Not stressed, but not fully calm."}[tone],
            "stats": [f"HY spread {h:.2f}", f"Financial conditions (NFCI) {f:+.2f}", f"Dollar {q:+.1f}% / 3m"]}

# (name, CFTC contract code, (dataset, long column, short column, trader group))
TFF = ("gpe5-46if", "lev_money_positions_long", "lev_money_positions_short", "Leveraged funds")
DIS = ("72hh-3qpy", "m_money_positions_long_all", "m_money_positions_short_all", "Managed money")
COT = [("Bitcoin (CME)", "133741", TFF), ("Ether (CME)", "146021", TFF), ("S&P 500 E-mini", "13874A", TFF), ("Nasdaq-100 mini", "209742", TFF),
       ("US dollar index (DXY)", "098662", TFF), ("10-year Treasury note", "043602", TFF), ("Gold", "088691", DIS), ("WTI crude oil", "067651", DIS)]

def cot():
    out = []
    for name, code, (ds, lk, sk, who) in COT:
        try:
            r = requests.get(f"https://publicreporting.cftc.gov/resource/{ds}.json", timeout=30,
                             params={"cftc_contract_market_code": code, "$order": "report_date_as_yyyy_mm_dd DESC", "$limit": 157})
            r.raise_for_status()
            rows = [(x["report_date_as_yyyy_mm_dd"][:10], float(x[lk]) - float(x[sk]), float(x["open_interest_all"])) for x in r.json() if float(x.get("open_interest_all") or 0) > 0]
            if len(rows) < 52:
                raise ValueError(f"only {len(rows)} weeks")
            pct = [n / oi * 100 for _, n, oi in rows]
            rank = round(sum(p < pct[0] for p in pct[1:]) / len(pct[1:]) * 100)
            if rank >= 75:
                label = "Leaning long" if pct[0] > 0 else "Shorts reduced"
            elif rank <= 25:
                label = "Leaning short" if pct[0] < 0 else "Longs reduced"
            else:
                label = "Neutral"
            out.append({"name": name, "who": who, "date": rows[0][0], "net": pct[0], "contracts": rows[0][1], "change": rows[0][1] - rows[1][1], "rank": rank, "label": label,
                        "chart": chart_data(name, [("Net % OI", [(d, n / oi * 100) for d, n, oi in rows[::-1]])], True)})
        except Exception as ex:
            print(f"cot {name}: {ex}", file=sys.stderr)
    return out

def macro_brief():
    themes, missing, charts = [], [], []
    for fn, title in ((rates, "Rates"), (liquidity, "Liquidity"), (inflation, "Inflation"), (labor, "Jobs"), (risk, "Risk")):
        try:
            themes.append(fn())
        except Exception as ex:
            print(f"brief {title}: {ex}", file=sys.stderr)
            missing.append(title)
    positions = cot()
    if not themes and not positions:
        return '<div class="box bf"><h2>US macro brief</h2><p>Macro data is unavailable in this update.</p></div>', "[]"
    day = lambda d: datetime.strptime(d, "%Y-%m-%d").strftime("%d %b %Y")

    def figure(c):
        charts.append(c)
        return f'<figure data-c="{len(charts) - 1}"><figcaption>{E(c["title"])}</figcaption><div class="leg"></div><div class="pl"></div></figure>'

    html_ = '<div class="bf"><h2>US macro brief</h2>'
    if themes:
        count = {t: sum(x["tone"] == t for x in themes) for t in ("sup", "neu", "cau")}
        lead = "Supportive" if count["sup"] >= 4 else "Cautious" if count["cau"] >= 3 else "Mixed"
        watch = [f'{x["name"]}: {x["label"].lower()}' for x in themes if x["tone"] == "cau"]
        extreme = sorted((p for p in positions if p["rank"] >= 90 or p["rank"] <= 10), key=lambda p: -abs(p["rank"] - 50))[:2]
        watch += [f'{p["name"]}: {p["label"].lower()}' for p in extreme]
        html_ += (f'<p class="sum"><b>{lead}.</b> {count["sup"]} supportive · {count["neu"]} neutral · {count["cau"]} caution'
                  f'<small>FRED data to {day(max(x["date"] for x in themes))}</small></p>'
                  + (f'<div class="watch"><small>Watch</small>{"".join(f"<span>{E(w)}</span>" for w in watch)}</div>' if watch else "")
                  + '<div class="kp">' + "".join(f'<div class="{x["tone"]}"><small>{E(x["name"])}</small><b>{E(x["num"])}</b><small>{E(x["sub"])}</small><em>{E(x["label"])}</em></div>' for x in themes) + "</div>")
    if missing:
        html_ += f'<p class="note">Could not load: {", ".join(missing)}.</p>'
    html_ += '<div class="themes">'
    for x in themes:
        html_ += (f'<section><h3>{E(x["name"])}</h3><div class="bf-grid">{"".join(figure(c) for c in x["charts"])}</div>'
                  f'<p class="note">{E(x["text"])}<br>{" · ".join(E(t) for t in x["stats"])}</p></section>')
    html_ += '</div>'
    if positions:
        rows = "".join(f'<tr><td>{E(p["name"])}</td><td>{E(p["label"])}</td><td>{p["net"]:+.1f}%</td><td>{p["rank"]}</td><td>{p["change"]:+,.0f}</td></tr>' for p in positions)
        html_ += (f'<h3>Positioning (CFTC)</h3><div class="box scroll"><table><tr><th>Market</th><th>Position</th><th>Net / OI</th><th>3y percentile</th><th>Weekly change</th></tr>{rows}</table></div>'
                  f'<p class="note">Near 0 or 100 means the trade is crowded and can reverse sharply; it is not a direction signal. Data to {day(max(p["date"] for p in positions))}. '
                  'Leveraged funds (Gold and WTI: managed money); their shorts can be hedges.</p>'
                  f'<details open><summary>Positioning charts</summary><div class="bf-grid">{"".join(figure(p["chart"]) for p in positions)}</div></details>')
    else:
        html_ += '<p class="note">CFTC positioning is unavailable in this update.</p>'
    html_ += '<p class="note">Sources: FRED, US Treasury FiscalData, CFTC. Simple rules, not a forecast or investment advice.</p></div>'
    return html_, json.dumps(charts).replace("<", "\\u003c")

def sources():
    apis = [("Hyperliquid","https://hyperliquid.xyz"),("Yahoo Finance","https://finance.yahoo.com"),("FRED","https://fred.stlouisfed.org"),("CFTC","https://publicreporting.cftc.gov"),("Treasury FiscalData","https://fiscaldata.treasury.gov"),("Kalshi","https://kalshi.com"),("Polymarket","https://polymarket.com"),
        ("Binance","https://www.binance.com"),("OKX","https://www.okx.com"),("Bybit","https://www.bybit.com"),("Coinbase","https://www.coinbase.com"),("DexScreener","https://dexscreener.com"),
        ("DefiLlama","https://defillama.com"),("CoinGecko","https://www.coingecko.com"),("mempool.space","https://mempool.space"),("alternative.me","https://alternative.me"),("world-atlas","https://github.com/topojson/world-atlas")]
    link_ = lambda n, u: f'<a href="{E(u)}" target="_blank" rel="noopener">{E(n)}</a>'
    rows = [("Market and data APIs", apis)] + [(c, [(n, "https://" + u.split("/")[2]) for n, u in f.items()]) for c, f in CATS.items()]
    return "".join(f"<div><b>{E(c)}</b>" + "".join(link_(n, u) for n, u in l) + "</div>" for c, l in rows)

def compare():
    out = {}
    for name, sym in (("S&P 500","^GSPC"),("QQQ","QQQ"),("Gold","GC=F"),("Brent oil","BZ=F"),("BTC","BTC-USD"),("ETH","ETH-USD")):
        try:
            r = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/" + requests.utils.quote(sym), params={"range": "1y", "interval": "1d"}, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            j = r.json()["chart"]["result"][0]
            out[name] = {datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d"): c for t, c in zip(j["timestamp"], j["indicators"]["quote"][0]["close"]) if c}
        except Exception as ex:
            print("compare", name, ex, file=sys.stderr)
    try:
        now = int(time.time() * 1000)
        r = requests.post("https://api.hyperliquid.xyz/info", timeout=20, json={"type": "candleSnapshot", "req": {"coin": "HYPE", "interval": "1d", "startTime": now - 370 * 86400000, "endTime": now}})
        r.raise_for_status()
        out["HYPE"] = {datetime.fromtimestamp(k["t"] / 1000, timezone.utc).strftime("%Y-%m-%d"): float(k["c"]) for k in r.json()}
    except Exception as ex:
        print("compare HYPE", ex, file=sys.stderr)
    return json.dumps(out)

TT_TOPICS = {"Tariffs and trade": r"tariff|trade|import|export", "China": r"china|chinese|xi\b|taiwan", "Russia and Ukraine": r"russia|ukraine|putin|zelensk", "Iran and Middle East": r"iran|israel|gaza|middle east|hezbollah",
 "Fed and economy": r"\bfed\b|interest rate|inflation|econom|jobs|stock market|dollar", "Energy": r"\boil\b|energy|drill|gas\b|coal", "Immigration": r"border|immigra|migrant|deport", "Elections": r"elect|vot|endors|campaign|democrat|republican",
 "Courts and justice": r"court|judge|justice|doj|fbi|lawsuit", "Tech and crypto": r"\bai\b|crypto|bitcoin|chip|tech", "Military and security": r"military|army|navy|troops|missile|nato|defen[cs]e", "Media": r"fake news|media|cnn|nbc|times"}
TT_HOT = r"war|strike|attack|bomb|missile|military|sanction|tariff|threat|retaliat|destroy|emergency|invad|seize|shutdown|troops|nuclear|terror|enemy|warning|immediately|penalt"
TT_WHY = {"Tariffs and trade": "Can move the dollar, import costs, exporters and supply chains.", "China": "Watch chips, industrial metals and risk appetite.", "Russia and Ukraine": "Watch oil, gas, grains and gold.",
 "Iran and Middle East": "Watch oil first, then gold and volatility.", "Fed and economy": "Can shift rate expectations, yields and equities.", "Energy": "Direct line to crude, gas and energy stocks.", "Tech and crypto": "Watch semiconductors, Nasdaq and crypto.", "Military and security": "Watch defence stocks, oil and safe havens."}

def tt_item(kind, when, title, text, url):
    low = (title + " " + text).lower()
    topics = [k for k, p in TT_TOPICS.items() if re.search(p, low)]
    heat = min(10, len(re.findall(TT_HOT, low)) * 2 + (text.count("!") > 2) + (sum(c.isupper() for c in text) > len(text) * .25))
    score = min(99, 25 + heat * 4 + sum(12 for t in topics if t in TT_WHY) + (25 if kind != "Truth" else 0) + (8 if len(text) > 400 else 0))
    tone = ("Official" if kind != "Truth" else "Warning" if heat >= 4 else "Critical" if re.search(r"worst|corrupt|fake|disgrace|failed|radical|crooked|loser", low)
            else "Campaign" if re.search(r"endors|vote|maga|campaign", low) else "Celebratory" if re.search(r"great|record|win|congratulat|best|honor", low) else "Statement")
    return {"k": kind, "w": when, "title": title, "text": text, "u": url, "topics": topics, "heat": heat, "score": score, "tone": tone}

def trump_items():
    from zoneinfo import ZoneInfo
    et, since, out, errors = ZoneInfo("America/New_York"), datetime.now(timezone.utc) - timedelta(days=90), [], []
    at = lambda d: datetime.fromisoformat(d.replace("Z", "+00:00")).astimezone(et)
    try:
        r = requests.get("https://ix.cnn.io/data/truth-social/truth_archive.json", timeout=90)
        r.raise_for_status()
        for p in r.json():
            when = at(p["created_at"])
            text = clean(p.get("content", ""))
            if when > since and len(text) > 25 and not text.startswith(("RT", "http")):
                out.append(tt_item("Truth", when, text[:90].rsplit(" ", 1)[0] + ("…" if len(text) > 90 else ""), text, p.get("url", "")))
    except Exception as ex:
        errors.append("Truth Social archive"); print("truth:", ex, file=sys.stderr)
    try:
        r = requests.get("https://www.federalregister.gov/api/v1/documents.json", timeout=40, params=[("conditions[presidential_document_type][]", "executive_order"), ("conditions[president][]", "donald-trump"),
            ("conditions[publication_date][gte]", since.strftime("%Y-%m-%d")), ("per_page", 100), ("fields[]", "title"), ("fields[]", "publication_date"), ("fields[]", "html_url"), ("fields[]", "abstract")])
        r.raise_for_status()
        for d in r.json().get("results", []):
            out.append(tt_item("Order", at(d["publication_date"] + "T12:00:00+00:00"), d["title"], d.get("abstract") or d["title"], d["html_url"]))
    except Exception as ex:
        errors.append("Federal Register"); print("fedreg:", ex, file=sys.stderr)
    try:
        r = requests.get("https://www.whitehouse.gov/fact-sheets/feed/", timeout=30, headers={"User-Agent": "ai-news-reader/1.0"})
        r.raise_for_status()
        for e in feedparser.parse(r.content).entries:
            t = e.get("published_parsed")
            if t:
                out.append(tt_item("Fact sheet", datetime.fromtimestamp(calendar.timegm(t), et), clean(e.title), clean(e.get("summary", "")), e.link))
    except Exception as ex:
        errors.append("White House"); print("whitehouse:", ex, file=sys.stderr)
    return sorted(out, key=lambda x: x["w"], reverse=True), errors

def trump_html():
    items, errors = trump_items()
    if not items:
        return "<p>Trump tracker data is unavailable in this update.</p>"
    now = datetime.now(timezone.utc)
    week = [x for x in items if x["w"] > now - timedelta(days=7)]
    prior = [x for x in items if now - timedelta(days=14) < x["w"] <= now - timedelta(days=7)]
    tension = lambda l: round(sum(x["heat"] for x in l) / len(l) * 10) if l else 0
    t_now, t_old = tension(week), tension(prior)
    kpi = lambda v, l: f'<div><b data-n="{v}">{v}</b><small>{l}</small></div>'
    def bars(counts, cls=""):
        top = max((v for _, v in counts), default=1) or 1
        return "".join(f'<button class="tbar {cls}" data-tf="{E(k)}"><span>{E(k)}</span><i><em style="width:{v/top*100:.0f}%"></em></i><b>{v}</b></button>' for k, v in counts if v)
    topics = sorted(((k, sum(k in x["topics"] for x in items)) for k in TT_TOPICS), key=lambda p: -p[1])
    tones = sorted(((k, sum(x["tone"] == k for x in items)) for k in ("Warning", "Critical", "Campaign", "Celebratory", "Statement", "Official")), key=lambda p: -p[1])
    days = [(now - timedelta(days=d)).astimezone(items[0]["w"].tzinfo).date() for d in range(89, -1, -1)]
    per = [sum(x["w"].date() == d for x in items) for d in days]
    mx = max(per) or 1
    act = "".join(f'<i style="height:{v/mx*100:.1f}%;animation-delay:{i*8}ms" title="{d:%d %b}: {v} items"></i>' for i, (d, v) in enumerate(zip(days, per)))
    grid = [[0] * 24 for _ in range(7)]
    for x in items:
        if x["k"] == "Truth":
            grid[x["w"].weekday()][x["w"].hour] += 1
    gm = max(map(max, grid)) or 1
    heat = "".join(f"<b>{d}</b>" + "".join(f'<i style="--o:{v/gm:.2f}" title="{d} {h:02d}:00 ET, {v} posts">{v or ""}</i>' for h, v in enumerate(row)) for d, row in zip("Mon Tue Wed Thu Fri Sat Sun".split(), grid))
    heat += "<b></b>" + "".join(f"<u>{h if h % 6 == 0 else ''}</u>" for h in range(24))
    def card(x):
        why = next((TT_WHY[t] for t in x["topics"] if t in TT_WHY), "Mostly political signal; limited direct market link.")
        tags = "".join(f"<span>{E(t)}</span>" for t in x["topics"][:4])
        return (f'<article class="box tc" data-f="{E("|".join([x["k"], x["tone"], *x["topics"]]))}"><div class="tch"><em class="k{x["k"][0]}">{x["k"]}</em><b>{x["score"]}</b></div>'
                f'<small>{x["w"]:%d %b, %H:%M} ET · {x["tone"]} · heat {x["heat"]}/10</small><h3><a href="{E(x["u"])}" target="_blank" rel="noopener">{E(x["title"])}</a></h3>'
                f'<p>{E(x["text"][:260])}{"…" if len(x["text"]) > 260 else ""}</p><div class="why2"><b>Why it matters:</b> {why}</div><div class="tags">{tags}</div></article>')
    ranked = sorted(week or items, key=lambda x: (x["score"], x["w"]), reverse=True)[:30]
    level = "High" if t_now >= 40 else "Elevated" if t_now >= 20 else "Calm"
    note = f'<small>Unavailable: {", ".join(errors)}.</small>' if errors else ""
    return (f'<div class="kpis tk">{kpi(len(items), "Items, 90 days")}{kpi(sum(x["k"]=="Truth" for x in items), "Truth Social")}{kpi(sum(x["k"]=="Order" for x in items), "Executive orders")}{kpi(sum(x["k"]=="Fact sheet" for x in items), "Fact sheets")}{kpi(sum(x["score"]>=70 for x in week), "Score 70+, past 7 days")}</div>'
        f'<div class="box tension"><div><small>Tension index, past 7 days</small><h2>{t_now}<i>/100</i> {level}</h2><small>{t_now - t_old:+d} vs the week before. From conflict and pressure words per post.</small></div><div class="meter2"><em style="width:{t_now}%"></em></div></div>'
        f'<div class="box"><h3>Posting activity, 90 days</h3><div class="act">{act}</div></div><div class="box scroll"><h3>When posts land, day × hour (New York)</h3><div class="hm">{heat}</div></div>'
        f'<div class="grid"><div class="box"><h3>Top topics · tap to filter</h3>{bars(topics)}</div><div class="box"><h3>Tone mix · tap to filter</h3>{bars(tones, "tn")}</div></div>'
        f'<div class="row" id="tfbar"><button data-tf="">All</button><button data-tf="Truth">Truth Social</button><button data-tf="Order">Orders</button><button data-tf="Fact sheet">Fact sheets</button></div>'
        f'<div class="tcards">{"".join(map(card, ranked))}</div>{note}<small>Scores, tones and notes are automatic keyword rules, not editorial judgement. Sources: CNN Truth Social archive, Federal Register, White House.</small>')

def ai_news(data):
    l = sorted(data.get("Tech & AI", []), key=lambda i: i[0], reverse=True)[:14]
    return "".join(f'<li style="animation-delay:{n*90}ms">{src(i)}<br>{a(i)}</li>' for n, i in enumerate(l))

add("Saham teknologi", "Salesforce:CRM,Adobe:ADBE,Qualcomm:QCOM,ASML:ASML,Arm:ARM,Super Micro:SMCI,CrowdStrike:CRWD,Snowflake:SNOW,Uber:UBER,Shopify:SHOP,IBM:IBM,Cisco:CSCO,Texas Instruments:TXN,Applied Materials:AMAT,Dell:DELL")
add("Other stocks", "Goldman Sachs:GS,Bank of America:BAC,Mastercard:MA,Chevron:CVX,Johnson & Johnson:JNJ,Pfizer:PFE,UnitedHealth:UNH,Costco:COST,Coca-Cola:KO,McDonald's:MCD,Disney:DIS,Boeing:BA,Lockheed Martin:LMT,Caterpillar:CAT,Robinhood:HOOD,MARA:MARA,Riot:RIOT,BlackRock:BLK,Apollo:APO,Blackstone:BX,KKR:KKR")
add("ETFs", "SPY:SPY,Nasdaq 100 QQQ:QQQ,Semiconductors SMH:SMH,Small caps IWM:IWM,Emerging markets:EEM,Long Treasuries:TLT,High yield:HYG,Gold ETF:GLD,Uranium:URA,ARK Innovation:ARKK,Defence:ITA")
add("Indeks", "CAC 40:^FCHI,Euro Stoxx 50:^STOXX50E,Sensex:^BSESN,ASX 200:^AXJO,Straits Times:^STI")

RISK = r"war|missile|strike|sanction|tariff|ceasefire|troops|nuclear|military|invasion|conflict|geopolit|nato|taiwan|iran|russia|ukraine|israel|gaza|export control|rare earth"
def gnews(q):
    try:
        got = fetch("Google News", "https://news.google.com/rss/search?q=" + requests.utils.quote(q + " when:3d") + "&hl=en-US&gl=US&ceid=US:en")
    except Exception as ex:
        print("gnews:", ex, file=sys.stderr)
        return []
    out = []
    for i in got:
        title, _, source = i[2].rpartition(" - ")
        out.append((i[0], source or "Google News", title or i[2], i[3], "", ""))
    return out

THEMESETS = {
 "World risk": [("Conflict", "⚔️", r"war|missile|strike|troops|military|attack"), ("Sanctions and trade", "🚢", r"sanction|tariff|export|trade|rare earth"), ("Diplomacy", "🕊️", r"ceasefire|talks|truce|peace|summit|deal"), ("Energy", "🛢️", r"oil|gas|energy|opec|pipeline")],
 "Private equity": [("Deals and buyouts", "🤝", r"buy|acqui|deal|buyout|stake|merger"), ("Fundraising", "💰", r"raise|fund|close|capital|commit"), ("Private credit", "🏦", r"credit|loan|debt|lend|redemption|withdraw"), ("Exits", "🚪", r"exit|ipo|sale|sell|list")]}

def desk(title, items):
    if not items:
        return "<p>This desk has no stories in this update.</p>"
    sets = THEMESETS[title]
    theme = lambda g: next((x for x in sets if re.search(x[2], g[0][2], re.I)), ("Other", "🌐" if title == "World risk" else "📊", ""))
    groups = cluster(items)[:13]
    names = lambda g: list(dict.fromkeys(i[1] for i in g))
    def story(n, g):
        t, icon, _ = theme(g)
        img = next((i[5] for i in g if i[5]), "")
        pic = f'<img src="{E(img)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">' if img else ""
        text = next((i[4] for i in g if i[4]), "")
        return (f'<article class="scard{" big" if n == 0 else ""} fade" style="--h:{140+(n*17)%70};animation-delay:{n*60}ms"><div class="scv"><span>{icon}</span>{pic}<em>{t}</em></div>'
                f'<div class="sbody"><h3>{a(g[0])}</h3><p>{E(text)}</p><div class="outlets">{"<i></i>"*min(len(names(g)),12)}</div><small>{E(", ".join(names(g)[:4]))} · {len(names(g))} outlet{"s" if len(names(g))>1 else ""}</small></div></article>')
    counts = [(t, ic, sum(bool(re.search(p, i[2], re.I)) for i in items)) for t, ic, p in sets]
    top = max(c for *_, c in counts) or 1
    cards = "".join(f'<div class="box th"><span>{ic}</span><small>{t}</small><b>{c}</b><i><em style="width:{c/top*100:.0f}%"></em></i></div>' for t, ic, c in counts)
    srcs = {}
    for i in items:
        srcs[i[1]] = srcs.get(i[1], 0) + 1
    best = sorted(srcs.items(), key=lambda x: -x[1])[:8]
    bars = "".join(f'<div class="srow"><span>{E(k)}</span><i><em style="width:{v/best[0][1]*100:.0f}%"></em></i><b>{v}</b></div>' for k, v in best)
    side = "".join(f"<li>{a(i)}<br><small>{E(i[1])}</small></li>" for i in sorted(items, reverse=True)[:12])
    return (f'<div class="themes">{cards}</div><div class="desk"><div class="sgrid">{"".join(story(n, g) for n, g in enumerate(groups))}</div>'
            f'<aside><div class="box"><h3>Who is covering it</h3>{bars}</div><div class="box"><h3>Latest</h3><ul class="srcl tl2">{side}</ul></div></aside></div>')

def desks(data):
    wr = [i for c in ("World", "Politics", "Economy and markets") for i in data.get(c, []) if re.search(RISK, i[2], re.I)]
    wr += gnews("geopolitical risk OR sanctions OR ceasefire OR tariffs")
    pe = gnews('"private equity" OR "private credit" OR buyout')
    for name, url in (("Private Equity Wire", "https://www.privateequitywire.co.uk/feed/"),):
        try:
            pe += fetch(name, url)
        except Exception as ex:
            print(name, ex, file=sys.stderr)
    return desk("World risk", wr), desk("Private equity", pe)

def venue_volumes():
    def get(path):
        for wait in (0, 20, 45):
            time.sleep(wait)
            try:
                r = requests.get("https://api.coingecko.com/api/v3/" + path, timeout=30, headers={"User-Agent": "ai-news-reader/1.0"})
                r.raise_for_status()
                return r.json()
            except Exception as ex:
                print("volume:", path, ex, file=sys.stderr)
        return None
    out = {"vs": [], "vd": []}
    try:
        btc = get("simple/price?ids=bitcoin&vs_currencies=usd")["bitcoin"]["usd"]
        for key, path in (("vs", "exchanges?per_page=20"), ("vd", "derivatives/exchanges?order=trade_volume_24h_btc_desc&per_page=100")):
            out[key] = [{"n": x["name"], "w": float(x.get("trade_volume_24h_btc") or 0) * btc} for x in get(path) or []]
    except Exception as ex:
        print("volume:", ex, file=sys.stderr)
    perp = re.compile(r"^(hyperliquid|lighter|aster|variational|edgex|grvt|extended|pacifica|apex|paradex)\b", re.I)
    out["vp"] = [x for x in out["vd"] if perp.match(x["n"]) and x["w"] > 0]
    out["vd"] = [x for x in out["vd"] if not perp.match(x["n"])][:20]
    return json.dumps(out).replace("<", "\\u003c")

def liquidations():
    key = __import__("os").environ.get("COINALYZE_API_KEY", "").strip()
    if not key:
        return "null"
    def get(path, **params):
        for _ in range(4):
            r = requests.get("https://api.coinalyze.net/v1/" + path, params=params, headers={"api_key": key}, timeout=40)
            if r.status_code != 429:
                r.raise_for_status()
                return r.json()
            time.sleep(float(r.headers.get("Retry-After", 30)) + 1)
        raise ValueError("rate limited")
    try:
        names = {x["code"]: ("Hyperliquid" if "hyperliquid" in x["name"].lower() else x["name"]) for x in get("exchanges")}
        want = ("Binance", "Bybit", "OKX", "Hyperliquid", "Bitget", "Gate.io")
        coins = "BTC ETH SOL XRP DOGE BNB HYPE ZEC ADA SUI".split()
        best = {}
        for m in get("future-markets"):
            ex, coin, quote = names.get(m.get("exchange")), m.get("base_asset"), m.get("quote_asset")
            if ex in want and coin in coins and m.get("is_perpetual") and (quote in ("USDT", "USD", "USDC") or ex == "Hyperliquid"):
                rank = ("USDT", "USD", "USDC").index(quote) if quote in ("USDT", "USD", "USDC") else 3
                if (ex, coin) not in best or rank < best[(ex, coin)][0]:
                    best[(ex, coin)] = (rank, m["symbol"])
        syms = {v[1]: k for k, v in best.items()}
        now, rows, keys = int(time.time()), [], list(syms)
        for i in range(0, len(keys), 20):
            for d in get("liquidation-history", symbols=",".join(keys[i:i+20]), interval="1hour", **{"from": now - 86400, "to": now}, convert_to_usd="true"):
                ex, coin = syms[d["symbol"]]
                rows += [[ex, coin, h["t"], round(h.get("l") or 0), round(h.get("s") or 0)] for h in d["history"]]
        for ex in want:
            n = sum(e == ex for e, _ in best)
            total = sum(r[3] + r[4] for r in rows if r[0] == ex)
            print(f"liquidations: {ex}: {n} contracts, ${total:,.0f} in 24h", file=sys.stderr)
        nodata = [ex for ex in want if not any(r[0] == ex and r[3] + r[4] > 0 for r in rows)]
        return json.dumps({"at": now, "rows": rows, "nodata": nodata})
    except Exception as ex:
        print("liquidations:", ex, file=sys.stderr)
        return "null"

def idx_snap():
    """Europe and VIX are not on Hyperliquid: hourly snapshot from Yahoo."""
    out = []
    for name, sym in (("EU50", "^STOXX50E"), ("VIX", "^VIX")):
        try:
            r = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/" + requests.utils.quote(sym),
                             params={"range": "1mo", "interval": "30m"}, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            res = r.json()["chart"]["result"][0]
            pts = [[t * 1000, round(c, 2)] for t, c in zip(res["timestamp"], res["indicators"]["quote"][0]["close"]) if c]
            if len(pts) > 1:
                out.append({"n": name, "p": pts})
        except Exception as ex:
            print(f"index {name}: {ex}", file=sys.stderr)
    return json.dumps(out)

def arxiv():
    """Paper AI terbaru dari arXiv (snapshot tiap build)."""
    try:
        r = requests.get("https://export.arxiv.org/api/query", timeout=45, headers={"User-Agent": "ai-news-reader/1.0"},
                         params={"search_query": "cat:cs.AI OR cat:cs.CL OR cat:cs.LG OR cat:cs.CV", "sortBy": "submittedDate", "sortOrder": "descending", "max_results": 150})
        r.raise_for_status()
        out = []
        for e in feedparser.parse(r.content).entries:
            names = [x.get("name", "") for x in e.get("authors", [])]
            text = clean(e.get("summary", ""))
            out.append({"t": clean(e.get("title", "")), "u": e.get("link", ""), "d": e.get("published", "")[:10],
                        "c": (e.get("arxiv_primary_category") or {}).get("term", ""),
                        "a": ", ".join(names[:3]) + (f" +{len(names) - 3}" if len(names) > 3 else ""),
                        "s": text if len(text) <= 600 else text[:600].rsplit(" ", 1)[0] + "…"})
        return json.dumps(out).replace("<", "\\u003c")
    except Exception as ex:
        print("arxiv:", ex, file=sys.stderr)
        return "[]"

def render(data, failed):
    load_market()
    load_macro()
    load_curve()
    for v in data.values():
        v.sort(key=lambda i: (analyze(i)[1] is not None, i[0]), reverse=True)
    short, full = verdict(data)
    brief, bfch = macro_brief()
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
                    + (f'<details><summary>{len(g)-1} related stories</summary><ul>' + "".join(f"<li>{src(i)} {a(i)}</li>" for i in g[1:6]) + "</ul></details>" if len(g) > 1 else "")
                    + "</article>" for g in groups[5:13])
    chips = "".join(f'<button data-c="{E(c)}">{E(c)}</button>' for c in data)
    run = "".join(f'<section data-cat="{E(c)}"><h2>{E(c)}</h2>' + "".join(story(i) for i in v[:200]) + "</section>" for c, v in data.items() if v)
    o = odds()
    parts = {"ARXIV": arxiv(), "IDXY": idx_snap(), "BRIEF": brief, "BFCH": bfch, "DATE": f"{datetime.now(WIB):%d/%m/%Y, %H:%M} WIB" + (f". Unavailable: {', '.join(failed)}" if failed else ""),
        "TREND": trend, "STORIES": timelines(groups), "PLACES": places(items), "ETF": json.dumps(ETF), "SHORT": short, "FULL": full, "GROUPS": json.dumps({g: [n for n, _ in l] for g, l in GROUPS.items()}), "SERIES": json.dumps({n: [round(x, 4) for x in v[3]] for n, v in MARKET.items()}), "FRED": json.dumps(MACRO), "CURVE": json.dumps(CURVE), "BM": btc_m2(), "CMP": compare(), "SOURCES": sources(), "TRUMP": trump_html(), "AINEWS": ai_news(data), "VOL": venue_volumes(), "LIQ": liquidations(), **dict(zip(("RISKDESK", "PEDESK"), desks(data))), "PRED": predictions(), "MOVES": json.dumps({n: round(v[2], 2) for n, v in MARKET.items()}), "PULSE": pulse(data), "IDX": json.dumps(indices()), "COVER": cover, "LEADH": a(lead[0]), "LEADP": E(lead[0][4]), "LEADS": src(lead[0]),
        "COUNT": f"{len(lead)} articles from {len({i[1] for i in lead})} sources", "OLDER": older,
        "TOP": "".join(f"<div>{src(g[0])}{a(g[0])}</div>" for g in top), "WIRES": wires, "CHIPS": chips, "RUN": run,
        "ODDS": f"<section class='box'><h2>Polymarket odds</h2><ul>{o}</ul><em>Market prices at last update, not certainties.</em></section>" if o else ""}
    return re.sub(r"@@(\w+)@@", lambda m: parts[m[1]], PAGE)

PAGE = r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Hola Bitches</title><link rel="manifest" href="manifest.json"><link rel="apple-touch-icon" href="icon-192.png">
<link href="https://fonts.googleapis.com/css2?family=Source+Serif+4:wght@600;700&family=IBM+Plex+Sans:wght@400;600&display=swap" rel="stylesheet">
<style>
:root{color-scheme:dark;--bg:light-dark(#f4f9f6,#07100d);--card:light-dark(#fff,#0f1c17);--fg:light-dark(#12231d,#e6e8ec);--dim:light-dark(#5b6472,#8b93a3);--a:light-dark(#00775f,#2ee6bd);--l:light-dark(#d3e4dc,#1f342c)}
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
.hero{position:relative;height:23rem;display:flex;border-radius:12px;overflow:hidden;background:linear-gradient(120deg,#10382c,#171a21)}
.hero img{flex:1;min-width:0;object-fit:cover} .hero div{position:absolute;inset:auto 0 0;padding:4rem 1.5rem 1.2rem;background:linear-gradient(transparent,#000d);color:#fff} .hero em{color:#ddd}
.top4{display:grid;grid-template-columns:repeat(auto-fit,minmax(14rem,1fr));gap:1rem;margin:.8rem 0 1.5rem} .top4 div{border-left:1px solid var(--l);padding-left:.8rem} .top4 em{display:block}
.cols{display:grid;grid-template-columns:minmax(0,1fr) 21rem;gap:2rem} @media(max-width:60rem){.cols{grid-template-columns:minmax(0,1fr)}.hero{height:17rem}.hero h1{font-size:1.5rem}}
.box{background:var(--card);border:1px solid var(--l);border-radius:12px;padding:1rem;margin-bottom:1.2rem;overflow-wrap:anywhere} .lead{border-left:3px solid var(--a)}
ul{padding-left:1.1rem} li{margin-bottom:.6rem} article{border-bottom:1px solid var(--l);padding:.9rem 0;overflow-wrap:anywhere} summary{cursor:pointer;font-size:12px;color:var(--a)}
.nums{display:grid;grid-template-columns:repeat(auto-fit,minmax(11rem,1fr));gap:.8rem;margin:1rem 0} .nums>div{background:var(--card);border:1px solid var(--l);border-radius:10px;padding:.7rem}
.nums strong{display:block;font-size:1.4rem} .up{color:#4cc38a} .down{color:#e5707a} svg{width:100%;height:34px;fill:none;stroke:currentColor;stroke-width:2}
iframe{width:100%;height:85vh;border:0;border-radius:12px} .tv{height:540px;margin-bottom:1rem} .run h2{margin-top:1.5rem;color:var(--a)} [hidden]{display:none!important}
.an{background:var(--card);border-left:3px solid var(--a);border-radius:6px;padding:.6rem .8rem;font-size:13px}
.run article{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:1.5rem} @media(max-width:50rem){.run article{grid-template-columns:minmax(0,1fr)}}
.tone{font-size:12px} .positif{color:#4cc38a} .negatif{color:#e5707a}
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
.bar{display:grid;grid-template-columns:8rem 1fr 4.5rem;gap:.6rem;align-items:center;margin:.25rem 0;font-size:13px} .bar div{position:relative;height:.9rem} .bar i{position:absolute;top:0;bottom:0;border-radius:3px} .bar .pos{left:50%;background:#4cc38a} .bar .neg{right:50%;background:#e5707a}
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
.stack{display:grid;grid-template-columns:8rem 1fr;gap:.6rem;margin:.4rem 0;font-size:13px} .stack div{display:flex;border-radius:4px;overflow:hidden} .stack i{font-style:normal;text-align:center;color:#fff} i.positif{background:#4cc38a} i.netral{background:#596579} i.negatif{background:#e5707a}
@media(prefers-reduced-motion:reduce){*{animation:none!important}}
.box{border-radius:8px} table{font-variant-numeric:tabular-nums} th{text-transform:uppercase;font-size:11px;letter-spacing:.06em;color:var(--dim);cursor:pointer}
.scr{min-width:52rem} .scr tr[data-a],.scr tr[data-p]{cursor:pointer} .scr tr:hover td{filter:brightness(1.3)} .scr tr.sel td{box-shadow:inset 0 -2px var(--a)}
.sp{width:7rem!important;height:1.8rem!important;fill:none} .rng{display:block;width:6rem;height:4px;background:var(--l);position:relative;margin-left:auto} .rng i{position:absolute;top:-3px;width:3px;height:10px;background:var(--a)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(12rem,1fr));gap:.8rem;margin:1rem 0} .tiles>div{background:var(--card);border:1px solid var(--l);border-radius:8px;padding:.8rem} .tiles b{display:block;font-size:1.5rem}
.gl{stroke:var(--l)} .stats2{display:flex;gap:1.5rem;flex-wrap:wrap;font-size:13px;color:var(--dim)}
.bias{display:grid;grid-template-columns:5rem 1fr 6.5rem;gap:.5rem;align-items:center;font-size:13px;margin:.25rem 0} .bias div{position:relative;height:.7rem;background:linear-gradient(90deg,transparent 49.7%,var(--l) 49.7% 50.3%,transparent 50.3%)} .bias i{position:absolute;top:0;bottom:0;animation:grow .7s ease backwards} .bias .pos{left:50%;background:#4cc38a} .bias .neg{right:50%;background:#e5707a} @keyframes grow{from{width:0}}
.tm{position:relative;width:100%;aspect-ratio:16/8.5;min-height:28rem;margin:.6rem 0;overflow:hidden;border-radius:6px}
.gh{position:absolute;background:#163027;color:#fff;font:600 12px/22px 'IBM Plex Sans';padding:0 6px;overflow:hidden;white-space:nowrap}
.tl{position:absolute;display:grid;place-content:center;text-align:center;overflow:hidden;color:#fff;border:1px solid var(--bg);line-height:1.15;white-space:nowrap} .tl small{color:#fffc;font-size:.65em}
.ln{width:100%;height:auto;fill:none;stroke-width:1.6;margin-top:.5rem} .ln text{fill:var(--dim);stroke:none;font-size:13px} .zero{stroke:var(--dim)}
/* polish */
h3,.box h2{font-family:'IBM Plex Sans',sans-serif;letter-spacing:-.01em} .box{background:linear-gradient(180deg,light-dark(#fff,#0f1f19),var(--card));border-radius:12px;box-shadow:0 8px 24px #0003}
.box table td,.box table th{white-space:nowrap;padding:.5rem .6rem} .grid{grid-template-columns:repeat(auto-fit,minmax(min(34rem,100%),1fr))} .row{padding-block:.15rem}
.charts.two{grid-template-columns:repeat(auto-fit,minmax(min(40rem,100%),1fr))} .chart{margin:0} .ct{display:flex;justify-content:space-between;align-items:flex-start;gap:1rem;border-bottom:1px solid var(--l);padding-bottom:.6rem} .ct h3{text-transform:uppercase;letter-spacing:.1em;font-size:.9rem;margin:0}
.ln{touch-action:pan-y;stroke-width:1.8;stroke-linejoin:round} .ln text{font-family:'IBM Plex Sans';font-size:12px} .gl{stroke-dasharray:2 5} .cr{stroke:var(--dim);stroke-dasharray:4 3}
.legend{display:flex;flex-wrap:wrap;gap:.3rem 1.2rem;font-size:13px;border-top:1px solid var(--l);padding-top:.6rem;min-height:2.4rem} .legend i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:.4rem}
.moves{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(17rem,100%),1fr));gap:.8rem;margin-bottom:1rem} .mv{margin:0;position:relative;display:flex;flex-direction:column;gap:.3rem} .mv>small{padding-right:2rem} .mv h3{margin:0;flex:1} .mv strong{font-size:1.5rem}
.src{font:700 11px/18px 'IBM Plex Sans';width:18px;display:inline-block;text-align:center;border-radius:4px;color:#04201a;background:#2ee6bd} .src.P{background:#c4a7ff} .mv .src{position:absolute;top:.8rem;right:.8rem}
.pbar{display:block;height:5px;min-width:7rem;background:var(--l);border-radius:9px;overflow:hidden} .pbar i{display:block;height:100%}
.run{margin-top:2rem} .run section{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(24rem,100%),1fr));gap:.8rem} .run section h2{grid-column:1/-1;margin:1.2rem 0 0}
.run article{display:flex;flex-direction:column;gap:.5rem;background:var(--card);border:1px solid var(--l);border-radius:12px;padding:1rem} .run article>div:first-child{flex:1}
#more{display:block;margin:1.5rem auto}
.scr{min-width:74rem}
.dash{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(22rem,100%),1fr));gap:1rem;margin-bottom:1.5rem} .dash>.box{margin:0}
.ev{display:flex;justify-content:space-between;gap:1rem;padding:.6rem 0;border-bottom:1px solid var(--l)}
.stories{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(30rem,100%),1fr));gap:.8rem;align-items:start;margin-bottom:1.5rem} .stories .box{margin:0} summary small{display:block}
.tline{list-style:none;border-left:2px solid var(--a);padding-left:1rem;margin-left:.3rem} .tline li{position:relative} .tline li::before{content:"";position:absolute;left:-1.4rem;top:.45rem;width:10px;height:10px;border-radius:50%;background:var(--a)}
.mapwrap{display:grid;grid-template-columns:minmax(0,2.4fr) minmax(0,1fr);gap:1rem} @media(max-width:60rem){.mapwrap{grid-template-columns:minmax(0,1fr)}} #place{max-height:36rem;overflow:auto}
.wm{width:100%;height:auto} .wm path{fill:var(--l);stroke:var(--bg);stroke-width:.6} .wm path.hot{fill:#1f5a47} .wm g{cursor:pointer} .wm circle{fill:var(--a);fill-opacity:.75} .wm text{font-size:11px;text-anchor:middle;fill:#04201a;font-weight:700}
.cols30{display:flex;align-items:flex-end;gap:3px;height:8rem;margin:.8rem 0} .cols30 i{flex:1;background:var(--a);border-radius:3px 3px 0 0} #fng strong,#etf strong{font-size:2.6rem}
.fg{height:10px;border-radius:9px;background:linear-gradient(90deg,#e5707a,#d9a520,#4cc38a);position:relative;margin:.6rem 0} .fg i{position:absolute;top:-4px;width:4px;height:18px;background:var(--fg)}
/* kartu berita ringkas */
.run section{grid-template-columns:repeat(auto-fill,minmax(min(16rem,100%),1fr));gap:.6rem} .run h2{font-size:1.15rem}
.run article{padding:.7rem .8rem;gap:.35rem;border-radius:8px} .run h3{font-size:.88rem;line-height:1.35;margin:0 0 .25rem}
.run article p{font-size:12px;line-height:1.45;margin:0 0 .3rem;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.run article em,.run .tone{font-size:11px} .run .an{font-size:11px;line-height:1.4;padding:.3rem .5rem;border-left-width:2px} .run .an br{display:none} .run .an{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.run button{font-size:12px;padding:.15rem .7rem} .run .nums{grid-template-columns:repeat(auto-fit,minmax(10rem,1fr));gap:.5rem;font-size:12px;margin:.5rem 0} .run .nums>div{padding:.45rem .6rem}
.stories{grid-template-columns:repeat(2,minmax(0,1fr))} @media(max-width:50rem){.stories{grid-template-columns:minmax(0,1fr)}}
.mwrap{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:1rem;align-items:start;margin-bottom:1rem} #why{position:sticky;top:4rem;max-height:80vh;overflow:auto} @media(max-width:60rem){.mwrap{grid-template-columns:minmax(0,1fr)} #why{position:static}}
.acards{display:grid;grid-template-columns:repeat(auto-fill,minmax(9.5rem,1fr));gap:.5rem;margin-bottom:1rem}
.acards .ac{display:block;text-align:left;border-radius:10px;padding:.6rem .7rem;white-space:normal;background:var(--card);color:var(--fg)} .acards .ac[aria-pressed=true]{border-color:var(--a);box-shadow:0 0 0 1px var(--a)} .ac strong{display:block;font-size:1.5rem} .ac.u strong{color:#4cc38a} .ac.d strong{color:#e5707a} .ac small{display:block}
.ac i{display:flex;height:5px;margin:.35rem 0;background:var(--l);border-radius:9px;overflow:hidden} .ac em{background:#4cc38a} .ac u{background:#e5707a} #why .bias{grid-template-columns:6rem 1fr 2rem} #why .why{margin:0 0 .4rem 6.5rem} .bigv{font-size:2rem}
[data-src]::after{content:attr(data-src);display:block;grid-column:1/-1;width:100%;text-align:right;font-size:10px;letter-spacing:.04em;color:var(--dim);padding-top:.3rem} .tm[data-src]::after{position:absolute;right:4px;bottom:2px;width:auto;padding:0 6px;background:#000a;color:#fff;border-radius:4px}
.rv{opacity:0;transform:translateY(14px);transition:opacity .5s,transform .5s,border-color .2s} .rv.in{opacity:1;transform:none} .box.rv.in:hover{border-color:var(--a)}
.tl{transition:filter .15s,transform .15s} .tl:hover{filter:brightness(1.3);z-index:2;transform:scale(1.02)} #lag{width:14rem;vertical-align:middle;accent-color:var(--a)}
.srcs{border-top:1px solid var(--l);margin-top:2rem;padding:1rem 0 2rem} .srcs>div{display:grid;grid-template-columns:repeat(auto-fit,minmax(13rem,1fr));gap:1rem;margin-bottom:1rem} .srcs b{display:block} .srcs a{display:inline-block;margin:0 .7rem .2rem 0;font-size:12px;color:var(--dim)}
.bf h2{font-size:1.15rem;margin-top:1rem} .bf h3{font-size:.95rem;margin:1.4rem 0 .5rem}
.bf .sum{color:var(--fg);font-size:14px;margin:0 0 .5rem} .bf .sum small{margin-left:.7rem}
.bf .watch{display:flex;flex-wrap:wrap;gap:.35rem;align-items:center;margin-bottom:.7rem} .bf .watch span{font-size:12px;border:1px solid var(--l);border-radius:2rem;padding:.05rem .6rem}
.kp{display:grid;grid-template-columns:repeat(auto-fit,minmax(9rem,1fr));gap:.5rem} .kp>div{background:var(--card);border:1px solid var(--l);border-top:2px solid var(--dim);border-radius:8px;padding:.5rem .65rem} .kp b,.kp small,.kp em{display:block} .kp b{font-size:1.15rem}
.kp .sup{border-top-color:#4cc38a} .kp .sup em{color:#4cc38a} .kp .cau{border-top-color:#e7a15a} .kp .cau em{color:#e7a15a}
.bf .note{font-size:12px;line-height:1.5;margin:.4rem 0 0}
.themes{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(34rem,100%),1fr));gap:0 1.5rem;align-items:start} .bf-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(16rem,100%),1fr));gap:.6rem}
.bf figure{margin:0;background:var(--card);border:1px solid var(--l);border-radius:8px;padding:.5rem .6rem} .bf figcaption{font-weight:600;font-size:12px}
.bf .leg{display:flex;flex-wrap:wrap;gap:0 .8rem;font-size:11px;color:var(--dim)} .bf .leg i,.bf .tip i{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:4px}
.bf .pl{position:relative} .bf .pl svg{display:block;height:auto;touch-action:pan-y} .bf .pl text{fill:var(--dim);stroke:none;font:11px 'IBM Plex Sans',sans-serif} .bf .pl path{fill:none;stroke-width:1.6}
.bf .tip{position:absolute;top:4px;background:var(--card);border:1px solid var(--l);border-radius:6px;padding:4px 7px;font-size:11px;pointer-events:none}
.bf .box{padding:.4rem .7rem;margin:0} .bf table{font-size:12px} .bf td,.bf th{padding:.3rem .5rem} .bf details{margin-top:.6rem}
@media(prefers-reduced-motion:reduce){.rv{opacity:1;transform:none}}
.hb-hero{position:relative;overflow:hidden;text-align:center;border-radius:14px;padding:2rem 1rem 2.2rem;margin:0 0 1rem;background:radial-gradient(ellipse at 50% 120%,#ff7a3d55,transparent 65%),var(--card);border:1px solid #ff7a3d66}
.hb-hero>*{position:relative} .hb-hero strong{display:block;font-size:clamp(1.8rem,6vw,3.6rem);font-variant-numeric:tabular-nums;color:#ff9a5c;line-height:1.2;margin:.4rem 0}
.hb-hero .hb-fire{position:absolute;inset:0} .hb-fire i{position:absolute;bottom:-12px;left:calc(var(--x)*1%);width:8px;height:8px;border-radius:50%;background:#ffb347;box-shadow:0 0 10px 3px #ff5a1f;opacity:0;animation:ember var(--d) linear infinite;animation-delay:var(--w)}
.hb-fire i:nth-child(1){--x:6;--d:3.2s;--w:0s}.hb-fire i:nth-child(2){--x:14;--d:4.1s;--w:1.1s}.hb-fire i:nth-child(3){--x:23;--d:2.8s;--w:.5s}.hb-fire i:nth-child(4){--x:31;--d:3.7s;--w:2s}.hb-fire i:nth-child(5){--x:40;--d:3s;--w:1.6s}.hb-fire i:nth-child(6){--x:48;--d:4.4s;--w:.2s}.hb-fire i:nth-child(7){--x:57;--d:3.3s;--w:2.4s}.hb-fire i:nth-child(8){--x:65;--d:2.9s;--w:.9s}.hb-fire i:nth-child(9){--x:73;--d:4s;--w:1.8s}.hb-fire i:nth-child(10){--x:81;--d:3.5s;--w:.4s}.hb-fire i:nth-child(11){--x:89;--d:3.1s;--w:2.2s}.hb-fire i:nth-child(12){--x:95;--d:3.9s;--w:1.3s}
@keyframes ember{0%{transform:translate(0,0) scale(1);opacity:0}15%{opacity:.9}100%{transform:translate(14px,-190px) scale(.2);opacity:0}}
.hb-dot{color:#2fbf71;font-weight:700;margin-left:.5rem;animation:blink 1.4s infinite} @keyframes blink{50%{opacity:.25}}
.hb-bar{display:flex;height:18px;border-radius:9px;overflow:hidden;background:var(--l);margin:.5rem 0} .hb-bar i{animation:grow 1.2s ease backwards}
.hb-an{padding-left:1.1rem;line-height:1.55} .hb-an li{margin:.35rem 0} .hb-in{animation:hbin .6s ease backwards} @keyframes hbin{from{opacity:0;transform:translateY(10px)}}
.hb-svg{width:100%;height:auto;display:block;overflow:visible} .hb-col{stroke:none;fill:#ff7a3d;transform-box:fill-box;transform-origin:bottom;animation:hbup .7s ease backwards} .hb-col:hover{fill:#ffd08a} @keyframes hbup{from{transform:scaleY(0)}}
.hb-wrap{position:relative;cursor:crosshair;touch-action:pan-y;user-select:none} .hb-col.on{fill:#ffd08a}
.hb-x,.hb-sel{position:absolute;top:0;bottom:0;width:1px;background:currentColor;opacity:.5;pointer-events:none} .hb-sel{background:#2ee6bd;opacity:.18}
.hb-pt{position:absolute;width:10px;height:10px;margin:-5px;border-radius:50%;background:#2ee6bd;border:2px solid var(--card);pointer-events:none}
.hb-tip{position:absolute;top:6px;display:grid;gap:2px;white-space:nowrap;background:var(--card);border:1px solid var(--l);border-radius:8px;padding:.5rem .7rem;font-size:.8rem;pointer-events:none;z-index:5}
.hb-wrap [hidden]{display:none}
.hb-px,.hb-cum{fill:none;stroke:#2ee6bd;stroke-width:2;pointer-events:none} .hb-cum{stroke:#ff7a3d;stroke-width:2.5} .hb-area{fill:#ff7a3d22;stroke:none}
tr.hb-new td{animation:hbflash 2.5s ease} @keyframes hbflash{from{background:#ff7a3d88}}
/* v2 */
:root{--land:light-dark(#d5dce7,#18302a)} #hi{font-size:clamp(1.4rem,3.5vw,2.4rem)} #clock{font-variant-numeric:tabular-nums;margin-right:.6rem}
[data-src]::after{content:attr(data-src);display:block;grid-column:1/-1;width:100%;text-align:right;font-size:10px;font-weight:600;letter-spacing:.08em;color:var(--dim);padding-top:.4rem} [data-live]::after{color:#2fbf71;content:"● " attr(data-src)} .tm[data-src]::after{position:absolute;right:4px;bottom:3px;width:auto;padding:1px 8px;background:#000c;border-radius:4px}
#mk{background:var(--card);border:1px solid var(--l);border-radius:12px;padding:.35rem;width:max-content;max-width:100%;margin:1rem 0} #mk button{border:0;padding:.45rem 1.2rem;font-weight:600}
.tiles>div,.kpis>div{border-top:2px solid var(--a)} .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(9rem,1fr));gap:.6rem;margin:.8rem 0} .kpis>div{background:var(--bg);border-radius:8px;padding:.6rem .8rem;font-size:12px} .kpis small{display:block;text-transform:uppercase;letter-spacing:.06em} .kpis b{display:block;font-size:1.25rem}
.split{display:grid;grid-template-columns:minmax(0,2.2fr) minmax(0,1fr);gap:1rem;align-items:start} @media(max-width:60rem){.split{grid-template-columns:minmax(0,1fr)}}
#big h2{font-size:2rem;margin:0} #bs{height:auto;width:100%;fill:none} .rsi{width:100%;fill:none;stroke-width:1.4} .ax{fill:var(--dim);stroke:none;font-size:11px}
.fgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(19rem,100%),1fr));gap:.8rem;margin-bottom:.8rem} .fcard,.fgrid>div{background:var(--bg);border:1px solid var(--l);border-radius:10px;padding:.7rem .8rem} .fgrid h4{margin:0 0 .4rem;font-size:11px;text-transform:uppercase;letter-spacing:.1em} .fcard table{width:100%} .fcard td{border-bottom:1px solid var(--l);padding:.35rem .2rem}
[data-page="outlook"] .box{border-top:2px solid var(--a)} [data-page="outlook"] h3{text-transform:uppercase;font-size:.85rem;letter-spacing:.1em}
.wm .sea{fill:light-dark(#eaf1fb,#061610);stroke:var(--l)} .wm .grat{fill:none;stroke:var(--l);stroke-width:.4} .wm circle{fill:#fff;fill-opacity:.92;stroke:#ff6b4a;stroke-width:3} .wm text{fill:#111} .wm g:hover circle{stroke-width:7}
.rank{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center} .rank b{color:#ff8a65}
.grid>.box:has(#fredview){grid-column:1/-1} #fredview *{animation:none!important} .frow{display:grid;grid-template-columns:minmax(0,1fr) 5rem 5.5rem;gap:.5rem;align-items:center;padding:.4rem 0;border-bottom:1px solid var(--l);font-size:12px} .frow small{display:block} .frow>span:last-child{text-align:right} .frow .sp{width:5rem!important}
.fcard,.fgrid>div{min-width:0;overflow:hidden} #fredview .bias{grid-template-columns:4.5rem minmax(0,1fr) 3rem}
.leg i{display:inline-block;width:9px;height:9px;border-radius:50%;background:var(--c);margin-right:.4rem} .leg[aria-pressed=true]{background:var(--card);color:var(--fg);border-color:var(--c)} .leg[aria-pressed=false]{opacity:.45} .cor td,.cor th{text-align:center!important}
.grid:has(#cex){grid-template-columns:repeat(auto-fit,minmax(min(34rem,100%),1fr));align-items:start}
/* ukuran ringkas */
html{font-size:13.5px} body{font-size:13px}
#hi{font-size:1.6rem} h2{font-size:1.15rem} h3{font-size:.95rem} .box{padding:.85rem}
.nums strong,.tiles b,.kpis b,#big h2{font-size:1.15rem} .lead h2{font-size:1.4rem} #fng strong,#etf strong,.bigv,.mv strong,.ac strong,.ch strong,.ch.big strong{font-size:1.3rem}
.hero{height:15rem} .hero h1{font-size:1.35rem}
.tm{aspect-ratio:auto;height:26rem;min-height:0}
#bs,#bms,#cvs,#big .rsi{display:block;width:100%;max-width:52rem;height:auto;margin-inline:auto} .chart .ln,#stable .ln,#tvl .ln{max-height:13rem}
.wm{max-height:22rem} .gauge svg{height:7rem} .cols30{height:4.5rem} .ch svg{height:3.8rem} .ch.big svg{height:6rem}
/* v3 */
#bs,#bms,#cvs,#big .rsi,.ln,.chart .ln,#stable .ln,#tvl .ln{display:block;width:100%!important;max-width:none!important;max-height:none!important;height:auto!important}
.seg{background:var(--card);border:1px solid var(--l);border-radius:12px;padding:.35rem;width:max-content;max-width:100%} .seg button{border:0;font-weight:600;padding:.4rem 1.1rem}
.mapwrap{grid-template-columns:minmax(0,3fr) minmax(0,1fr)!important;align-items:start} @media(max-width:60rem){.mapwrap{grid-template-columns:minmax(0,1fr)!important}}
#world{background:radial-gradient(ellipse at 50% 35%,#0d3a2d,#04120d 75%);border-color:#1f5a47;color:#dcfce7} .wm{max-height:none!important;width:100%} .wm .sea{fill:none;stroke:#2b7a61} .wm .grat{stroke:#143d30} .wm path:not(.sea):not(.grat){stroke:#04120d;transition:filter .2s} .wm path:hover{filter:brightness(1.5)}
.wm circle{fill:#ffb020;fill-opacity:.95;stroke:#fff;stroke-width:1.5} .wm circle.pulse{fill:none;stroke:#ffb020;stroke-width:2;transform-box:fill-box;transform-origin:center;animation:ping 2.2s ease-out infinite} @keyframes ping{from{opacity:.9}to{transform:scale(2.3);opacity:0}} .wm text{fill:#1b1200}
.rank{display:grid;grid-template-columns:repeat(auto-fill,minmax(15rem,1fr));gap:.4rem .9rem;margin-top:.8rem} .rank small{grid-column:1/-1;color:#8fc7b0} .rank button{display:grid;grid-template-columns:8.5rem 1fr 2rem;gap:.5rem;align-items:center;text-align:left;border:0;color:#dcfce7;padding:.15rem 0} .rank button span{overflow:hidden;text-overflow:ellipsis} .rank i{height:6px;border-radius:9px;background:linear-gradient(90deg,#2dd4a7,#ffb020)} .rank b{color:#ffb020;text-align:right}
.pboard{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(27rem,100%),1fr));gap:1rem;align-items:start;margin-bottom:1rem} .pcard{margin:0} .pcard h3{margin:0;text-transform:uppercase;letter-spacing:.08em}
.prow{display:grid;grid-template-columns:18px minmax(0,1fr) 3.2rem 2.8rem;gap:.15rem .6rem;align-items:center;padding:.5rem 0;border-bottom:1px solid var(--l)} .prow>span:nth-child(2) b,.prow>span:nth-child(2) small{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis} .prow strong{font-size:1.15rem;text-align:right} .prow .pbar{grid-column:2/-1;height:4px}
.tenors{display:grid;grid-template-columns:repeat(auto-fit,minmax(6.5rem,1fr));gap:.5rem;margin-bottom:1rem} .tenors>div{background:rgba(var(--c),var(--o));border:1px solid var(--l);border-radius:10px;padding:.6rem;text-align:center} .tenors b{display:block;font-size:1.35rem} .tenors i{font-size:.7em;font-style:normal;color:var(--dim)} .tenors span{font-size:11px;color:var(--dim)}
[data-page="outlook"]:not([hidden]){columns:2 34rem;column-gap:1rem} [data-page="outlook"] .grid{display:contents} [data-page="outlook"] .box{break-inside:avoid;margin:0 0 1rem;display:inline-block;width:100%} [data-page="outlook"] h2,[data-page="outlook"] .tiles,[data-page="outlook"] #cal,[data-page="outlook"] .box:has(#fredview),[data-page="outlook"]>small{column-span:all}
.radar{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(25rem,100%),1fr));gap:1rem;align-items:start} .radar .box{margin:0;overflow:hidden} .radar table{width:100%;table-layout:auto} .radar td:first-child{white-space:normal!important;overflow-wrap:anywhere} .radar ol{padding-left:1.2rem;margin:0}
[data-page="outlook"].more:not([hidden]){columns:1}
.hud{display:flex;gap:1.5rem;align-items:center;flex-wrap:wrap;margin:1rem 0} .sweep{width:11rem;aspect-ratio:1;border-radius:50%;position:relative;overflow:hidden;border:1px solid var(--a);background:repeating-radial-gradient(circle,transparent 0 1.3rem,#2ee6bd22 1.35rem 1.4rem)}
.sweep i{position:absolute;inset:0;background:conic-gradient(#2ee6bd99,transparent 90deg);animation:spin 3s linear infinite} @keyframes spin{to{transform:rotate(360deg)}} .sweep b{position:absolute;width:8px;height:8px;border-radius:50%;background:#2ee6bd;top:28%;left:64%;animation:blip 3s infinite} .sweep b:nth-of-type(2){top:66%;left:35%;animation-delay:1.1s} .sweep b:nth-of-type(3){top:45%;left:20%;animation-delay:2s} @keyframes blip{0%,100%{opacity:.1}15%{opacity:1;box-shadow:0 0 12px #2ee6bd}}
.fade,.feed li{animation:rise .5s ease backwards} @keyframes rise{from{opacity:0;transform:translateY(12px)}} .feed{columns:2 24rem;padding-left:1.1rem} .feed li{break-inside:avoid}
.skel{display:block;height:.9rem;margin:.6rem 0;border-radius:6px;background:linear-gradient(90deg,var(--l),#ffffff1c,var(--l));background-size:200% 100%;animation:sh 1.2s linear infinite} @keyframes sh{to{background-position:-200% 0}}
.tk b{font-size:1.6rem!important} .tension{display:grid;grid-template-columns:minmax(14rem,1fr) 2fr;gap:1.5rem;align-items:center} .tension h2{font-size:2.2rem;margin:0} .tension i{font-size:1rem;font-style:normal;color:var(--dim)} .meter2{height:14px;border-radius:9px;background:var(--l);overflow:hidden} .meter2 em{display:block;height:100%;background:linear-gradient(90deg,#2fbf71,#d9a520,#f0616d);animation:grow 1.2s ease}
.act{display:flex;align-items:flex-end;gap:2px;height:8rem} .act i{flex:1;min-height:1px;background:#d94a4a;border-radius:2px 2px 0 0;animation:up .6s ease backwards} @keyframes up{from{height:0}}
.hm{display:grid;grid-template-columns:2.5rem repeat(24,minmax(1.4rem,1fr));gap:3px;min-width:44rem;align-items:center} .hm i{aspect-ratio:1.3;border-radius:4px;display:grid;place-content:center;font-style:normal;font-size:10px;background:rgba(240,80,80,calc(var(--o) * .9 + .06))} .hm u{text-decoration:none;font-size:10px;color:var(--dim)}
.tbar{display:grid;grid-template-columns:10rem 1fr 3rem;gap:.6rem;align-items:center;width:100%;border:0;text-align:left;border-radius:6px;padding:.2rem} .tbar i{height:6px;background:var(--l);border-radius:9px;overflow:hidden} .tbar em{display:block;height:100%;background:#f06c86;animation:grow .9s ease} .tbar.tn em{background:#2ee6bd} .tbar b{text-align:right}
.tcards{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(27rem,100%),1fr));gap:1rem;margin:1rem 0} .tc{margin:0;display:flex;flex-direction:column;gap:.4rem} .tch{display:flex;justify-content:space-between} .tch em{font-style:normal;font-size:11px;font-weight:700;padding:.1rem .5rem;border-radius:5px;background:#c0392b;color:#fff} .tch em.kO{background:#2563a8} .tch em.kF{background:#a9780f} .why2{border-top:1px solid var(--l);padding-top:.4rem} .why2 b{color:#f06c86} .tags span{display:inline-block;font-size:10px;border:1px solid var(--l);border-radius:4px;padding:0 .4rem;margin:0 .3rem .3rem 0;text-transform:uppercase}
@media(max-width:50rem){.tension{grid-template-columns:1fr}}
.mwrap{grid-template-columns:minmax(0,1fr)!important} #why{position:static!important;max-height:none!important;overflow:visible!important;columns:3 20rem} #why>h3,#why>small:first-of-type{column-span:all}
#rank{columns:2 26rem;column-gap:2rem} .rk{display:grid;grid-template-columns:1.8rem 6rem 1fr 3.5rem;gap:.6rem;align-items:center;width:100%;border:0;border-radius:6px;padding:.15rem .3rem;break-inside:avoid;text-align:left} .rk u{text-decoration:none;color:var(--dim)} .rk i{position:relative;height:.6rem;background:linear-gradient(90deg,transparent 49.7%,var(--dim) 49.7% 50.3%,transparent 50.3%)} .rk em{position:absolute;top:0;bottom:0;animation:grow .7s ease backwards} .rk .pos{left:50%;background:#2fbf71} .rk .neg{right:50%;background:#f0616d} .rk b{text-align:right} .rk[aria-pressed=true]{background:var(--l);color:var(--fg)}
.lq{transition:all .6s ease;gap:.2rem} .lq strong{font-size:.85em;display:block} .lq small{font-size:.5em} .vt{height:18rem!important;min-height:0!important}
.desk{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:2rem;align-items:start} @media(max-width:60rem){.desk{grid-template-columns:minmax(0,1fr)}} .lede{font:600 1.45rem/1.45 'Source Serif 4',serif;color:var(--fg);border-bottom:1px solid var(--l);padding-bottom:1rem} .desk article h3{font-size:1.15rem} .desk article p{color:var(--fg)} .srcl{list-style:none;padding:0} .srcl li{border-bottom:1px solid var(--l);padding:.5rem 0} .srcl a{color:var(--a)}
/* v4 */
#tm{height:46rem!important} .gh{z-index:3;font-size:13px!important;line-height:1.9!important;background:#0f3b30!important;border:1px solid var(--bg);text-transform:uppercase;letter-spacing:.05em} .gh b{margin-left:.5rem;color:#9ff5d8} .tl{text-shadow:0 1px 2px #0008}
.radar{display:block!important;columns:3 24rem;column-gap:1rem} .radar .box{break-inside:avoid;display:inline-block;width:100%;margin:0 0 1rem!important}
#cal{display:grid;grid-template-columns:repeat(auto-fit,minmax(15rem,1fr));gap:.8rem} #cal .box{margin:0}
[data-page="outlook"] .tiles{grid-template-columns:repeat(auto-fit,minmax(14rem,1fr))}
.momo{display:grid;grid-template-columns:repeat(auto-fill,minmax(5.5rem,1fr));gap:3px} .momo i{font-style:normal;font-size:10px;color:#fff;border-radius:4px;padding:.3rem;text-align:center;overflow:hidden;white-space:nowrap} .momo b{display:block;font-size:12px}
.ban{display:flex;justify-content:space-between;align-items:center;gap:1rem;height:8.5rem;margin:1rem 0;padding-left:1.5rem;border:1px solid var(--l);border-radius:14px;overflow:hidden;background:linear-gradient(110deg,#0b3b2e,#081410 60%);color:#fff} .ban h2{margin:0!important;font-size:1.8rem!important} .ban p{margin:0;color:#a9d6c4} .ban svg{height:100%;width:60%;flex:none;stroke-width:1.5} @media(max-width:40rem){.ban svg{width:35%}}
.bob{animation:bob 3s ease-in-out infinite alternate} @keyframes bob{to{transform:translateY(-10px)}} .wave{stroke-width:2.5;animation:drift linear infinite} @keyframes drift{to{transform:translateX(400px)}} .grow2{transform-box:fill-box;transform-origin:bottom;animation:gy 2.4s ease-in-out infinite alternate} @keyframes gy{from{transform:scaleY(.35)}}
.themes{display:grid;grid-template-columns:repeat(auto-fit,minmax(13rem,1fr));gap:.8rem;margin-bottom:1rem} .th{margin:0} .th>span{font-size:1.8rem;float:right} .th b{display:block;font-size:2rem} .th i,.srow i{display:block;height:6px;background:var(--l);border-radius:9px;overflow:hidden} .th em,.srow em{display:block;height:100%;background:linear-gradient(90deg,#34d399,#2ee6bd);animation:grow 1s ease}
.sgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(18rem,100%),1fr));gap:1rem} .scard{background:var(--card);border:1px solid var(--l);border-radius:14px;overflow:hidden;display:flex;flex-direction:column;transition:transform .2s} .scard:hover{transform:translateY(-4px)} .scard.big{grid-column:1/-1}
.scv{position:relative;height:6.5rem;display:grid;place-items:center;background:linear-gradient(135deg,hsl(var(--h) 60% 28%),hsl(calc(var(--h) + 60) 65% 45%));overflow:hidden} .scard.big .scv{height:11rem} .scv span{font-size:2.8rem;animation:bob 2.5s ease-in-out infinite alternate} .scv img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover} .scv em{position:absolute;left:.6rem;bottom:.6rem;font-style:normal;font-size:11px;font-weight:700;background:#000b;color:#fff;border-radius:99px;padding:.1rem .6rem}
.sbody{padding:.9rem;display:flex;flex-direction:column;gap:.4rem;flex:1} .sbody p{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;flex:1} .outlets i{display:inline-block;width:9px;height:9px;border-radius:50%;background:var(--a);margin-right:3px}
.srow{display:grid;grid-template-columns:8rem 1fr 2rem;gap:.5rem;align-items:center;font-size:12px;margin:.3rem 0} .desk{grid-template-columns:minmax(0,2.6fr) minmax(0,1fr)!important;gap:1rem!important} @media(max-width:60rem){.desk{grid-template-columns:minmax(0,1fr)!important}} .tl2{border-left:2px solid var(--a);padding-left:.8rem}
.nimg{width:100%;aspect-ratio:16/8;object-fit:cover;border-radius:6px}
/* v5 */
#why{display:none!important} .acards{grid-template-columns:repeat(auto-fill,minmax(19rem,1fr))!important} .acards .ac{background:var(--card);border:1px solid var(--l);border-radius:12px;padding:.8rem} .achd{display:flex;justify-content:space-between;align-items:baseline;font-weight:600;font-size:1.05rem}
.whyl{margin-top:.45rem} .whyl label{display:block;font-size:10px;text-transform:uppercase;letter-spacing:.08em;font-weight:700} .whyl span{display:inline-block;color:var(--fg);font-size:11px;border:1px solid var(--l);border-radius:6px;padding:0 .4rem;margin:0 .25rem .25rem 0} .whyl.up b{color:#2fbf71} .whyl.down b{color:#f0616d}
[data-page="outlook"]:not(.more):not([hidden]){display:grid!important;columns:auto!important;grid-template-columns:repeat(auto-fit,minmax(min(36rem,100%),1fr));grid-auto-flow:row dense;gap:1rem;align-items:stretch}
[data-page="outlook"]:not(.more)>h2,[data-page="outlook"]:not(.more)>.ban,[data-page="outlook"]:not(.more)>.tiles,[data-page="outlook"]:not(.more)>small,[data-page="outlook"]:not(.more) .box:has(#fredview){grid-column:1/-1}
[data-page="outlook"]:not(.more) .box{width:auto!important;margin:0!important;display:block!important} [data-page="outlook"] .box[hidden]{display:none!important} [data-page="outlook"]>h2{margin:.5rem 0 0!important}
.grid.vols{grid-template-columns:repeat(2,minmax(0,1fr))!important} @media(max-width:60rem){.grid.vols{grid-template-columns:minmax(0,1fr)!important}} .grid.vols>.wide{grid-column:1/-1} .vt{height:24rem!important;container-type:inline-size} .vt .tl{padding:0 3px} .vt .tl b{max-width:100%;overflow:hidden;text-overflow:ellipsis}
.lqsec{width:100%;margin:1.5rem 0} .lqsec .box{margin:0;width:100%} .lqsec h2{margin:0 0 .6rem} #lqm{height:30rem!important} .lqsec .kpis{grid-template-columns:repeat(3,minmax(0,1fr));text-align:center} @media(max-width:40rem){.lqsec .kpis{grid-template-columns:minmax(0,1fr)}}
#lqm{height:36rem!important} .lqt{line-height:1.2;gap:.1rem} .lqt b,.lqt span,.lqt small{display:block;white-space:nowrap} .lqt span{font-size:.95em;font-weight:600} .lqt small{font-size:.68em} .lqt:hover{outline:2px solid #fff;z-index:2}
#lql{margin-top:1rem} .lqrow{display:grid;grid-template-columns:2rem 7rem minmax(0,1fr) 5.5rem 7rem;gap:.8rem;align-items:center;padding:.45rem .3rem;border-top:1px solid var(--l);font-size:14px} .lqrow u{text-decoration:none;color:var(--dim)} .lqrow strong,.lqrow>span{text-align:right} .lqrow i{display:flex;height:12px;width:var(--w);border-radius:9px;overflow:hidden;animation:grow .8s ease} .lqrow em{background:#22ab94} .lqrow s{background:#f23645}
@media(max-width:40rem){.lqrow{grid-template-columns:1.2rem 3.5rem minmax(0,1fr) 4rem;gap:.4rem;font-size:12px} .lqrow>span{display:none}}
.pulse{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,3fr);gap:1rem;margin:1rem 0;align-items:stretch} .pulse>.box{margin:0} .pulse .lead h2{font-size:1.5rem;margin:0} #pulse{display:grid;grid-template-columns:repeat(auto-fit,minmax(11rem,1fr));gap:1rem} #pulse button{display:block;text-align:left;border-radius:12px;padding:.8rem 1rem;background:var(--card);white-space:normal;border-top:2px solid var(--a);transition:transform .2s} #pulse button:hover{transform:translateY(-3px)} #pulse small,#pulse span{display:block} #pulse b{display:block;font-size:1.4rem;color:var(--fg)} @media(max-width:60rem){.pulse{grid-template-columns:minmax(0,1fr)}}
#exp{display:grid!important;columns:auto!important;grid-template-columns:repeat(3,minmax(0,1fr));gap:1rem;align-items:start} #exp .box{margin:0!important;min-width:0;display:block!important} #exp td,#exp th{padding:.5rem .4rem!important} #exp td:first-child{white-space:normal!important;overflow-wrap:anywhere} @media(max-width:60rem){#exp{grid-template-columns:minmax(0,1fr)}}
[data-page="outlook"].ol:not(.more):not([hidden]){display:block!important}
.osec{margin:2rem 0} .ohd{display:flex;gap:.8rem;align-items:center;margin-bottom:.8rem;border-bottom:1px solid var(--l);padding-bottom:.5rem} .ohd i{font-style:normal;font-weight:700;width:2rem;height:2rem;border-radius:50%;display:grid;place-items:center;background:var(--a);color:var(--bg)} .ohd h2{margin:0!important}
.ofl{display:flex;flex-wrap:wrap;gap:1rem;align-items:stretch} .ofl>*{flex:1 1 24rem;min-width:0;margin:0!important} .ofl>.box:has(#fredview),.ofl>#chain,.ofl>#mkt,.ofl>#cal,.ofl>.box:has(#momo){flex-basis:100%}
.ofl>#mkt{display:flex!important;columns:auto!important;flex-wrap:wrap;gap:1rem} .ofl>#mkt>.box{flex:1 1 22rem;margin:0!important;width:auto!important} .ofl .gauge{display:flex!important;flex-direction:column;justify-content:center;align-items:center} .ofl .gauge svg{height:12rem}
.perf{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.2fr);gap:1.2rem;align-items:start} @media(max-width:60rem){.perf{grid-template-columns:minmax(0,1fr)}}
.prk{display:grid;grid-template-columns:1.6rem minmax(0,11rem) minmax(0,1fr) 3rem;gap:.6rem;align-items:center;padding:.3rem .2rem;border-radius:6px;animation:rise .5s ease backwards} .prk:hover{background:var(--l);color:var(--fg)} .prk u{text-decoration:none;color:var(--dim)} .prk span{overflow:hidden;white-space:nowrap;text-overflow:ellipsis;font-weight:600} .prk small{display:block} .prk i{height:9px;background:var(--l);border-radius:9px;overflow:hidden} .prk em{display:block;height:100%;border-radius:9px;background:linear-gradient(90deg,#34d399,#2ee6bd);animation:grow .9s ease backwards} .prk b{text-align:right}
.pplot circle{fill:var(--a);fill-opacity:.55;stroke:none;cursor:pointer} .pplot circle.on{fill:#ffb020;fill-opacity:1} .ptip{min-height:2.6rem;font-size:12px;color:var(--dim);padding:.3rem 0} .pan{padding-left:1.1rem}
.st{display:flex;gap:.6rem;align-items:center;padding:.45rem 0;border-bottom:1px solid var(--l)} .st i{width:10px;height:10px;border-radius:50%;flex:none} .st span{margin-left:auto;color:var(--dim);text-align:right}
.radar.mz{display:grid!important;columns:auto!important;grid-template-columns:repeat(var(--n),minmax(0,1fr));gap:1rem;align-items:stretch} .mzc{display:flex;flex-direction:column;gap:1rem;min-width:0} .mzc>.box{display:block!important;margin:0!important;width:auto!important}
.ax1{border-top:1px solid var(--l);padding:.5rem 0} .ax1 summary{color:var(--fg);font-size:13px} .ax1 p{font-size:12px;margin:.4rem 0} .ax1 a{color:var(--a);font-size:12px} .axf{margin:.4rem 0} .axs{margin:.6rem 0 0}
.axb{display:grid;grid-template-columns:minmax(0,11rem) minmax(0,1fr) 3rem;gap:.6rem;align-items:center;width:100%;border:0;border-radius:6px;text-align:left;padding:.3rem .4rem;white-space:normal} .axb[aria-pressed=true]{background:var(--l);color:var(--fg)} .axb i{height:8px;background:var(--l);border-radius:9px;overflow:hidden} .axb em{display:block;height:100%;background:linear-gradient(90deg,#a78bfa,#2ee6bd);animation:grow .9s ease backwards} .axb b{text-align:right} .axc{display:inline-block;border:1px solid var(--l);border-radius:2rem;padding:0 .6rem;margin:0 .3rem .3rem 0;font-size:11px}
.lqrow em{background:#a81d31!important} .lqrow s{background:#f23645!important}
.flag{display:inline-block;vertical-align:-2px;margin-right:.35rem;border-radius:2px;box-shadow:0 0 0 1px #ffffff26}
.st-red{color:#f0616d!important} .st-yellow{color:light-dark(#9a6b00,#f5c542)!important} .st-green{color:light-dark(#0b7a45,#2fbf71)!important}
.bx-red{border-left:4px solid #f0616d!important;background:linear-gradient(110deg,#f0616d22,transparent 70%),var(--card)!important} .bx-yellow{border-left:4px solid #f5c542!important;background:linear-gradient(110deg,#f5c54222,transparent 70%),var(--card)!important} .bx-green{border-left:4px solid #2fbf71!important;background:linear-gradient(110deg,#2fbf7122,transparent 70%),var(--card)!important}
.tone.netral,.tbar.tn em{color:inherit} .stack i.netral{background:#d9a520}
.nimg{position:relative;width:100%;aspect-ratio:16/8;border-radius:6px;overflow:hidden;display:grid;place-items:center;flex:none;background:linear-gradient(135deg,hsl(var(--h) 55% 22%),hsl(calc(var(--h) + 40) 60% 36%))} .nimg span{font:700 1.05rem 'Source Serif 4',serif;color:#ffffffd9;padding:0 .6rem;text-align:center} .run article .nimg img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover} .run article>.nimg{flex:none}
</style>
<div class="w head"><div><h1 id="hi">Hola Bitches</h1><small>Enjoy Bitchess by otosakayuu</small></div><div><b id="clock"></b> <small>Update: @@DATE@@</small> <button id="theme">Light / dark</button></div></div>
<nav><div class="w row"><button data-v="today">Today</button><button data-v="market">Markets</button><button data-v="macro">Macro</button><button data-v="outlook">Outlook</button><button data-v="trump">Trump</button><button data-v="risk">World risk</button><button data-v="pe">Private equity</button><button data-v="radar">Radar</button></div></nav>
<main class="w">
<div data-page="today"><div class="nums" id="nums"></div><div class="pulse">@@SHORT@@<div id="pulse"></div></div><div class="trend">@@TREND@@</div>
<div class="hero">@@COVER@@<div><em>Today's focus</em><h1>@@LEADH@@</h1></div></div><div class="top4">@@TOP@@</div>
<div class="dash"><div class="box lead"><h2>Lead story</h2><p>@@LEADP@@</p>@@LEADS@@<p><b>Coverage:</b> @@COUNT@@</p><ul>@@OLDER@@</ul></div>@@ODDS@@<section class="box"><h2>Upcoming events</h2><div id="agenda"></div></section></div>
<h2>Story timelines</h2><div class="stories">@@STORIES@@</div>
<h2>News map</h2><div class="mapwrap"><div class="box" id="world">Loading map…</div><div class="box" id="place">Click a dot to read the headlines for that country.</div></div>
<div class="run"><h2>All news</h2><div class="row"><button data-c="">All</button>@@CHIPS@@</div><p><small>Tone and notes are generated from keywords. They can be wrong and are not investment advice.</small></p><div class="nums">@@PULSE@@</div><p><input id="q" type="search" placeholder="Search headlines" aria-label="Search headlines"></p>@@RUN@@<button id="more">Load more</button></div></div>
<div data-page="market"><div class="row" id="mk"><button data-k="tape">The Tape</button><button data-k="scr">Screener</button><button data-k="ex">Exchanges</button><button data-k="pred">Predictions</button><button data-k="burn">HYPE Burn</button></div>
<div data-mk="tape"><div class="tiles" id="hs"></div><div class="tm" id="tm">Loading Hyperliquid…</div><small>Tile size follows 24h volume (compressed); colour is the 24h move. Hyperliquid perpetuals, not exchange closing prices.</small>
<div class="lqsec"><h2>Liquidations</h2><div class="box"><div class="ct"><div><h3>Liquidation heatmap</h3><small id="lqs"></small></div><div><div class="row" id="lqw"></div><div class="row" id="lqv"></div></div></div><div class="tm vt" id="lqm"></div><div class="kpis" id="lqk"></div><div id="lql"></div></div></div>
<div class="row" id="tr"></div><div class="charts two" id="lines"></div></div>
<div data-mk="burn" hidden>
<div class="hb-hero"><div class="hb-fire" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div>
<small>HYPE permanently removed by the Assistance Fund <span class="hb-dot">● LIVE</span></small><strong id="hbtot">Loading…</strong><span id="hbusd"></span></div>
<div class="tiles" id="hbk"></div>
<div class="box" data-src="Hyperliquid · token details"><h3>Supply</h3><div class="hb-sup" id="hbsup"></div></div>
<div class="box"><h3>Analysis</h3><ul class="hb-an" id="hban"><li>Loading history…</li></ul></div>
<div class="box" data-src="DefiLlama · Hyperliquid daily candles"><div class="ct"><div><h3>Burn history</h3><small id="hbsub"></small></div><div><div class="row" id="hbr"></div><div class="row" id="hbu"></div></div></div><div id="hbch"></div><h3>Cumulative</h3><div id="hbcum"></div></div>
<div class="box scroll" data-live data-src="Hyperliquid fills"><h3>Latest buybacks</h3><table id="hbt"></table></div>
<small>Total is the fund's on-chain HYPE balance. HyperEVM gas burns are not included. History is DefiLlama "holders revenue" in USD (it includes some non-buyback items such as burned priority fees); HYPE amounts in history are estimates using each day's closing price.</small></div>
<div data-mk="pred"><div class="tiles" id="pstat"></div><h3>Biggest moves</h3><div class="moves" id="moves"></div><div class="row" id="ps"></div><div class="pboard" id="pm"></div><small>Kalshi (K) and Polymarket (P) combined. Each card lists the most traded markets in that category. Snapshot from the last site update.</small><div class="box scroll"><h3>Most traded</h3><table id="ptop"></table></div></div>
<div data-mk="scr"><div class="tiles" id="tiles"></div><div class="box" id="big"></div>
<input id="sq" type="search" placeholder="Search the screener" aria-label="Search the screener"><div class="row" id="cls"></div><div class="box scroll"><table class="scr" id="scr"></table></div>
<h2>24h volume by venue</h2><div class="grid vols"><div class="box"><h3>CEX spot</h3><div class="tm vt" id="vs"></div></div><div class="box"><h3>CEX derivatives</h3><div class="tm vt" id="vd"></div></div><div class="box wide"><h3>Perp DEX</h3><small>24h volume reported to CoinGecko, updated hourly</small><div class="tm vt" id="vp"></div></div><div class="box wide"><h3>Spot DEX</h3><small>24h volume from DefiLlama</small><div class="tm vt" id="vx"></div></div></div>
<h2>Crypto venues (live)</h2><div class="grid"><div class="box"><h3>Price across exchanges</h3><div id="cex"></div></div><div class="box"><h3>Hyperliquid perpetuals</h3><div id="hl"></div></div></div></div></div>
<div data-page="macro"><div class="row seg" id="mt"><button data-j="bias">Asset bias</button><button data-j="brief">US macro brief</button><button data-j="curve">Yield curve</button><button data-j="btc">BTC vs M2</button><button data-j="ind">Indicators</button></div><div data-mc="bias"><h2>Where assets lean after the latest FRED data</h2>
<div class="tiles" id="msum"></div><div class="box"><h3>Ranking: strongest to weakest</h3><div id="rank"></div></div><div class="mwrap"><div id="flow"></div><div class="box" id="why"></div></div>
</div><div data-mc="brief">@@BRIEF@@</div><div data-mc="curve"><div class="box"><h3>US Treasury yield curve</h3><div id="curve"></div></div></div><div data-mc="btc"><div class="box"><h3>Bitcoin vs US M2 money supply</h3><div id="bm"></div></div>
</div><div data-mc="ind"><div class="box scroll"><h3>Indicators. Select a row to isolate its effect.</h3><table class="scr" id="ind"></table></div></div></div>
<div data-page="trump"><h2>Trump tracker</h2>@@TRUMP@@</div>
<div data-page="risk"><h2>World risk</h2>@@RISKDESK@@</div>
<div data-page="pe"><h2>Private equity and private credit</h2>@@PEDESK@@</div>
<div data-page="radar"><div class="hud"><div class="sweep"><i></i><b></b><b></b><b></b></div><div><h2>AI radar</h2><p>Models, papers, apps and code that are moving right now.</p><button id="spin">Surprise me</button><div id="spot"></div></div></div><div class="box"><h3>AI headlines</h3><ul class="feed">@@AINEWS@@</ul></div><div class="box" data-src="Artificial Analysis via OpenRouter · live"><div class="ct"><div><h3>Top LLM performance</h3><small id="psub">Loading benchmark scores…</small></div><div class="row" id="ptab"></div></div>
<div class="kpis" id="pkpi"></div><div class="perf"><div id="prank"><span class="skel"></span><span class="skel"></span><span class="skel"></span></div><div><div id="pplot"></div><ul class="pan" id="pan"></ul></div></div></div><div class="radar" id="radar"></div></div>
<div data-page="outlook">@@FULL@@<div class="grid"><div class="box" id="fng">Loading Fear and Greed…</div><div class="box" id="etf"></div></div><h2>On-chain and market structure</h2><div class="tiles" id="chain"></div><div class="grid"><div class="box" id="stable"></div><div class="box" id="tvl"></div></div><h2>Upcoming catalysts</h2></div><div data-page="outlook" class="more"><h2>Market pulse</h2><div class="grid"><div class="box"><h3>US sector performance, 1 month</h3><div id="secbars"></div></div><div class="box"><h3>Momentum map</h3><div class="row"><small>Tile colour is the 1 month move.</small></div><div id="momo"></div></div></div><div class="radar" id="mkt"></div><h2>Upcoming catalysts</h2><div id="cal" class="grid"></div></div>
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
const table=(h,r)=>r.length?`<table><tr>${h.map(x=>`<th>${x}</th>`).join('')}</tr>${r.map(x=>`<tr>${x.map(y=>`<td>${y}</td>`).join('')}</tr>`).join('')}</table>`:'<small>Data unavailable.</small>';
function card(name,price,ch,p,note){
 const lo=Math.min(...p),w=Math.max(...p)-lo||1,pts=p.map((y,i)=>`${i/(p.length-1)*100},${32-(y-lo)/w*30}`).join(' ');
 return `<div class="${ch<0?'down':'up'}"><small>${name}</small><strong>${n(price)}</strong>${pc(ch)}<svg viewBox="0 0 100 34" preserveAspectRatio="none"><polyline vector-effect="non-scaling-stroke" points="${pts}"/></svg><small>${note}</small></div>`;
}
async function prices(){
 const out=IDX.map(x=>card(x[0],x[1],x[2],x[3],'Yahoo Finance · snapshot'));
 for(const c of ['BTC','ETH'])try{
  const [t,k]=await Promise.all([J(`${BN}ticker/24hr?symbol=${c}USDT`),J(`${BN}klines?symbol=${c}USDT&interval=1h&limit=48`)]);
  out.push(card(c,t.lastPrice,+t.priceChangePercent,k.map(x=>+x[4]),'Binance · live'));
 }catch(e){out.push(`<div><small>${c}</small><br>Unavailable</div>`)}
 try{
  const k=await J('https://api.hyperliquid.xyz/info',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({type:'candleSnapshot',req:{coin:'HYPE',interval:'1h',startTime:Date.now()-1728e5,endTime:Date.now()}})}),p=k.map(x=>+x.c);
  out.push(card('HYPE',p.at(-1),(p.at(-1)/p[Math.max(0,p.length-25)]-1)*100,p,'Hyperliquid · live'));
 }catch(e){out.push('<div><small>HYPE</small><br>Unavailable</div>')}
 id('nums').innerHTML=out.join('');
}
async function cex(){
 const coins='BTC ETH SOL XRP BNB DOGE ADA AVAX LINK LTC BCH DOT NEAR UNI AAVE SUI APT ARB OP ATOM FIL ETC XLM HBAR INJ TIA PEPE SHIB TRX ZEC'.split(' ');
 const r=await Promise.allSettled([J(BN+'ticker/price'),J('https://www.okx.com/api/v5/market/tickers?instType=SPOT'),J('https://api.bybit.com/v5/market/tickers?category=spot'),J('https://api.coinbase.com/v2/exchange-rates?currency=USD')]);
 const map=(l,k,v)=>Object.fromEntries((l||[]).map(x=>[x[k],+x[v]]));
 const B=map(r[0].value,'symbol','price'),O=map(r[1].value?.data,'instId','last'),Y=map(r[2].value?.result?.list,'symbol','lastPrice'),C=r[3].value?.data?.rates||{};
 id('cex').innerHTML=table(['Coin','Binance','OKX','Bybit','Coinbase','Spread'],coins.map(c=>{const p=[B[c+'USDT'],O[c+'-USDT'],Y[c+'USDT'],C[c]?1/C[c]:0],ok=p.filter(Boolean);return ok.length?[c,...p.map(x=>x?n(x,x<1?6:2):'-'),ok.length>1?((Math.max(...ok)/Math.min(...ok)-1)*100).toFixed(2)+'%':'-']:null}).filter(Boolean));
}
async function dex(){
 try{
  const [meta,ctx]=await J('https://api.hyperliquid.xyz/info',{method:'POST',headers:{'Content-Type':'application/json'},body:'{"type":"metaAndAssetCtxs"}'});
  const l=meta.universe.map((u,i)=>({c:u.name,...ctx[i]})).sort((a,b)=>b.dayNtlVlm-a.dayNtlVlm).slice(0,30);
  id('hl').innerHTML=table(['Perp','Price','24h','Funding/hr','OI'],l.map(x=>[esc(x.c),n(x.markPx,4),pc((x.markPx/x.prevDayPx-1)*100),(x.funding*100).toFixed(4)+'%','$'+big(x.openInterest*x.markPx)]));
 }catch(e){id('hl').innerHTML=table([],[])}
}
// jadwal resmi 2027 (disusun 23 Des 2026; bisa berubah)
function zoned(date,time,tz){const g=new Date(`${date}T${time}:00Z`);
 const p=Object.fromEntries(new Intl.DateTimeFormat('en-US',{timeZone:tz,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(g).map(x=>[x.type,x.value]));
 return new Date(g.getTime()*2-Date.UTC(p.year,p.month-1,p.day,p.hour,p.minute))}
const y27=d=>d.map((v,i)=>`2027-${String(i+1).padStart(2,'0')}-${String(v).padStart(2,'0')}`),md=l=>l.split(' ').map(x=>'2027-'+x),NY='America/New_York';
const SCHED=[
 ['FOMC Rate Decision','🇺🇸',NY,'14:00',md('01-27 03-17 04-28 06-09 07-28 09-15 11-17')],
 ['ECB Rate Decision','🇪🇺','Europe/Berlin','14:15',md('02-04 03-18 04-29 06-10 07-22 09-09 10-28 12-16')],
 ['BOE Rate Decision','🇬🇧','Europe/London','12:00',md('02-04 03-18 04-29 06-17 07-29 09-16 11-04 12-16')],
 ['BOJ Rate Decision','🇯🇵','Asia/Tokyo','12:00',md('01-22 03-18 04-28 06-11 07-22 09-22 10-29 12-17')],
 ['RBA Rate Decision','🇦🇺','Australia/Sydney','14:30',md('02-09 03-23 05-04 06-22 08-10 09-28 11-02 12-14')],
 ['BOC Rate Decision','🇨🇦','America/Toronto','09:45',md('01-27 03-03 04-28 06-02 07-21 09-08 10-27 12-08')],
 ['SNB Rate Decision','🇨🇭','Europe/Zurich','09:30',md('03-18 06-24 09-23 12-16')],
 ['Nonfarm Payrolls (NFP)','🇺🇸',NY,'08:30',y27([8,5,5,2,7,4,2,6,3,8,5,3])],
 ['US CPI (Inflation)','🇺🇸',NY,'08:30',y27([13,11,10,13,12,10,14,11,14,14,10,10])],
 ['US PPI (Producer Prices)','🇺🇸',NY,'08:30',y27([14,12,12,14,13,11,15,10,10,15,12,15])],
 ['US Retail Sales','🇺🇸',NY,'08:30',y27([15,17,16,16,14,16,16,16,16,15,16,15])],
 ['US Core PCE (Fed favorite)','🇺🇸',NY,'08:30',y27([28,25,31,29,27,25,29,25,30,28,24,22])],
];
const ALL_SCHEDULED=SCHED.flatMap(([name,flag,tz,time,dates])=>dates.map(date=>({name,flag,d:zoned(date,time,tz),timed:true})));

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


// Windows tidak punya emoji bendera, jadi dipakai gambar
function fl(f){
 const c=[...(f||'')].map(x=>x.codePointAt(0)-0x1F1E6);
 if(c.length!==2||c.some(v=>v<0||v>25))return f||'';
 const k=String.fromCharCode(...c.map(v=>97+v));
 return `<img class="flag" src="https://flagcdn.com/24x18/${k}.png" srcset="https://flagcdn.com/48x36/${k}.png 2x" width="20" height="15" alt="${k.toUpperCase()}" title="${k.toUpperCase()}">`;
}
function calendar(){
 const now=new Date(),t0=Date.UTC(now.getUTCFullYear(),now.getUTCMonth(),now.getUTCDate());
 const all=[...ALL_SCHEDULED];
 all.push({name:'Initial Jobless Claims',flag:'🇺🇸',d:nextJoblessClaims(new Date(t0))},{name:'Options Expiry (monthly)',flag:'📈',d:nextOptionsExpiry(new Date(t0))});
 const up=all.filter(x=>x.d>=t0).sort((a,b)=>a.d-b.d).slice(0,6);
 const html=up.map(x=>`<div class="box"><small>${x.d.toLocaleDateString('en-GB',{timeZone:'Asia/Jakarta',dateStyle:'medium'})}${x.timed?' · '+x.d.toLocaleTimeString('en-GB',{timeZone:'Asia/Jakarta',hour:'2-digit',minute:'2-digit'})+' WIB':''}</small><br><b>${fl(x.flag)} ${esc(x.name)}</b></div>`).join('');
 id('cal').innerHTML=html;id('agenda').innerHTML=up.map(x=>`<div class="ev"><b>${fl(x.flag)} ${esc(x.name)}</b><small>${x.d.toLocaleDateString('en-GB',{timeZone:'Asia/Jakarta',day:'2-digit',month:'short'})}${x.timed?' '+x.d.toLocaleTimeString('en-GB',{timeZone:'Asia/Jakarta',hour:'2-digit',minute:'2-digit'})+' WIB':''}</small></div>`).join('');
}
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


const G=@@GROUPS@@;
const EN={'Indeks':'Indices','Saham teknologi':'Tech stocks','Makro':'FX, rates, commodities','Kripto':'Crypto','Indeks dolar':'US Dollar Index','Yield US 10Y':'US 10Y yield','Emas':'Gold','Minyak Brent':'Brent crude'},tr=x=>EN[x]||x;
const NAMES={WALCL:'Fed balance sheet',RRPONTSY:'Reverse repo',WTREGEN:'Treasury cash',M2SL:'M2 growth, YoY',FEDFUNDS:'Fed funds rate',CPIAUCSL:'CPI, YoY',PCEPILFE:'Core PCE, YoY',UNRATE:'Unemployment',GDPC1:'Real GDP, YoY',RECPROUS:'Recession probability',T5YIE:'5Y breakeven',US02Y:'US 2Y yield',US10Y:'US 10Y yield',VIX:'VIX',DXY:'Broad dollar index',HG1:'Copper'};
let pick='all',range=63,asset='S&P 500',cls='All',sortK=3,desc=true;
const path=(a,w,h)=>{const lo=Math.min(...a),sp=Math.max(...a)-lo||1;return a.map((v,i)=>`${i?'L':'M'}${(i/(a.length-1||1)*w).toFixed(1)} ${(h-4-(v-lo)/sp*(h-8)).toFixed(1)}`).join('')};
const chg=(a,k)=>(a[a.length-1]/a[Math.max(0,a.length-1-k)]-1)*100;
const avg=a=>a.reduce((x,y)=>x+y,0)/a.length;
function rsi(a){let u=0,d=0;a.slice(-15).forEach((v,i,l)=>{if(i){const c=v-l[i-1];c>0?u+=c:d-=c}});return u+d?100*u/(u+d):50}
const spark=(a,c)=>`<svg class="sp" viewBox="0 0 100 30" preserveAspectRatio="none" style="color:${c<0?'#e5707a':'#4cc38a'}"><path d="${path(a,100,30)}"/></svg>`;
const KUAT={US02Y:3,DXY:3,CPIAUCSL:3,PCEPILFE:3,VIX:3,FEDFUNDS:2,US10Y:2,UNRATE:2,WALCL:2};
function score(a){
 if(pick!=='all'){const v=(C[pick]||{})[a];return v===undefined?null:Math.sign(v*FD[pick].dir)}
 const l=parts(a);
 return l.length>=3?l.reduce((t,z)=>t+z.c,0)/l.reduce((t,z)=>t+Math.abs(z.c),0):null;
}
const word=x=>x>=.7?'Strong up':x>=.3?'Lean up':x<=-.7?'Strong down':x<=-.3?'Lean down':'Unclear';
let why='BTC';
Object.values(C).forEach(r=>{if(r.ALT!==undefined)r.SOL=r.ALT});
SECTIONS[0].assets=[{id:'BTC'},{id:'ETH'},{id:'SOL'},{id:'ALT',sub:'Altcoins'}];
const ORDER={BTC:0,ETH:1,SOL:2,ALT:3,GOLD:0,SILVER:1,COPPER:2,OIL:3,EURUSD:0,USDJPY:1},rankOf=a=>ORDER[a]??99;
function parts(a){return Object.keys(FD).filter(k=>(pick==='all'||k===pick)&&C[k]&&C[k][a]!==undefined&&FD[k].dir&&C[k][a]).map(k=>({k,w:C[k][a],d:FD[k].dir,c:C[k][a]*FD[k].dir*(KUAT[k]||1)})).sort((x,y)=>y.c-x.c)}
function macro(){
 if(!Object.keys(FD).length){id('flow').innerHTML='<p>FRED data is unavailable. Check the Actions log.</p>';return}
 id('ind').innerHTML='<tr><th>Indicator</th><th>Latest</th><th>Previous</th><th>Change</th><th>Trend</th><th>As of</th></tr>'+[['all'],...Object.entries(FD)].map(([k,f])=>`<tr data-p="${k}" class="${k===pick?'sel':''}">`+(f?`<td>${NAMES[k]||k}</td><td>${n(f.v)}</td><td>${n(f.prev)}</td><td class="${f.dir>0?'up':f.dir<0?'down':''}">${f.dir>0?'▲':f.dir<0?'▼':'■'} ${n(f.v-f.prev)}</td><td>${spark(f.s,f.s[f.s.length-1]-f.s[0])}</td><td>${f.date}</td>`:'<td colspan="6"><b>All indicators combined</b></td>')+'</tr>').join('');
 const all=SECTIONS.flatMap(s=>s.assets).map(a=>({a:a.id,x:score(a.id)})).filter(o=>o.x!==null).sort((p,q)=>q.x-p.x);
 const tile=(k,v)=>`<div><small>${k}</small><b>${v}</b></div>`,vals=Object.values(FD);
 id('msum').innerHTML=tile('Indicators rising / falling',`<span class="up">${vals.filter(f=>f.dir>0).length}</span> / <span class="down">${vals.filter(f=>f.dir<0).length}</span>`)+tile('Assets leaning up',all.filter(o=>o.x>=.3).length)+tile('Assets leaning down',all.filter(o=>o.x<=-.3).length)+(all.length?tile('Strongest',`${all[0].a} <span class="up">${all[0].x.toFixed(2)}</span>`)+tile('Weakest',`${all.at(-1).a} <span class="down">${all.at(-1).x.toFixed(2)}</span>`):'');
 const chips=l=>l.slice(0,5).map(z=>`<span title="${NAMES[z.k]||z.k}: weight ${z.w}">${NAMES[z.k]||z.k} <b>${z.c>0?'+':''}${z.c}</b></span>`).join('')+(l.length>5?`<span>+${l.length-5} more</span>`:'')||'<span>None</span>';
 id('flow').innerHTML=SECTIONS.map(sec=>`<h3>${sec.label}</h3><div class="acards">`+sec.assets.map(a=>({a:a.id,x:score(a.id)})).filter(o=>o.x!==null).sort((p,q)=>rankOf(p.a)-rankOf(q.a)||q.x-p.x).map(o=>{const p=parts(o.a),u=p.filter(z=>z.c>0),d=p.filter(z=>z.c<0).reverse();
  return `<div class="ac ${o.x>=.3?'u':o.x<=-.3?'d':''}"><div class="achd"><span>${o.a}</span><strong>${o.x>0?'+':''}${o.x.toFixed(2)}</strong></div><small>${word(o.x)} · ${u.length} push up, ${d.length} push down${o.a==='SOL'?' · uses altcoin weights':''}</small><i><em style="flex:${u.length}"></em><u style="flex:${d.length}"></u></i><div class="whyl up"><label>Why up</label>${chips(u)}</div><div class="whyl down"><label>Why down</label>${chips(d)}</div></div>`}).join('')+'</div>').join('');
 id('rank').innerHTML=all.map((o,i)=>`<button class="rk" data-w="${o.a}" aria-pressed="${o.a===why}"><u>${i+1}</u><span>${o.a}</span><i><em class="${o.x<0?'neg':'pos'}" style="width:${Math.min(Math.abs(o.x),1)*50}%;animation-delay:${i*30}ms"></em></i><b class="${o.x>0?'up':o.x<0?'down':''}">${o.x>0?'+':''}${o.x.toFixed(2)}</b></button>`).join('');
 const p=parts(why),total=p.reduce((t,z)=>t+z.c,0);
 id('why').innerHTML=`<h3>Why ${why} scores ${score(why)===null?'n/a (fewer than 3 indicators)':score(why).toFixed(2)}</h3><small>Each moving indicator has a fixed weight from -2 to +2. Contribution = weight × direction × strength (3, 2 or 1). Score = ${total} ÷ ${p.reduce((t,z)=>t+Math.abs(z.c),0)} total points, from -1 to +1.</small>`+p.map(z=>`<div class="bias"><span title="${NAMES[z.k]||z.k}">${z.k}</span><div><i class="${z.c<0?'neg':'pos'}" style="width:${Math.abs(z.c)*8}%"></i></div><b class="${z.c<0?'down':'up'}">${z.c>0?'+':''}${z.c}</b></div><small class="why">${NAMES[z.k]||z.k} is ${z.d>0?'rising':'falling'}, weight ${z.w>0?'+':''}${z.w}</small>`).join('');
 $('[data-p]').forEach(r=>r.onclick=()=>{pick=r.dataset.p;macro()});
 $('[data-w]').forEach(b=>b.onclick=()=>{why=b.dataset.w;macro()});
 curve();
}
let lag=0;
function hover(svg,n,x0,x1,show){
 const cr=svg.querySelector('.cr');
 svg.onpointermove=e=>{const r=svg.getBoundingClientRect(),vx=(e.clientX-r.left)/r.width*svg.viewBox.baseVal.width,i=Math.max(0,Math.min(n-1,Math.round((vx-x0)/(x1-x0)*(n-1)))),x=x0+i/(n-1)*(x1-x0);cr.setAttribute('x1',x);cr.setAttribute('x2',x);show(i)};
}
function curve(){
 bm();
 if(CV.length<2){id('curve').textContent='Yield data is unavailable.';return}
 const all=CV.flatMap(r=>r.slice(1)),lo=Math.min(...all)-.2,hi=Math.max(...all)+.2,X=i=>70+i*(1310/(CV.length-1)),Y=v=>270-(v-lo)/(hi-lo)*250,d=c=>CV.map((r,i)=>`${i?'L':'M'}${X(i)} ${Y(r[c])}`).join('');
 const y=k=>(CV.find(r=>r[0]===k)||[])[1],sg=v=>(v>0?'+':'')+v.toFixed(0);
 const sp=[['10Y − 2Y','10Y','2Y'],['10Y − 3M','10Y','3M'],['30Y − 5Y','30Y','5Y']].filter(x=>y(x[1])!=null&&y(x[2])!=null).map(x=>[x[0],(y(x[1])-y(x[2]))*100]);
 id('curve').innerHTML=`<div class="tenors">${CV.map(r=>{const c=(r[1]-r[2])*100;return`<div style="--c:${c<0?'47,191,113':'240,97,109'};--o:${Math.min(Math.abs(c)/60,.35)+.06}"><small>${r[0]}</small><b>${r[1].toFixed(2)}<i>%</i></b><span>${sg(c)} bp 1M</span></div>`}).join('')}</div>
 <svg class="ln" id="cvs" viewBox="0 0 1400 310">${nice(lo,hi).map(v=>`<line class="gl" x1="60" x2="1390" y1="${Y(v)}" y2="${Y(v)}"/><text x="6" y="${Y(v)+4}">${v.toFixed(2)}%</text>`).join('')}<path d="${d(1)}L${X(CV.length-1)} 270L70 270Z" style="fill:#34d3991c;stroke:none"/><path d="${d(3)}" style="stroke:#6b7590;stroke-width:1.5;stroke-dasharray:3 5"/><path d="${d(2)}" style="stroke:#f5b94a;stroke-width:1.5;stroke-dasharray:8 5"/><path class="draw" pathLength="1" d="${d(1)}" style="stroke:#34d399;stroke-width:3.5"/>${CV.map((r,i)=>`<circle cx="${X(i)}" cy="${Y(r[1])}" r="6" style="fill:var(--card);stroke:#34d399;stroke-width:3"/><text x="${X(i)}" y="302" text-anchor="middle">${r[0]}</text>`).join('')}<line class="cr" y1="10" y2="270" x1="-9" x2="-9"/></svg>
 <p id="cvr"><b style="color:#34d399">━ Now</b> &nbsp; <b style="color:#f5b94a">┅ 1 month ago</b> &nbsp; ┈ 1 year ago</p>
 <div class="kpis">${sp.map(x=>`<div><small>${x[0]}</small><b class="${x[1]<0?'down':'up'}">${sg(x[1])} bp</b>${x[1]<0?'Inverted':x[1]<25?'Flat':'Upward sloping'}</div>`).join('')}</div>`;
 hover(id('cvs'),CV.length,70,1380,i=>id('cvr').innerHTML=`<b>${CV[i][0]}</b> · now ${CV[i][1].toFixed(2)}% · 1 month ago ${CV[i][2].toFixed(2)}% · 1 year ago ${CV[i][3].toFixed(2)}%`);
}
let bmy=0;
function bm(){
 if(!BM){id('bm').textContent='BTC and M2 data is unavailable.';return}
 const M=Object.fromEntries(BM.m2),full=Object.keys(BM.btc).sort().map(k=>({k,b:BM.btc[k],m:M[k]})).filter(x=>x.m);
 if(full.length<14){id('bm').textContent='Not enough overlapping data.';return}
 const gr=full.map((x,i)=>i<12?null:{b:(x.b/full[i-12].b-1)*100,m:(x.m/full[i-12].m-1)*100}),r=bmy?full.slice(-bmy*12):full,o=full.length-r.length,n0=r.length-1,X=i=>80+i/n0*1180;
 const panel=(vals,top,h,color,fmt,title)=>{const ok=vals.filter(v=>v!=null),lo=Math.min(...ok),sp=Math.max(...ok)-lo||1,Y=v=>top+h-(v-lo)/sp*h,first=vals.findIndex(v=>v!=null),d=vals.map((v,i)=>v==null?'':`${i===first?'M':'L'}${X(i).toFixed(1)} ${Y(v).toFixed(1)}`).join('');
  return `<text x="80" y="${top-10}" style="fill:${color};font-weight:700">${title}</text>${[0,.5,1].map(t=>`<line class="gl" x1="80" x2="1320" y1="${top+h-t*h}" y2="${top+h-t*h}"/><text x="6" y="${top+h-t*h+4}">${fmt(lo+t*sp)}</text>`).join('')}<path d="${d}L${X(n0)} ${top+h}L${X(Math.max(first,0))} ${top+h}Z" style="fill:${color};opacity:.12;stroke:none"/><path class="draw" pathLength="1" d="${d}" style="stroke:${color};stroke-width:2.5"/>`};
 const g=full.slice(12).map((x,i)=>[gr[i+12].b,gr[i+12].m]),a=avg(g.map(v=>v[0])),c=avg(g.map(v=>v[1])),corr=g.reduce((t,v)=>t+(v[0]-a)*(v[1]-c),0)/(Math.sqrt(g.reduce((t,v)=>t+(v[0]-a)**2,0)*g.reduce((t,v)=>t+(v[1]-c)**2,0))||1),last=full.at(-1),lg=gr.at(-1);
 id('bm').innerHTML=`<div class="kpis"><div><small>Bitcoin</small><b>$${n(last.b,0)}</b>${pc(lg.b)} year on year</div><div><small>US M2</small><b>$${last.m.toFixed(2)}T</b>${pc(lg.m)} year on year</div><div><small>Correlation of yearly growth</small><b>${corr.toFixed(2)}</b>${Math.abs(corr)<.3?'Weak link':corr>0?'Moves together':'Moves opposite'}</div></div>
 <div class="row">${[[3,'3Y'],[5,'5Y'],[0,'All']].map(([v,l])=>`<button data-y="${v}" aria-pressed="${v===bmy}">${l}</button>`).join('')}</div>
 <svg class="ln" id="bms" viewBox="0 0 1340 470">${(()=>{const B=r.map(x=>Math.log(x.b)),M2=r.map(x=>x.m),G2=r.map((x,i)=>gr[i+o]?.m??null),sc=(v,top,h)=>{const ok=v.filter(z=>z!=null),lo=Math.min(...ok),sp=Math.max(...ok)-lo||1;return{Y:z=>top+h-(z-lo)/sp*h,at:t=>lo+t*sp}},b=sc(B,35,300),m=sc(M2,35,300),ok=G2.filter(z=>z!=null),gm=Math.max(1,...ok.map(Math.abs)),d=(v,a)=>v.map((z,i)=>`${i?'L':'M'}${X(i).toFixed(1)} ${a.Y(z).toFixed(1)}`).join(''),bw=Math.max(1,1240/r.length-1.5);
  return `<text x="80" y="18" style="fill:#ff9f1c;font-weight:700">● Bitcoin, log scale (left)</text><text x="330" y="18" style="fill:#60a5fa;font-weight:700">● US M2 (right)</text>${[0,.25,.5,.75,1].map(t=>`<line class="gl" x1="80" x2="1260" y1="${335-t*300}" y2="${335-t*300}"/><text x="6" y="${339-t*300}" style="fill:#ff9f1c">$${big(Math.exp(b.at(t)))}</text><text x="1270" y="${339-t*300}" style="fill:#60a5fa">$${m.at(t).toFixed(1)}T</text>`).join('')}<path d="${d(M2,m)}L${X(n0)} 335L80 335Z" style="fill:#60a5fa1f;stroke:none"/><path d="${d(M2,m)}" style="stroke:#60a5fa;stroke-width:2.2"/><path class="draw" pathLength="1" d="${d(B,b)}" style="stroke:#ff9f1c;stroke-width:2.8"/><text x="80" y="368" style="font-weight:700">M2 growth, year on year</text><line class="zero" x1="80" x2="1260" y1="408" y2="408"/><text x="6" y="380">+${gm.toFixed(0)}%</text><text x="6" y="444">−${gm.toFixed(0)}%</text>${G2.map((z,i)=>z==null?'':`<rect x="${X(i)-bw/2}" y="${z>0?408-z/gm*32:408}" width="${bw}" height="${Math.abs(z)/gm*32}" style="fill:${z<0?'#f0616d':'#2ee6bd'}"/>`).join('')}`})()}${[0,.25,.5,.75,1].map(f=>`<text x="${80+f*1180}" y="464" text-anchor="middle">${r[Math.round(f*n0)].k}</text>`).join('')}<line class="cr" y1="28" y2="445" x1="-9" x2="-9"/></svg>
 <p id="bmr">Click or hover the chart to read one month. Correlation is not proof of cause.</p>`;
 $('[data-y]').forEach(b=>b.onclick=()=>{bmy=+b.dataset.y;bm()});
 hover(id('bms'),r.length,80,1260,i=>id('bmr').innerHTML=`<b>${r[i].k}</b> · BTC $${n(r[i].b,0)} · M2 $${r[i].m.toFixed(2)}T${gr[i+o]?` · M2 growth ${gr[i+o].m.toFixed(1)}%`:''}`);
 id('bms').onclick=id('bms').onpointermove;
}
function fredview(){
 const l=SECTIONS.flatMap(s=>s.assets).map(a=>({a:a.id,x:score(a.id)})).filter(o=>o.x!==null).sort((p,q)=>q.x-p.x);
 if(!l.length){id('fredview').innerHTML='<p>FRED data is unavailable.</p>';return}
 const groups={Liquidity:['WALCL','RRPONTSY','WTREGEN','M2SL'],'Rates and dollar':['FEDFUNDS','US02Y','US10Y','DXY'],Inflation:['CPIAUCSL','PCEPILFE','T5YIE'],'Growth and jobs':['GDPC1','UNRATE','RECPROUS','HG1'],Risk:['VIX']};
 const side=(t,a,c)=>`<div><h4 class="${c}">${t}</h4>${a.map(o=>`<div class="bias"><span>${o.a}</span><div><i class="${o.x<0?'neg':'pos'}" style="width:${Math.min(Math.abs(o.x),1)*50}%"></i></div><b class="${c}">${o.x.toFixed(2)}</b></div>`).join('')||'<small>None</small>'}</div>`;
 id('fredview').innerHTML=`<div class="fgrid">${Object.entries(groups).map(([g,ks])=>{const k=ks.filter(x=>FD[x]);return k.length?`<div class="fcard"><h4>${g}</h4>${k.map(x=>{const f=FD[x];return`<div class="frow"><span>${NAMES[x]||x}<small>${f.date}</small></span>${spark(f.s,f.s.at(-1)-f.s[0])}<span><b>${n(f.v)}</b><br><span class="${f.dir>0?'up':f.dir<0?'down':''}">${f.dir>0?'▲':f.dir<0?'▼':'■'} ${n(f.v-f.prev)}</span></span></div>`}).join('')}</div>`:''}).join('')}</div>
 <div class="fgrid">${side('Most supported assets',l.filter(o=>o.x>0).slice(0,6),'up')}${side('Most pressured assets',l.filter(o=>o.x<0).slice(-6).reverse(),'down')}</div><small>Green and red on indicators show direction only, not whether it is good or bad.</small>`;
}
const CMP=@@CMP@@,CC={'S&P 500':'#34d399',QQQ:'#c58cff',Gold:'#f5c542','Brent oil':'#ff8a65',BTC:'#ff9f1c',ETH:'#8ea2ff',HYPE:'#2ee6bd'},off={};
let cr=90;
function bigChart(){
 const keys=Object.keys(CMP);if(!keys.length){id('big').innerHTML='Comparison data is unavailable.';return}
 const base=CMP['S&P 500']||CMP[keys[0]],dates=Object.keys(base).sort().slice(-cr);
 const S=Object.fromEntries(keys.map(k=>{const ds=Object.keys(CMP[k]).sort();let j=0,last=null;return[k,dates.map(d=>{while(j<ds.length&&ds[j]<=d)last=CMP[k][ds[j++]];return last})]}).filter(x=>x[1][0]!=null));
 const P=Object.fromEntries(Object.entries(S).map(([k,v])=>[k,v.map(x=>(x/v[0]-1)*100)])),on=Object.keys(P).filter(k=>!off[k]);
 const all=on.flatMap(k=>P[k]).concat(0),lo=Math.min(...all),sp=Math.max(...all)-lo||1,X=i=>i/(dates.length-1||1)*1400,Y=v=>330-(v-lo)/sp*310;
 const ret=k=>S[k].slice(1).map((v,i)=>v/S[k][i]-1),cor=(a,b)=>{const x=ret(a),y=ret(b),mx=avg(x),my=avg(y);return x.reduce((t,v,i)=>t+(v-mx)*(y[i]-my),0)/(Math.sqrt(x.reduce((t,v)=>t+(v-mx)**2,0)*y.reduce((t,v)=>t+(v-my)**2,0))||1)};
 const names=Object.keys(S);
 id('big').innerHTML=`<div class="ct"><h3>One chart: stocks, commodities, crypto</h3><div class="row">${[[30,'1M'],[90,'3M'],[126,'6M'],[252,'1Y']].map(([v,l])=>`<button data-r="${v}" aria-pressed="${v===cr}">${l}</button>`).join('')}</div></div>
 <div class="row">${names.map(k=>`<button data-o="${k}" class="leg" style="--c:${CC[k]}" aria-pressed="${!off[k]}"><i></i>${k} ${pc(P[k].at(-1))}</button>`).join('')}</div>
 <svg id="bs" viewBox="0 0 1500 350">${nice(lo,lo+sp).map(v=>`<line class="${Math.abs(v)<1e-9?'zero':'gl'}" x1="0" x2="1400" y1="${Y(v)}" y2="${Y(v)}"/><text class="ax" x="1410" y="${Y(v)+4}">${+v.toFixed(1)}%</text>`).join('')}${on.map(k=>`<path class="draw" pathLength="1" style="stroke:${CC[k]};stroke-width:2.2" d="${P[k].map((v,i)=>`${i?'L':'M'}${X(i).toFixed(1)} ${Y(v).toFixed(1)}`).join('')}"/>`).join('')}<text class="ax" x="0" y="348">${dates[0]}</text><text class="ax" x="1400" y="348" text-anchor="end">${dates.at(-1)}</text><line id="cross" y1="10" y2="330" x1="-9" x2="-9"/></svg>
 <p id="val">Hover the chart to compare all assets on one day.</p>
 <h3>Correlation of daily returns</h3><div class="scroll"><table class="cor"><tr><th></th>${names.map(k=>`<th>${k}</th>`).join('')}</tr>${names.map(a=>`<tr><td><b>${a}</b></td>${names.map(b=>{const c=a===b?1:cor(a,b);return`<td style="background:rgba(${c<0?'240,97,109':'79,143,255'},${Math.abs(c)*.6})">${c.toFixed(2)}</td>`}).join('')}</tr>`).join('')}</table></div><small>+1 moves together, 0 unrelated, −1 moves opposite. Yahoo Finance and Hyperliquid · snapshot</small>`;
 $('[data-r]').forEach(b=>b.onclick=()=>{cr=+b.dataset.r;bigChart()});$('[data-o]').forEach(b=>b.onclick=()=>{off[b.dataset.o]=!off[b.dataset.o];bigChart()});
 id('bs').onpointermove=e=>{const r=id('bs').getBoundingClientRect(),i=Math.max(0,Math.min(dates.length-1,Math.round((e.clientX-r.left)/r.width*1500/1400*(dates.length-1))));id('cross').setAttribute('x1',X(i));id('cross').setAttribute('x2',X(i));id('val').innerHTML=`<b>${dates[i]}</b> `+on.map(k=>`<span style="color:${CC[k]};margin-left:.8rem">${k} ${P[k][i].toFixed(1)}%</span>`).join('')};
}
function screener(){
 const rows=Object.entries(G).flatMap(([g,l])=>l.filter(x=>SERIES[x]).map(x=>{const a=SERIES[x],lo=Math.min(...a),hi=Math.max(...a);return{g,x,v:[a[a.length-1],chg(a,1),chg(a,5),chg(a,21),chg(a,63),chg(a,252),(a[a.length-1]-lo)/(hi-lo||1)*100,rsi(a),(a.at(-1)/avg(a.slice(-50))-1)*100,(a.at(-1)/avg(a.slice(-200))-1)*100,Math.sqrt(avg(a.slice(-31).map((v,i,l)=>i?(v/l[i-1]-1)**2:0).slice(1))*252)*100],a}}));
 const top=[...rows].sort((p,q)=>q.v[1]-p.v[1]),upn=rows.filter(r=>r.v[1]>0).length,tile=(k,v,s)=>`<div><small>${k}</small><b>${v}</b><span>${s}</span></div>`;
 id('tiles').innerHTML=rows.length?tile('Advancers today',`${upn} / ${rows.length}`,'market breadth')+tile('Best today',tr(top[0].x),pc(top[0].v[1]))+tile('Worst today',tr(top[top.length-1].x),pc(top[top.length-1].v[1]))+tile('Above 50-day avg',`${rows.filter(r=>r.v[0]>avg(r.a.slice(-50))).length} / ${rows.length}`,'trend breadth'):'';
 id('cls').innerHTML=['All',...Object.keys(G)].map(g=>`<button data-g="${g}" aria-pressed="${g===cls}">${tr(g)}</button>`).join('');
 const list=rows.filter(r=>(cls==='All'||r.g===cls)&&tr(r.x).toLowerCase().includes(id('sq').value.toLowerCase())).sort((p,q)=>(p.v[sortK]-q.v[sortK])*(desc?-1:1));
 id('scr').innerHTML='<tr><th>Asset</th>'+['Last','1D','1W','1M','3M','1Y','52w range','RSI'].map((h,i)=>`<th data-s="${i}">${h}${i===sortK?(desc?' ↓':' ↑'):''}</th>`).join('')+'<th data-s="8">vs 50D</th><th data-s="9">vs 200D</th><th data-s="10">Volatility</th><th>Trend 3M</th></tr>'+list.map(r=>`<tr data-a="${r.x}"><td><b>${tr(r.x)}</b></td><td>${n(r.v[0])}</td>${r.v.slice(1,6).map(v=>`<td class="heatc" style="background:rgba(${v<0?'240,97,109':'47,191,113'},${Math.min(Math.abs(v)/15,.45)+.05})">${v>0?'+':''}${v.toFixed(1)}%</td>`).join('')}<td><span class="rng"><i style="left:${r.v[6]}%"></i></span></td><td>${r.v[7].toFixed(0)}</td><td>${pc(r.v[8])}</td><td>${pc(r.v[9])}</td><td>${r.v[10].toFixed(0)}%</td><td>${spark(r.a.slice(-63),chg(r.a,63))}</td></tr>`).join('');
 $('[data-g]').forEach(b=>b.onclick=()=>{cls=b.dataset.g;screener()});
 $('[data-s]').forEach(h=>h.onclick=()=>{desc=sortK===+h.dataset.s?!desc:true;sortK=+h.dataset.s;screener()});
 $('[data-a]').forEach(t=>t.onclick=()=>{asset=t.dataset.a;bigChart();id('big').scrollIntoView({behavior:'smooth'})});
}
const PRED=@@PRED@@,HL='https://api.hyperliquid.xyz/info';
const hl=b=>J(HL,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});
function split(items,x,y,w,h,out=[]){
 if(items.length<2){if(items[0])out.push([items[0],x,y,w,h]);return out}
 const tot=items.reduce((t,i)=>t+i.w,0);let k=0,a=0;while(k<items.length-1&&a+items[k].w/2<tot/2)a+=items[k++].w;
 if(!k)a=items[k++].w;const f=a/tot,L=items.slice(0,k),R=items.slice(k);
 if(w>h){split(L,x,y,w*f,h,out);split(R,x+w*f,y,w*(1-f),h,out)}else{split(L,x,y,w,h*f,out);split(R,x,y+h*f,w,h*(1-f),out)}
 return out;
}
const W=1600,H=850,box=(x,y,w,h)=>`left:${x/W*100}%;top:${y/H*100}%;width:${w/W*100}%;height:${h/H*100}%`;
function treemap(el,groups,color,label){
 const hh=Math.min(60,H*26/(id(el).clientHeight||600));
 groups.forEach(g=>{g.items.sort((a,b)=>b.w-a.w);g.w=g.items.reduce((t,i)=>t+i.w,0)});groups.sort((a,b)=>b.w-a.w);
 id(el).innerHTML=split(groups,0,0,W,H).map(([g,x,y,w,h])=>`<div class="gh" style="${box(x,y,w,hh)}">${esc(g.name)} <b>${g.note||''}</b></div>`+split(g.items,x,y+hh,w,Math.max(h-hh,1)).map(([i,a,b,c,d])=>`<div class="tl" title="${esc(i.tip)}" style="${box(a,b,c,d)};background:${color(i)};font-size:clamp(8px,${Math.min(c,d*2)/W*14}vw,30px)">${c>38&&d>22?label(i):''}</div>`).join('')).join('');
}
const heatc=v=>`hsl(${v<0?8:155} ${25+Math.min(Math.abs(v),6)*7}% ${36-Math.min(Math.abs(v),6)*1.5}%)`;
const THEME=[['Crypto majors','BTC ETH SOL XRP BNB HYPE'],['AI and cloud','PLTR CRWV NBIS ORCL MINIMAX ZHIPU ANTHROPIC OPENAI IREN'],['Semiconductors','NVDA AMD INTC TSM AVGO SOXL MRVL'],['Memory','MU SNDK SKHX SMSN DRAM WDC KIOXIA'],['Big tech','AAPL MSFT GOOGL AMZN META TSLA NFLX'],['Indices','SP500 XYZ100 JP225 KR200 NIFTY EWT'],['Metals','GOLD SILVER COPPER PLATINUM PALLADIUM'],['Energy','CL BRENTOIL NATGAS'],['FX','EUR JPY DXY']];
let mkts=[],tspan=1;
async function tape(){
 try{
  const res=await Promise.allSettled([hl({type:'metaAndAssetCtxs'}),hl({type:'metaAndAssetCtxs',dex:'xyz'})]);
  mkts=res.flatMap((r,d)=>!r.value?[]:r.value[0].universe.map((u,i)=>{const c=r.value[1][i],n2=u.name.replace('xyz:','');return{coin:u.name,n:n2,x:d,ch:(c.markPx/c.prevDayPx-1)*100,vol:+c.dayNtlVlm,oi:c.openInterest*c.markPx}})).filter(m=>(m.vol>1e6||(m.vol>0&&THEME.find(t=>t[0]==='Indices')[1].split(' ').includes(m.n)))&&isFinite(m.ch));
  if(!mkts.length)throw 0;
  const gs={};mkts.forEach(m=>{const g=(THEME.find(t=>t[1].split(' ').includes(m.n))||[m.x?'Other stocks':'Crypto alts'])[0];(gs[g]=gs[g]||[]).push({...m,w:Math.sqrt(m.vol),tip:`${m.n} ${m.ch.toFixed(2)}% | volume $${big(m.vol)}`})});
  const groups=Object.entries(gs).map(([name,items])=>{const v=items.reduce((t,i)=>t+i.ch*i.vol,0)/items.reduce((t,i)=>t+i.vol,0);return{name,items,v,note:(v>0?'+':'')+v.toFixed(2)+'%'}});
  const best=[...groups].sort((a,b)=>b.v-a.v),tile=(k,v)=>`<div><small>${k}</small><b>${v}</b></div>`,sum=k=>'$'+big(mkts.reduce((t,m)=>t+m[k],0));
  id('hs').innerHTML=tile('24h volume',sum('vol'))+tile('Open interest',sum('oi'))+tile('Advancing',mkts.filter(m=>m.ch>0).length+' / '+mkts.length)+tile('Strongest theme',best[0].name+' '+pc(best[0].v))+tile('Weakest theme',best.at(-1).name+' '+pc(best.at(-1).v));
  treemap('tm',groups,i=>heatc(i.ch),i=>`<b>${esc(i.n)}</b><small>${i.ch>0?'+':''}${i.ch.toFixed(2)}%</small>`);
  lines();
 }catch(e){id('tm').textContent='Hyperliquid is unavailable from this network.'}
}
const IDXY=@@IDXY@@;
const PAL=['#ff5d6c','#ffb020','#4ade80','#2ee6bd','#c58cff','#6ea8fe','#ff8fd0','#d4e157','#ff8a50','#9fa8ff','#b0bec5','#c9a27e'],CSV={};
const nice=(lo,hi)=>{const r=(hi-lo)/4||1,m=10**Math.floor(Math.log10(r)),st=[1,2,2.5,5,10].find(x=>x*m>=r)*m,o=[];for(let v=Math.ceil(lo/st)*st;v<=hi+st/100;v+=st)o.push(v);return o};
const sign=v=>(v>0?'+':'')+v.toFixed(2)+'%';
const when=t=>new Date(t).toLocaleString('en-GB',{timeZone:'Asia/Jakarta',day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'});
async function lines(){
 id('tr').innerHTML=[[1,'24 hours'],[7,'7 days']].map(([v,l])=>`<button data-t="${v}" aria-pressed="${v===tspan}">${l}</button>`).join('');
 $('[data-t]').forEach(b=>b.onclick=()=>{tspan=+b.dataset.t;lines()});
 const names=t=>THEME.find(x=>x[0]===t)[1].split(' ');
 const sets={Stocks:m=>m.x&&['AAPL','GOOGL','MSFT','NVDA','AMZN'].includes(m.n),Indices:m=>m.x&&names('Indices').includes(m.n),Commodities:m=>m.x&&[...names('Metals'),...names('Energy')].includes(m.n),Crypto:m=>!m.x};
 const end=Date.now(),span=tspan,t0=end-span*864e5;
 const panels=(await Promise.all(Object.entries(sets).map(async([title,f])=>{
  const list=mkts.filter(f).sort((a,b)=>b.vol-a.vol).slice(0,title==='Indices'?12:5);
  const res=await Promise.allSettled(list.map(m=>hl({type:'candleSnapshot',req:{coin:m.coin,interval:span>1?'1h':'15m',startTime:t0,endTime:end}})));
  return{title,l:res.map((r,i)=>r.value?.length>1?{...list[i],t:r.value.map(k=>k.t),v:r.value.map(k=>(k.c/r.value[0].o-1)*100)}:null).filter(Boolean)};
 })));
  if(span!==tspan)return;
  // Europa & VIX: % dibanding harga terakhir sebelum periode; datar kalau pasarnya tutup
  const snap=IDXY.map(s=>{const before=s.p.filter(q=>q[0]<t0),w=s.p.filter(q=>q[0]>=t0&&q[0]<=end),base=before.length?before.at(-1)[1]:w[0]?.[1];if(!base)return null;
   const pts=[[t0,base],...w,[end,(w.at(-1)||[0,base])[1]]];return{n:s.n,snap:1,t:pts.map(q=>q[0]),v:pts.map(q=>(q[1]/base-1)*100),closed:!w.length}}).filter(Boolean);
  const ip=panels.find(p=>p.title==='Indices');ip.l.push(...snap);
  panels.splice(0,panels.length,...panels.filter(p=>p.l.length));
 panels.forEach(p=>{
  const all=p.l.flatMap(m=>m.v).concat(0),pad=(Math.max(...all)-Math.min(...all))*.08||1;
  p.lo=Math.min(...all)-pad;p.hi=Math.max(...all)+pad;
  p.l.forEach((m,i)=>m.c=PAL[i]);p.rank=[...p.l].sort((a,b)=>b.v.at(-1)-a.v.at(-1));
  CSV[p.title]='time,coin,change_pct\n'+p.l.flatMap(m=>m.t.map((t,i)=>`${new Date(t).toISOString()},${m.n},${m.v[i].toFixed(3)}`)).join('\n');
 });
 const X=t=>Math.max(0,Math.min(1,(t-t0)/(end-t0)))*1120,Y=(p,v)=>300-(v-p.lo)/(p.hi-p.lo)*290;
 id('lines').innerHTML=panels.map((p,k)=>{
  let prev=-30;const lead=p.rank[0],d=m=>m.v.map((v,j)=>`${j?'L':'M'}${X(m.t[j]).toFixed(1)} ${Y(p,v).toFixed(1)}`).join('');
  return `<div class="box chart"><div class="ct"><div><h3>${p.title}</h3><small>${esc(lead.n)} ${pc(lead.v.at(-1))} leads · ${esc(p.rank.at(-1).n)} ${pc(p.rank.at(-1).v.at(-1))} lags</small></div><button data-x="${p.title}">Export CSV</button></div>
  <svg class="ln" data-c="${k}" viewBox="0 0 1240 330"><defs><linearGradient id="lg${k}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${lead.c}" stop-opacity=".25"/><stop offset="1" stop-color="${lead.c}" stop-opacity="0"/></linearGradient></defs>
  ${nice(p.lo,p.hi).map(v=>`<line class="${Math.abs(v)<1e-9?'zero':'gl'}" x1="0" x2="1120" y1="${Y(p,v)}" y2="${Y(p,v)}"/><text x="4" y="${Y(p,v)-4}">${+v.toFixed(2)}%</text>`).join('')}
  <path d="${d(lead)}L${X(lead.t.at(-1))} 300L${X(lead.t[0])} 300Z" style="fill:url(#lg${k});stroke:none"/>
  ${p.l.map(m=>`<path class="draw" pathLength="1" style="stroke:${m.c}" d="${d(m)}"/><circle cx="${X(m.t.at(-1))}" cy="${Y(p,m.v.at(-1))}" r="3.5" style="fill:${m.c}"/>`).join('')}
  ${p.rank.map((m,i)=>{prev=Math.min(Math.max(Y(p,m.v.at(-1)),prev+22),300-22*(p.rank.length-1-i));return`<rect x="1128" y="${prev-10}" width="110" height="20" rx="4" style="fill:${m.c};opacity:.16"/><text x="1134" y="${prev+4}" style="fill:${m.c};font-weight:600">${esc(m.n)} ${m.v.at(-1).toFixed(1)}%</text>`}).join('')}
  ${[0,.5,1].map(f=>`<text x="${f*1120}" y="322" text-anchor="${['start','middle','end'][f*2]}">${when(t0+f*(end-t0))}</text>`).join('')}<line class="cr" y1="0" y2="300" x1="-9" x2="-9"/></svg>
  <div class="legend" id="lv${k}">${p.rank.map(m=>`<span><i style="background:${m.c}"></i>${esc(m.n)} <small>${m.snap?'Yahoo, hourly'+(m.closed?' · closed':''):'$'+big(m.vol)}</small></span>`).join('')}</div></div>`}).join('');
 $('[data-x]').forEach(b=>b.onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([CSV[b.dataset.x]],{type:'text/csv'}));a.download=b.dataset.x+'.csv';a.click()});
 $('[data-c]').forEach(svg=>{if(!svg.dataset.c||svg.tagName!=='svg')return;const k=+svg.dataset.c,p=panels[k],legend=id('lv'+k).innerHTML;
  svg.onpointermove=e=>{const r=svg.getBoundingClientRect(),x=Math.max(0,Math.min(1120,(e.clientX-r.left)/r.width*1240)),t=t0+x/1120*(end-t0),cr=svg.querySelector('.cr');cr.setAttribute('x1',x);cr.setAttribute('x2',x);
   id('lv'+k).innerHTML=`<b>${when(t)}</b>`+p.rank.map(m=>{let i=m.t.findIndex(v=>v>t);i=i<0?m.v.length-1:Math.max(0,i-1);return`<span><i style="background:${m.c}"></i>${esc(m.n)} ${sign(m.v[i])}</span>`}).join('')};
  svg.onpointerleave=()=>{id('lv'+k).innerHTML=legend;svg.querySelector('.cr').setAttribute('x1',-9);svg.querySelector('.cr').setAttribute('x2',-9)};
 });
}
const BUCKET=[['Economics',/econom|fed|inflation|rate|financ|compan|business/i],['Politics',/politic|election|trump|government/i],['Crypto',/crypto|bitcoin|ethereum/i],['Sports',/sport|nfl|nba|soccer|football|tennis|f1/i],['Tech and science',/tech|science|\bai\b|space/i],['World',/world|geopolit|war|middle east|ukraine/i],['Culture',/entertain|culture|movie|music|award/i],['Climate',/climate|weather/i]];
let pcat='All';
function preds(){
 const data=PRED.map(m=>({...m,cat:(BUCKET.find(b=>b[1].test(m.cat))||BUCKET.find(b=>b[1].test(m.ev))||['Other'])[0]}));
 if(!data.length){id('pm').textContent='Prediction market data is unavailable in this update.';return}
 const cats=['All',...new Set(data.map(m=>m.cat))],l=data.filter(m=>pcat==='All'||m.cat===pcat),badge=m=>`<em class="src ${m.src[0]}">${m.src[0]}</em>`;
 const move=m=>`<span class="${m.d<0?'down':m.d>0?'up':''}">${m.d<0?'▼':m.d>0?'▲':'■'} ${Math.abs(m.d)}</span>`,hue=m=>`hsl(${m.p*1.35} 62% 40%)`,bar=m=>`<span class="pbar"><i style="width:${m.p}%;background:${hue(m)}"></i></span>`;
 const tile=(k,v)=>`<div><small>${k}</small><b>${v}</b></div>`;
 id('pstat').innerHTML=tile('Markets',l.length)+tile('24h volume','$'+big(l.reduce((t,m)=>t+m.vol,0)))+tile('Moving up',l.filter(m=>m.d>0).length)+tile('Moving down',l.filter(m=>m.d<0).length);
 id('ps').innerHTML=cats.map(c=>`<button data-q="${c}" aria-pressed="${c===pcat}">${c}</button>`).join('');
 const seen=new Set(),rank=m=>Math.abs(m.d)*Math.log(m.vol+m.oi+2);
 id('moves').innerHTML=[...l].sort((a,b)=>rank(b)-rank(a)).filter(m=>!seen.has(m.ev)&&seen.add(m.ev)).slice(0,8).map(m=>`<div class="box mv">${badge(m)}<small>${esc(m.ev)}</small><h3>${esc(m.name)}</h3><div><strong>${m.p}¢</strong> ${move(m)} <small>$${big(m.vol)} 24h</small></div>${bar(m)}</div>`).join('');
 const gs={};l.forEach(m=>(gs[m.cat]=gs[m.cat]||[]).push(m));
 id('pm').innerHTML=Object.entries(gs).map(([c,v])=>[c,v,v.reduce((t,m)=>t+m.vol,0)]).sort((a,b)=>b[2]-a[2]).map(([c,v,t])=>`<div class="box pcard"><div class="ct"><h3>${c}</h3><small>$${big(t)} 24h · ${v.length} markets</small></div>${v.sort((a,b)=>b.vol-a.vol).slice(0,pcat==='All'?6:30).map(m=>`<div class="prow">${badge(m)}<span><b>${esc(m.name)}</b><small>${esc(m.ev)}</small></span><strong>${m.p}%</strong>${move(m)}${bar(m)}</div>`).join('')}</div>`).join('');
 id('ptop').innerHTML='<tr><th>Market</th><th>Source</th><th>Price</th><th>Move</th><th>Probability</th><th>24h volume</th></tr>'+[...l].sort((a,b)=>b.vol-a.vol).slice(0,15).map(m=>`<tr><td><b>${esc(m.name)}</b><br><small>${esc(m.ev)}</small></td><td>${badge(m)}</td><td>${m.p}¢</td><td>${move(m)}</td><td>${bar(m)}</td><td>$${big(m.vol)}</td></tr>`).join('');
 $('[data-q]').forEach(b=>b.onclick=()=>{pcat=b.dataset.q;preds()});
}
const EXB=document.createElement('div');EXB.dataset.mk='ex';
const vh=$('[data-mk="scr"] h2').find(h=>h.textContent.startsWith('24h volume')),move=[document.querySelector('.lqsec')];
for(let e=vh;e;e=e.nextElementSibling)move.push(e);
document.querySelector('[data-mk="scr"]').after(EXB);EXB.append(...move.filter(Boolean));
EXB.insertAdjacentHTML('beforeend','<h2>DeFi activity</h2><div class="radar" id="exp"></div>');
let expOn=false;
let mk='tape';
function mtab(k){mk=k;$('[data-mk]').forEach(p=>p.hidden=p.dataset.mk!==k);$('[data-k]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.k===k))}
const AF='0xfefefefefefefefefefefefefefefefefefefefe';
let hbZ=null,hbOn,hbD=[],hbR=90,hbU='HYPE',hbS={},hbSeen=new Set();
function hbCount(el,to,f){const from=el._v||0,t0=performance.now();el._v=to;
 const step=t=>{const k=Math.min((t-t0)/1200,1);el.textContent=f(from+(to-from)*(1-Math.pow(1-k,3)));if(k<1)requestAnimationFrame(step)};requestAnimationFrame(step);setTimeout(()=>el.textContent=f(to),1300)}
async function hbLive(){
 try{
  if(!hbS.meta){const m=await hl({type:'spotMeta'}),t=m.tokens.find(x=>x.name==='HYPE');hbS.meta={id:t.tokenId,pairs:m.universe.filter(u=>u.tokens[0]===t.index).map(u=>u.name)}}
  const [bal,det,fills]=await Promise.all([hl({type:'spotClearinghouseState',user:AF}),hl({type:'tokenDetails',tokenId:hbS.meta.id}),hl({type:'userFills',user:AF,aggregateByTime:true})]);
  const burned=+(bal.balances.find(b=>b.coin==='HYPE')||{}).total,px=+(det.markPx||det.midPx);
  if(!burned||!px)throw 0;
  hbS.burned=burned;hbS.px=px;hbS.circ=+det.circulatingSupply;hbS.max=1e9;
  hbCount(id('hbtot'),burned,v=>Math.round(v).toLocaleString('en-US')+' HYPE');
  hbCount(id('hbusd'),burned*px,v=>'worth $'+big(v)+' at $'+n(px));
  const p=burned/1e9*100,c=hbS.circ/1e9*100;
  id('hbsup').innerHTML=`<div class="hb-bar"><i style="width:${p}%;background:#ff7a3d"></i><i style="width:${Math.min(c,100-p)}%;background:#2ee6bd"></i></div><div class="stats2"><span><b style="color:#ff7a3d">■</b> Burned ${big(burned)} (${p.toFixed(2)}% of 1B)</span><span><b style="color:#2ee6bd">■</b> Circulating ${big(hbS.circ)} (${c.toFixed(1)}%)</span><span>■ Rest ${big(Math.max(1e9-burned-hbS.circ,0))}</span></div>`;
  const buys=fills.filter(f=>f.side==='B'&&hbS.meta.pairs.includes(f.coin)).sort((a,b)=>b.time-a.time).slice(0,15);
  id('hbt').innerHTML=buys.length?'<tr><th>Time (WIB)</th><th>Price</th><th>HYPE</th><th>Value</th><th>Tx</th></tr>'+buys.map(f=>{const k=f.tid||f.time+f.sz,fresh=hbSeen.size&&!hbSeen.has(k);return `<tr class="${fresh?'hb-new':''}"><td>${new Date(f.time).toLocaleString('en-GB',{timeZone:'Asia/Jakarta',day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit',second:'2-digit'})}</td><td>$${n(f.px,3)}</td><td>${n(f.sz)}</td><td>$${n(f.px*f.sz,0)}</td><td>${f.hash&&!/^0x0+$/.test(f.hash)?ext('https://app.hyperliquid.xyz/explorer/tx/'+f.hash,f.hash.slice(0,8)+'…'):'–'}</td></tr>`}).join(''):'<tr><td>No recent buys returned.</td></tr>';
  buys.forEach(f=>hbSeen.add(f.tid||f.time+f.sz));
  hbStats();
 }catch(e){if(!hbS.burned)id('hbtot').textContent='Data unavailable, retrying…'}
}
async function hbHist(){
 try{
  const d=await J('https://api.llama.fi/summary/fees/hyperliquid?dataType=dailyHoldersRevenue');
  let c=[];try{c=await hl({type:'candleSnapshot',req:{coin:'@107',interval:'1d',startTime:Date.UTC(2024,10,1),endTime:Date.now()}})}catch(e){}
  const px={};c.forEach(k=>px[new Date(k.t).toISOString().slice(0,10)]=+k.c);
  const today=new Date().toISOString().slice(0,10);
  hbD=d.totalDataChart.map(([t,v])=>{const k=new Date(t*1000).toISOString().slice(0,10);return {k,usd:+v,px:px[k],hype:px[k]?v/px[k]:null}}).filter(x=>x.k<today);
  if(!hbD.length)throw 0;hbDraw();hbStats();
 }catch(e){id('hban').innerHTML='<li>Burn history is unavailable right now.</li>';id('hbch').textContent='';hbDone=0}
}
let hbDone;
const hbSum=(a,k)=>a.reduce((t,x)=>t+(x[k]||0),0);
function hbStats(){
 if(!hbD.length)return;
 const last=hbD[hbD.length-1],w=hbD.slice(-7),m=hbD.slice(-30),pm=hbD.slice(-60,-30),avg7=hbSum(w,'usd')/w.length,avg30=hbSum(m,'usd')/m.length;
 const yr=avg30*365,yrH=hbS.px?yr/hbS.px:0,ch=(a,b)=>b?(a/b-1)*100:0,prev=hbSum(pm,'usd');
 const kp=[['Last full day',usd(last.usd),last.hype?'≈ '+big(last.hype)+' HYPE':last.k],['7 days',usd(hbSum(w,'usd')),'≈ '+big(hbSum(w,'hype'))+' HYPE'],['30 days',usd(hbSum(m,'usd')),'≈ '+big(hbSum(m,'hype'))+' HYPE'],['1 year',usd(hbSum(hbD.slice(-365),'usd')),'≈ '+big(hbSum(hbD.slice(-365),'hype'))+' HYPE'],['Annual pace',usd(yr),'30-day average × 365']];
 id('hbk').innerHTML=kp.map((x,i)=>`<div class="hb-in" style="animation-delay:${i*80}ms"><small>${x[0]}</small><b>${x[1]}</b><small>${x[2]}</small></div>`).join('');
 const top=hbD.slice(-365).reduce((a,b)=>b.usd>a.usd?b:a),trend=ch(avg7,avg30),li=[];
 li.push(`<b>Momentum:</b> the 7-day average is ${usd(avg7)} a day, ${pc(trend)} against the 30-day average. Buybacks are ${trend>10?'speeding up':trend<-10?'slowing down':'holding steady'}.`);
 if(prev)li.push(`<b>Month on month:</b> the last 30 days are ${pc(ch(hbSum(m,'usd'),prev))} against the 30 days before.`);
 if(hbS.circ&&yrH)li.push(`<b>Pace:</b> at today's price, the current rate would buy about ${big(yrH)} HYPE a year, ${(yrH/hbS.circ*100).toFixed(2)}% of circulating supply. Another 1% of the 1B supply would take about ${Math.round(1e7/(yrH/365)).toLocaleString('en-US')} days.`);
 if(hbS.px&&hbS.burned)li.push(`<b>Price effect:</b> a lower HYPE price lets the same fees burn more tokens. This estimate ignores new unlocks and emissions, so it does not show whether net supply is shrinking.`);
 li.push(`<b>Biggest day (1 year):</b> ${top.k} with ${usd(top.usd)}.`);
 id('hban').innerHTML=li.map((x,i)=>`<li class="hb-in" style="animation-delay:${i*120}ms">${x}</li>`).join('');
}
function hbDraw(){
 id('hbr').innerHTML=[[30,'30D'],[90,'3M'],[180,'6M'],[365,'1Y'],[0,'All']].map(([v,t])=>`<button data-hr="${v}" aria-pressed="${v===hbR}">${t}</button>`).join('');
 id('hbu').innerHTML=['HYPE','USD'].map(v=>`<button data-hu="${v}" aria-pressed="${v===hbU}">${v}</button>`).join('');
 $('[data-hr]').forEach(b=>b.onclick=()=>{hbR=+b.dataset.hr;hbZ=null;hbDraw()});$('[data-hu]').forEach(b=>b.onclick=()=>{hbU=b.dataset.hu;hbDraw()});
 const k=hbU==='USD'?'usd':'hype',a=(hbR?hbD.slice(-hbR):hbD).filter(x=>x[k]!=null&&(!hbZ||x.k>=hbZ[0]&&x.k<=hbZ[1])),W=1000,H=280;
 if(!a.length){id('hbch').textContent='No price data for HYPE estimates. Switch to USD.';id('hbcum').textContent='';return}
 const mx=Math.max(...a.map(x=>x[k]))||1,bw=W/a.length,ps=a.map(x=>x.px).filter(Boolean),lo=Math.min(...ps),rg=Math.max(...ps)-lo||1;
 const line=a.map((x,i)=>x.px?`${(i+.5)*bw},${H-10-(x.px-lo)/rg*(H-30)}`:'').join(' ');
 const unit=v=>hbU==='USD'?'$'+big(v):big(v)+' HYPE';
 id('hbch').innerHTML=`<svg viewBox="0 0 ${W} ${H}" class="hb-svg">${a.map((x,i)=>`<rect class="hb-col" style="animation-delay:${i/a.length*600}ms" x="${i*bw+bw*.12}" y="${H-x[k]/mx*(H-20)}" width="${bw*.76}" height="${x[k]/mx*(H-20)}"></rect>`).join('')}${ps.length?`<polyline class="hb-px draw" pathLength="1" points="${line}"/>`:''}</svg><div class="stats2"><span><b style="color:#ff7a3d">■</b> Daily burn (peak ${unit(mx)})</span><span><b style="color:#2ee6bd">—</b> HYPE price</span><span>${a[0].k} → ${a[a.length-1].k}</span></div>`;
 let t=0;const cu=a.map(x=>t+=x[k]),pts=cu.map((v,i)=>`${(i+.5)*bw},${160-v/t*150}`).join(' ');
 id('hbcum').innerHTML=`<svg viewBox="0 0 ${W} 160" class="hb-svg"><polygon class="hb-area" points="${bw/2},160 ${pts} ${W-bw/2},160"/><polyline class="hb-cum draw" pathLength="1" points="${pts}"/></svg><div class="stats2"><span>Total in this window: ${unit(t)}</span></div>`;
 id('hbsub').innerHTML=`${a.length} days · hover for details, drag to zoom`+(hbZ?' · <button id="hbreset">Reset zoom</button>':'');
 if(hbZ)id('hbreset').onclick=()=>{hbZ=null;hbDraw()};
 const cols=[...id('hbch').querySelectorAll('.hb-col')];
 const tip=i=>{const x=a[i];return `<b>${x.k}</b><span>Burn ${x.hype!=null?'≈ '+big(x.hype)+' HYPE':'–'}</span><span>Value $${big(x.usd)}</span><span>Price ${x.px?'$'+n(x.px):'–'}</span><span>Running total ${unit(cu[i])}</span>`};
 const boxes=['hbch','hbcum'].map(c=>{const svg=id(c).querySelector('svg'),w=document.createElement('div');w.className='hb-wrap';svg.before(w);w.append(svg);w.insertAdjacentHTML('beforeend','<i class="hb-sel" hidden></i><i class="hb-x" hidden></i><i class="hb-pt" hidden></i><div class="hb-tip" hidden></div>');return w});
 let on,from=null;
 const at=(w,e)=>{const r=w.getBoundingClientRect();return Math.max(0,Math.min(a.length-1,Math.floor((e.clientX-r.left)/r.width*a.length)))};
 const hide=()=>{boxes.forEach(w=>[...w.children].slice(1).forEach(e=>e.hidden=true));if(on)on.classList.remove('on')};
 boxes.forEach((w,j)=>{const move=e=>{const i=at(w,e),f=(i+.5)/a.length;hide();on=cols[i];if(on)on.classList.add('on');
   boxes.forEach((b,m)=>{const [,sel,line,pt,box]=b.children,y=m?(160-cu[i]/t*150)/160:a[i].px?(H-10-(a[i].px-lo)/rg*(H-30))/H:null;
    line.hidden=false;line.style.left=f*100+'%';
    pt.hidden=y==null;if(y!=null){pt.style.left=f*100+'%';pt.style.top=y*100+'%'}
    if(from!=null){sel.hidden=false;sel.style.left=Math.min(from,i)/a.length*100+'%';sel.style.width=(Math.abs(i-from)+1)/a.length*100+'%'}
    if(m===j){box.hidden=false;box.innerHTML=tip(i);const px=f*b.clientWidth,q=box.offsetWidth;box.style.left=Math.max(0,px+12+q>b.clientWidth?px-q-12:px+12)+'px'}})};
  w.onpointermove=move;
  w.onpointerdown=e=>{from=at(w,e);w.setPointerCapture(e.pointerId);move(e)};
  w.onpointerup=e=>{const i=at(w,e),s=from;from=null;if(s!=null&&Math.abs(i-s)>2){hbZ=[a[Math.min(i,s)].k,a[Math.max(i,s)].k];hbDraw()}else move(e)};
  w.onpointercancel=()=>{from=null;hide()};
  w.onpointerleave=e=>{if(e.pointerType==='mouse'&&from==null)hide()}});
}
function burn(){
 if(!hbOn){hbOn=1;setInterval(()=>{if(mk==='burn'&&location.hash==='#market'&&!document.hidden)hbLive()},30000)}
 hbLive();if(!hbDone){hbDone=1;hbHist()}
}
$('[data-k]').forEach(b=>b.onclick=()=>{mtab(b.dataset.k);if(b.dataset.k==='burn')burn();if(b.dataset.k==='ex'){liqs();if(!expOn){expOn=true;panels(EXP,'exp','xp')}}});mtab(mk);preds();
const BM=@@BM@@,CV=@@CURVE@@,PL=@@PLACES@@,ETFV=@@ETF@@;
const load=u=>new Promise((ok,no)=>{const s=document.createElement('script');s.src=u;s.onload=ok;s.onerror=no;document.head.append(s)});
async function world(){
 try{
  await load('https://cdn.jsdelivr.net/npm/d3@7.9.0/dist/d3.min.js');await load('https://cdn.jsdelivr.net/npm/topojson-client@3.1.0/dist/topojson-client.min.js');
  const t=await J('https://cdn.jsdelivr.net/npm/world-atlas@2.0.2/countries-110m.json'),f=topojson.feature(t,t.objects.countries).features.filter(x=>x.properties.name!=='Antarctica');
  const pr=d3.geoNaturalEarth1().fitSize([960,480],{type:'FeatureCollection',features:f}),path=d3.geoPath(pr),max=Math.max(1,...Object.values(PL).map(p=>p.n));
  const center={'United States of America':[-98,39],France:[2,47],Russia:[60,58]};
  id('world').innerHTML=`<svg class="wm" viewBox="0 0 960 480"><path class="sea" d="${path({type:'Sphere'})}"/><path class="grat" d="${path(d3.geoGraticule10())}"/>${f.map(x=>`<path style="fill:${PL[x.properties.name]?`rgba(46,230,189,${.25+Math.sqrt(PL[x.properties.name].n/max)*.65})`:'#172238'}" d="${path(x)}"/>`).join('')}${f.filter(x=>PL[x.properties.name]).map(x=>{const n2=x.properties.name,[a,b]=pr(center[n2]||d3.geoCentroid(x)),r=5+Math.sqrt(PL[n2].n/max)*16;return`<g data-l="${n2}"><circle class="pulse" cx="${a}" cy="${b}" r="${r}"/><circle cx="${a}" cy="${b}" r="${r}"/><text x="${a}" y="${b+4}">${PL[n2].n}</text><title>${n2}</title></g>`}).join('')}</svg>`;
  setTimeout(()=>{id('world').insertAdjacentHTML?.('beforeend',`<div class="rank"><small>Most mentioned</small>${Object.keys(PL).sort((a,b)=>PL[b].n-PL[a].n).slice(0,8).map(k=>`<button data-l="${esc(k)}"><span>${esc(k)}</span><i style="width:${Math.sqrt(PL[k].n/max)*100}%"></i><b>${PL[k].n}</b></button>`).join('')}</div>`);$('[data-l]').forEach(g=>g.onclick=()=>pick(g.dataset.l))});
  const pick=k=>{id('place').innerHTML=`<h3>${esc(k)}</h3>`+PL[k].l.map(h=>`<article><a href="${esc(h[1])}" target="_blank" rel="noopener">${esc(h[0])}</a><br><small>${esc(h[2])}</small></article>`).join('')};
  $('[data-l]').forEach(g=>g.onclick=()=>pick(g.dataset.l));
  const top=Object.keys(PL).sort((a,b)=>PL[b].n-PL[a].n)[0];if(top)pick(top);
 }catch(e){id('world').textContent='The map could not be loaded.'}
}
async function sentiment(){
 const names=Object.keys(ETFV).filter(k=>ETFV[k].length>20);
 if(names.length){const days=Math.min(...names.map(k=>ETFV[k].length)),tot=[...Array(days)].map((_,i)=>names.reduce((t,k)=>t+ETFV[k].at(i-days),0)),mx=Math.max(...tot);
  id('etf').innerHTML=`<h3>Spot Bitcoin ETF trading value</h3><strong>$${big(tot.at(-1))}</strong> <small>latest session, ${names.length} funds</small><div class="cols30">${tot.map(v=>`<i style="height:${v/mx*100}%" title="$${big(v)}"></i>`).join('')}</div><small>Turnover over ${days} sessions from Yahoo Finance. This is trading activity, not net inflows.</small>`}
 else id('etf').textContent='ETF data is unavailable.';
 try{const d=(await J('https://api.alternative.me/fng/?limit=30')).data,v=+d[0].value;
  id('fng').innerHTML=`<h3>Crypto Fear and Greed</h3><strong>${v}</strong> <b>${esc(d[0].value_classification)}</b><div class="fg"><i style="left:${v}%"></i></div><small>Yesterday ${d[1].value} · last week ${d[7].value} · last month ${d.at(-1).value}</small><div class="cols30">${d.slice().reverse().map(x=>`<i style="height:${x.value}%;background:hsl(${x.value*1.2} 65% 45%)" title="${x.value}"></i>`).join('')}</div>`}
 catch(e){id('fng').textContent='Fear and Greed is unavailable.'}
}
const area=(a,l)=>`<h3>${l}</h3><strong class="bigv">$${big(a.at(-1))}</strong> ${pc((a.at(-1)/a.at(-31)-1)*100)} <small>30 days</small><svg class="ln" viewBox="0 0 600 120"><path style="stroke:var(--a)" d="${path(a.slice(-180),600,120)}"/></svg>`;
async function chain(){
 J('https://stablecoins.llama.fi/stablecoincharts/all').then(d=>id('stable').innerHTML=area(d.map(x=>+x.totalCirculatingUSD.peggedUSD),'Stablecoin supply')+'').catch(()=>id('stable').textContent='Stablecoin data is unavailable.');
 J('https://api.llama.fi/v2/historicalChainTvl').then(d=>id('tvl').innerHTML=area(d.map(x=>x.tvl),'DeFi total value locked')+'').catch(()=>id('tvl').textContent='TVL data is unavailable.');
 const t=(k,v,s)=>`<div><small>${k}</small><b>${v}</b><span>${s}</span></div>`;
 const [g,f,h]=await Promise.allSettled([J('https://api.coingecko.com/api/v3/global'),J('https://mempool.space/api/v1/fees/recommended'),J('https://mempool.space/api/v1/mining/hashrate/1m')]);
 const c=g.value?.data;
 id('chain').innerHTML=(c?t('Crypto market cap','$'+big(c.total_market_cap.usd),pc(c.market_cap_change_percentage_24h_usd))+t('BTC dominance',c.market_cap_percentage.btc.toFixed(1)+'%','CoinGecko'):'')+(f.value?t('Bitcoin fee',f.value.fastestFee+' sat/vB','mempool.space'):'')+(h.value?t('Hashrate',(h.value.currentHashrate/1e18).toFixed(0)+' EH/s','mempool.space'):'');
}
world();sentiment();chain();
const HI=[
 [ // 04-11
 "Wake yo ass up, the bag don't sleep","Good mornin' fam, coffee first, charts second","Ayo rise and grind, no cap","Yo yo, sun's up, portfolio up? We'll see","Mornin' gang, secure the bag today","What's good, early bird? Big W energy","Rise and shine, the candles been movin'","GM my dawg, you eatin' today or what","Sheesh, up this early? Respect","Wake up, the opps already checkin' charts","New day, same hustle. Let's get it","Yawnin' on the timeline? Get yo coffee, homie","Top of the mornin', stay blessed, stay liquid","Aight boss, clock in"],
 [ // 11-15
 "Yo, eat somethin', you lookin' hungry","What's poppin'? Lunch first, leverage later","Ayy, midday check: we cookin' or we cooked?","Sup fam, grab a plate then grab the news","No cap, skippin' lunch is crazy","Wassup gang, how them bags lookin'","Hold up, hydrate before you ape in","Big dawg, take five and eat","It's giving lunch break, on God","Yo chef, what's cookin' in the market","Real ones eat first, trade second","Aye, touch some grass real quick","Halfway there, keep that same energy","Lowkey hungry, highkey bullish on lunch"],
 [ // 15-19
 "Evenin' fam, how the bags holdin' up?","What it do, baby? Golden hour check","Yo, you still here? You locked in fr","Ayo, long day, we outside or we chartin'?","Sup gang, green day or we don't talk about it","Deadass, take a breather, you earned it","Aight, wrap it up, secure them profits","Clockin' out? Peep the news first","My guy, the market did what it did","W or L, we still family","Vibe check: you good, homie?","Run it back tomorrow, today was light work","Sunset szn, keep it pushin'","Yerr, evening update just dropped"],
 [ // 19-04
 "Go to sleep, fam, the chart gon' be there","Bruh, it's late. Who you fightin', the candles?","Night owl gang, we up","Ayo, put the phone down after this one","You wildin' still up, no cap","Late night scroll? Aight, make it quick","Shawty, the market ain't textin' back, go to bed","Deadass, sleep is bullish","Yo, 3AM decisions hit different, don't do it","Insomnia crew, what's good","Last check then we out, on God","Moon's up, hopin' yo bags are too","Rest up, big dawg, we grind tomorrow","Sheesh, the grind don't stop, but you should"]
];
const hello=()=>{const now=new Date(),h=+new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Jakarta',hour:'2-digit',hourCycle:'h23'}).format(now);
 const slot=h>=4&&h<11?0:h>=11&&h<15?1:h>=15&&h<19?2:3;
 id('hi').textContent=HI[slot][Math.floor((now.getTime()+252e5)/36e5)%HI[slot].length];
 id('clock').textContent=now.toLocaleTimeString('en-GB',{timeZone:'Asia/Jakarta'})+' WIB'};
hello();setInterval(hello,1000);
for(const [q,t] of [['.dash .lead','Publisher RSS feeds'],['.dash section:nth-child(2)','Polymarket · snapshot'],['.dash section:last-child','Official release calendars'],['.stories','Publisher RSS feeds'],['.mapwrap','Publisher headlines · Natural Earth'],['.run','Publisher RSS feeds'],['#msum','FRED · snapshot'],['#flow','FRED · MacroBoard weights'],['#why','FRED · MacroBoard weights'],['#curve','FRED · US Treasury · snapshot'],['#bm','FRED M2SL · Yahoo Finance'],['#ind','FRED · snapshot'],['#fredview','FRED · snapshot'],['#fng','alternative.me · live'],['#etf','Yahoo Finance · snapshot'],['#chain','CoinGecko · mempool.space · live'],['#stable','DefiLlama · live'],['#tvl','DefiLlama · live'],['#cal','Official release calendars'],['.gauge','Yahoo Finance · snapshot']]){const el=document.querySelector(q);if(el)(q==='#ind'?el.parentElement:el).dataset.src=t}
document.querySelectorAll('[data-page="outlook"] .box').forEach(b=>{if(!b.dataset.src&&!b.querySelector('[data-src]')&&!b.id)b.dataset.src='Yahoo Finance · FRED · publisher feeds'});
for(const [q,t,live] of [['#hs','Hyperliquid',1],['#tm','Hyperliquid',1],['#lines','Hyperliquid',1],['#cex','Binance · OKX · Bybit · Coinbase',1],['#hl','Hyperliquid',1],['#dex','DexScreener',1],['#moves','Kalshi · Polymarket'],['#pm','Kalshi · Polymarket'],['#ptop','Kalshi · Polymarket'],['#tiles','Yahoo Finance'],['#big','Yahoo Finance'],['#scr','Yahoo Finance']]){const el=document.querySelector(q),box=el&&(['#cex','#hl','#dex','#ptop','#scr'].includes(q)?el.parentElement:el);if(box){box.dataset.src=(live?'LIVE · ':'SNAPSHOT · ')+t;if(live)box.dataset.live=1}}
if('IntersectionObserver' in window){const io=new IntersectionObserver(l=>l.forEach(e=>{if(e.isIntersecting){e.target.classList.add('in');io.unobserve(e.target)}}),{threshold:.05});$('.box,.ch').forEach(x=>{x.classList.add('rv');io.observe(x)})}
function mctab(k){$('[data-mc]').forEach(p=>p.hidden=p.dataset.mc!==k);$('[data-j]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.j===k))}
$('[data-j]').forEach(b=>b.onclick=()=>mctab(b.dataset.j));mctab('bias');
const ext=(u,t)=>`<a href="${esc(u)}" target="_blank" rel="noopener">${esc(t)}</a>`,usd=x=>'$'+big(x),chip=x=>x==null?'':pc(x);
const day=k=>new Date(Date.now()-k*864e5).toISOString().slice(0,10);
const llama=kind=>J(`https://api.llama.fi/overview/${kind}?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true`).then(d=>table(['Protocol','24h','Change'],d.protocols.filter(p=>p.total24h&&!(kind==='dexs'&&/kalshi|polymarket/i.test(p.name))).sort((a,b)=>b.total24h-a.total24h).slice(0,10).map(p=>[esc(p.name),usd(p.total24h),chip(p.change_1d)])));
const MKT=[
 ['Trending coins','CoinGecko',()=>J('https://api.coingecko.com/api/v3/search/trending').then(d=>table(['Coin','Rank','24h'],d.coins.slice(0,10).map(({item:i})=>[esc(i.name+' ('+i.symbol+')'),i.market_cap_rank||'-',chip(i.data?.price_change_percentage_24h?.usd)])))],
 ['Bitcoin implied volatility','Deribit DVOL',()=>J(`https://www.deribit.com/api/v2/public/get_volatility_index_data?currency=BTC&resolution=43200&start_timestamp=${Date.now()-2592e6}&end_timestamp=${Date.now()}`).then(d=>{const v=d.result.data.map(x=>x[4]);return`<strong class="bigv">${v.at(-1).toFixed(1)}</strong> ${pc((v.at(-1)/v[0]-1)*100)} <small>30 days</small><svg class="ln" viewBox="0 0 600 130"><path style="stroke:var(--a)" d="${path(v,600,130)}"/></svg><small>Higher means options traders expect bigger swings.</small>`})],
 ['Top DEXs by volume','DefiLlama',()=>llama('dexs')],
 ['Protocols earning the most fees','DefiLlama',()=>llama('fees')],
 ['Largest chains by value locked','DefiLlama',()=>J('https://api.llama.fi/v2/chains').then(d=>table(['Chain','TVL'],d.sort((a,b)=>b.tvl-a.tvl).slice(0,10).map(c=>[esc(c.name),usd(c.tvl)])))],
 ['Currencies per US dollar','Frankfurter · ECB rates',()=>J(`https://api.frankfurter.dev/v1/${day(10)}..?base=USD&symbols=IDR,EUR,JPY,GBP,CNY,SGD,AUD,CHF`).then(d=>{const k=Object.keys(d.rates).sort(),a=d.rates[k[0]],b=d.rates[k.at(-1)];return table(['Currency','Rate','vs USD, week'],Object.keys(b).map(c=>[c,n(b[c],4),pc((a[c]/b[c]-1)*100)]))})]
];
const isDefi=r=>/DEXs|fees|chains/i.test(r[0]),EXP=MKT.filter(isDefi);for(let i=MKT.length-1;i>=0;i--)if(isDefi(MKT[i]))MKT.splice(i,1);
let orP;
const openrouter=()=>orP||(orP=J('https://openrouter.ai/api/v1/models').then(d=>d.data.map(m=>({id:m.id,name:m.name,t:m.created,ctx:m.context_length,iq:m.benchmarks?.artificial_analysis?.intelligence_index,code:m.benchmarks?.artificial_analysis?.coding_index,i:+m.pricing?.prompt*1e6,o:+m.pricing?.completion*1e6})).filter(m=>m.i>=0&&m.o>=0)).catch(e=>{orP=null;throw e}));
const orLink=m=>ext('https://openrouter.ai/'+m.id,m.name),money=x=>x?'$'+n(x,x<1?3:2):'free';
const STATUS=[['OpenAI','https://status.openai.com'],['Claude','https://status.claude.com']];
const ARX=@@ARXIV@@;
const TOPIC=[['Agents',/\bagent/i],['Reasoning',/reasoning|chain.of.thought/i],['Multimodal',/multimodal|vision.language|\bvlm/i],['Image and video generation',/diffusion|video generation|image generation/i],['Reinforcement learning',/reinforcement learning|\brl\b/i],['Retrieval (RAG)',/retrieval|\brag\b/i],['Efficiency',/efficien|quantiz|prun|distill|latency/i],['Safety and alignment',/safety|alignment|jailbreak|adversarial|hallucinat/i],['Robotics',/robot|embodied/i],['Code',/code generation|coding|program synthesis|software engineering/i],['Benchmarks',/benchmark|evaluat/i]];
const has=(p,re)=>re.test(p.t+' '+p.s);
let axc='All',axt='',axn=10;
function paperList(){
 const tp=TOPIC.find(t=>t[0]===axt),all=ARX.filter(p=>(axc==='All'||p.c===axc)&&(!tp||has(p,tp[1])));
 return `<div class="row">${['All','cs.CL','cs.LG','cs.CV','cs.AI'].map(c=>`<button data-axc="${c}" aria-pressed="${c===axc}">${c}</button>`).join('')}</div>`+(tp?`<p class="axf">Topic: <b>${esc(axt)}</b> <button data-axt="">Clear</button></p>`:'')+
  (all.slice(0,axn).map(p=>`<details class="ax1"><summary><b>${esc(p.t)}</b><small>${esc(p.c)} · ${esc(p.d)} · ${esc(p.a)}</small></summary><p>${esc(p.s)}</p>${ext(p.u,'Read on arXiv →')}</details>`).join('')||'<small>No papers match.</small>')+
  (all.length>axn?`<button data-axm="1">Show more (${all.length-axn})</button>`:'');
}
function topicList(){
 if(!ARX.length)throw 0;
 const rows=TOPIC.map(([t,re])=>({t,c:ARX.filter(p=>has(p,re)).length})).sort((a,b)=>b.c-a.c),mx=rows[0].c||1,cats={};
 ARX.forEach(p=>cats[p.c]=(cats[p.c]||0)+1);
 return `<small>Share of the ${ARX.length} newest papers that mention each topic. Tap one to filter the list.</small>`+rows.map((r,i)=>`<button class="axb" data-axt="${r.t}" aria-pressed="${r.t===axt}"><span>${r.t}</span><i><em style="width:${r.c/mx*100}%;animation-delay:${i*60}ms"></em></i><b>${Math.round(r.c/ARX.length*100)}%</b></button>`).join('')+
  `<p class="axs"><b>Hottest:</b> ${rows[0].t} (${rows[0].c} papers), then ${rows[1].t} (${rows[1].c}).</p><p class="axs">${Object.entries(cats).sort((a,b)=>b[1]-a[1]).slice(0,5).map(([c,v])=>`<span class="axc">${esc(c)} ${v}</span>`).join('')}</p>`;
}
function axDraw(){
 RADAR.forEach((r,i)=>{if(r[3]&&id('rd'+i)&&ARX.length)id('rd'+i).innerHTML=r[3]()});
}
document.addEventListener('click',e=>{const b=e.target.closest('[data-axc],[data-axt],[data-axm]');if(!b)return;
 if(b.dataset.axm)axn+=10;else{axn=10;if(b.dataset.axc)axc=b.dataset.axc;else axt=b.dataset.axt===axt?'':b.dataset.axt}axDraw()});
// susun kotak ke kolom terpendek, kotak terakhir tiap kolom diregangkan: tidak ada ruang kosong
let mzT,mzBoxes;
function masonry(){
 const g=id('radar');if(!g||!g.offsetWidth)return;
 mzBoxes=mzBoxes||[...g.querySelectorAll(':scope>.box')];
 const n=Math.min(3,Math.max(1,Math.floor(g.offsetWidth/340))),h=mzBoxes.map(b=>{b.style.flex='none';return b.offsetHeight}),cols=Array.from({length:n},()=>({h:0,l:[]}));
 mzBoxes.map((b,i)=>i).sort((a,b)=>h[b]-h[a]).forEach(i=>{const c=cols.reduce((a,b)=>b.h<a.h?b:a);c.h+=h[i]+14;c.l.push(i)});
 const open=g.querySelectorAll('details[open]').length;
 g.classList.add('mz');g.style.setProperty('--n',n);
 g.replaceChildren(...cols.map(c=>{const d=document.createElement('div');d.className='mzc';d.append(...c.l.sort((a,b)=>a-b).map(i=>mzBoxes[i]));d.lastElementChild.style.flex='1 0 auto';return d}));
}
function mzWatch(){
 const later=()=>{clearTimeout(mzT);mzT=setTimeout(()=>{if(!id('radar').querySelector('details[open]'))masonry()},400)};
 new MutationObserver(l=>{if(l.some(m=>m.target.id&&m.target.id.startsWith('rd')))later()}).observe(id('radar'),{childList:true,subtree:true});
 addEventListener('resize',later);later();
}
const RADAR=[
 ['New AI papers','arXiv · snapshot',async()=>{if(!ARX.length)throw 0;return paperList()},paperList],
 ['What researchers are working on','arXiv · analysis',async()=>topicList(),topicList],
 ['AI service status','Official status pages',()=>Promise.allSettled(STATUS.map(x=>J(x[1]+'/api/v2/status.json'))).then(r=>STATUS.map((x,i)=>{const v=r[i].value?.status,c=!v?'var(--dim)':v.indicator==='none'?'#2fbf71':v.indicator==='minor'?'#d9a520':'#f0616d';return `<div class="st"><i style="background:${c};box-shadow:0 0 8px ${c}"></i>${ext(x[1],x[0])}<span>${v?esc(v.description):'Could not check'}</span></div>`}).join(''))],
 ['Newest AI models','OpenRouter',()=>openrouter().then(l=>table(['Model','Context','In / 1M','Out / 1M'],[...l].sort((a,b)=>b.t-a.t).slice(0,10).map(m=>[orLink(m),big(m.ctx),money(m.i),money(m.o)])))],
 ['Free models to try','OpenRouter',()=>openrouter().then(l=>table(['Model','Context'],l.filter(m=>!m.i&&!m.o).sort((a,b)=>b.t-a.t).slice(0,10).map(m=>[orLink(m),big(m.ctx)])))],
 ['AI toolkits developers install','npm · weekly downloads',()=>Promise.allSettled(['openai','@anthropic-ai/sdk','@google/genai','ai','langchain','@modelcontextprotocol/sdk','ollama'].map(p=>J('https://api.npmjs.org/downloads/point/last-week/'+p))).then(r=>table(['Package','Downloads, 7d'],r.filter(x=>x.value).map(x=>x.value).sort((a,b)=>b.downloads-a.downloads).map(x=>[ext('https://www.npmjs.com/package/'+x.package,x.package),big(x.downloads)])))],
 ['Fresh AI launches','Hacker News · Show HN',()=>J(`https://hn.algolia.com/api/v1/search_by_date?tags=show_hn&query=AI&numericFilters=points>5&hitsPerPage=8`).then(d=>'<ol>'+d.hits.map(h=>`<li>${ext(h.url||'https://news.ycombinator.com/item?id='+h.objectID,h.title)}<br><small>${h.points} points · ${h.num_comments} comments</small></li>`).join('')+'</ol>')],
 ['AI on Hacker News','Hacker News · Algolia',()=>J('https://hn.algolia.com/api/v1/search?tags=front_page&query=AI&hitsPerPage=10').then(d=>'<ol>'+d.hits.map(h=>`<li>${ext(h.url||'https://news.ycombinator.com/item?id='+h.objectID,h.title)}<br><small>${h.points} points · ${h.num_comments} comments</small></li>`).join('')+'</ol>')],
 ['Trending AI models','Hugging Face',()=>J('https://huggingface.co/api/models?sort=trendingScore&limit=10').then(d=>table(['Model','Likes','Downloads'],d.map(m=>[ext('https://huggingface.co/'+m.id,m.id.split('/').pop()),big(m.likes),big(m.downloads||0)])))],
 ['New AI projects this month','GitHub',()=>J(`https://api.github.com/search/repositories?q=topic:ai+created:>${day(30)}&sort=stars&per_page=10`).then(d=>'<ol>'+d.items.map(r=>`<li>${ext(r.html_url,r.full_name)} <small>★ ${big(r.stargazers_count)}</small><br><small>${esc((r.description||'').slice(0,90))}</small></li>`).join('')+'</ol>')],
 ['Papers people are reading','Hugging Face',()=>J('https://huggingface.co/api/daily_papers?limit=8').then(d=>'<ol>'+d.map(p=>`<li>${ext('https://huggingface.co/papers/'+p.paper.id,p.paper.title)}<br><small>▲ ${p.paper.upvotes||0}</small></li>`).join('')+'</ol>')],
 ['Trending AI apps','Hugging Face Spaces',()=>J('https://huggingface.co/api/spaces?sort=trendingScore&limit=10').then(d=>table(['App','Likes'],d.map(m=>[ext('https://huggingface.co/spaces/'+m.id,m.id.split('/').pop()),big(m.likes)])))],
 ['Trending datasets','Hugging Face',()=>J('https://huggingface.co/api/datasets?sort=trendingScore&limit=10').then(d=>table(['Dataset','Likes'],d.map(m=>[ext('https://huggingface.co/datasets/'+m.id,m.id.split('/').pop()),big(m.likes)])))]
];
function panels(list,el,p){id(el).innerHTML=list.map((r,i)=>`<div class="box fade" style="animation-delay:${i*90}ms" data-src="${r[1]}${r[3]?'':' · live'}"><h3>${r[0]}</h3><div id="${p}${i}"><span class="skel"></span><span class="skel"></span><span class="skel"></span></div></div>`).join('');
 list.forEach((r,i)=>r[2]().then(h=>id(p+i).innerHTML=h).catch(()=>id(p+i).textContent='This source is unavailable right now.'))}
let mktOn=false,radarOn=false;
id('spin').onclick=async()=>{id('spot').textContent='Scanning…';try{const d=await J('https://huggingface.co/api/models?sort=trendingScore&limit=50'),m=d[Math.floor(Math.random()*d.length)];id('spot').innerHTML=`<div class="box fade">${ext('https://huggingface.co/'+m.id,m.id)}<br><small>${esc(m.pipeline_tag||'model')} · ♥ ${big(m.likes)} · ${big(m.downloads||0)} downloads</small></div>`}catch(e){id('spot').textContent='Could not reach Hugging Face.'}};
$('[data-tf]').forEach(b=>b.onclick=()=>{const f=b.dataset.tf;$('.tc').forEach(c=>c.hidden=!!f&&!c.dataset.f.split('|').includes(f));if(!b.closest('#tfbar'))id('tfbar').scrollIntoView({behavior:'smooth'})});
let ptb='iq';
function perf(){
 openrouter().then(all=>{
  const l=all.filter(m=>m.iq>0&&!m.id.includes(':')&&!m.id.startsWith('~')).map(m=>({...m,p:(3*m.i+m.o)/4,lab:m.id.split('/')[0]}));
  if(!l.length){id('psub').textContent='';id('prank').textContent='Benchmark scores are unavailable right now.';return}
  const top=[...l].sort((a,b)=>b.iq-a.iq),best=top[0],val=m=>m.iq/m.p,strong=l.filter(m=>m.p>0&&m.iq>=best.iq*.6).sort((a,b)=>val(b)-val(a)),near=l.filter(m=>m.p>0&&m.iq>=best.iq*.9).sort((a,b)=>a.p-b.p)[0],coding=l.filter(m=>m.code>0);
  const price=m=>m.p?'$'+n(m.p,2):'free',short=m=>m.name.replace(/^[^:]+: /,'');
  id('psub').textContent=`${l.length} models with an Intelligence Index score. Price is a 3:1 input/output blend per 1M tokens.`;
  const k=(a,b,c)=>`<div><small>${a}</small><b>${b}</b><span>${c}</span></div>`;
  id('pkpi').innerHTML=k('Smartest',esc(short(best)),`score ${n(best.iq,1)} · ${price(best)}`)+(strong[0]?k('Best value',esc(short(strong[0])),`score ${n(strong[0].iq,1)} · ${price(strong[0])}`):'')+(near?k('Cheapest near the top',esc(short(near)),`score ${n(near.iq,1)} · ${price(near)}`):'');
  const tabs=[['iq','Intelligence'],['val','Value']].concat(coding.length>4?[['code','Coding']]:[]);
  const draw=()=>{
   const list=(ptb==='val'?strong:ptb==='code'?[...coding].sort((a,b)=>b.code-a.code):top).slice(0,15),f=m=>ptb==='val'?val(m):ptb==='code'?m.code:m.iq,mx=Math.max(...list.map(f))||1;
   id('ptab').innerHTML=tabs.map(([v,t])=>`<button data-pt="${v}" aria-pressed="${v===ptb}">${t}</button>`).join('');
   $('[data-pt]').forEach(b=>b.onclick=()=>{ptb=b.dataset.pt;draw()});
   id('prank').innerHTML=list.map((m,i)=>`<a class="prk" href="https://openrouter.ai/${esc(m.id)}" target="_blank" rel="noopener" data-m="${esc(m.id)}" style="animation-delay:${i*45}ms"><u>${i+1}</u><span>${esc(short(m))}<small>${esc(m.lab)} · ${price(m)}</small></span><i><em style="width:${f(m)/mx*100}%;animation-delay:${i*45}ms"></em></i><b>${n(f(m),ptb==='val'&&f(m)<100?1:0)}</b></a>`).join('')+(ptb==='val'?'<small>Value = score per blended dollar, only for models scoring at least 60% of the leader.</small>':'');
   $('[data-m]').forEach(a=>{a.onpointerenter=()=>show(a.dataset.m);a.onpointerleave=()=>show()});
  };
  const paid=l.filter(m=>m.p>0),lx=m=>Math.log10(m.p),x0=Math.min(...paid.map(lx)),x1=Math.max(...paid.map(lx)),y0=Math.min(...paid.map(m=>m.iq)),y1=Math.max(...paid.map(m=>m.iq));
  const X=m=>40+(lx(m)-x0)/(x1-x0||1)*540,Y=m=>330-(m.iq-y0)/(y1-y0||1)*310;
  id('pplot').innerHTML=`<svg class="ln pplot" viewBox="0 0 600 370">${nice(y0,y1).map(v=>`<line class="gl" x1="40" x2="590" y1="${Y({iq:v})}" y2="${Y({iq:v})}"/><text x="4" y="${Y({iq:v})+4}">${v}</text>`).join('')}${[.1,1,10,100].filter(v=>Math.log10(v)>=x0&&Math.log10(v)<=x1).map(v=>`<text x="${X({p:v})}" y="350" text-anchor="middle">$${v}</text>`).join('')}<text x="590" y="366" text-anchor="end">price per 1M tokens (log) →</text>${paid.map(m=>`<circle data-d="${esc(m.id)}" cx="${X(m)}" cy="${Y(m)}" r="5"/>`).join('')}</svg><div class="ptip">Hover or tap a dot or a ranking row.</div>`;
  const dots=[...id('pplot').querySelectorAll('circle')];
  function show(mid){dots.forEach(d=>{d.classList.toggle('on',d.dataset.d===mid);d.setAttribute('r',d.dataset.d===mid?9:5)});const m=l.find(x=>x.id===mid);id('pplot').lastChild.innerHTML=m?`<b>${esc(m.name)}</b> · score ${n(m.iq,1)} · in ${money(m.i)} · out ${money(m.o)} · ${big(m.ctx)} context`:'Hover or tap a dot or a ranking row.'}
  dots.forEach(d=>{d.onpointerenter=d.onclick=()=>show(d.dataset.d)});
  const labs=[...new Set(top.slice(0,10).map(m=>m.lab))],open=top.find(m=>/^(deepseek|qwen|meta-llama|mistralai|z-ai|moonshotai|minimax|xiaomi)$/.test(m.lab)),li=[];
  if(top[1])li.push(`<b>Lead:</b> ${esc(short(best))} is ${n(best.iq-top[1].iq,1)} points ahead of ${esc(short(top[1]))}.`);
  li.push(`<b>Top 10:</b> ${labs.length} labs; ${labs.map(x=>`${esc(x)} ${top.slice(0,10).filter(m=>m.lab===x).length}`).join(', ')}.`);
  if(near&&best.p&&near.id!==best.id)li.push(`<b>Save money:</b> ${esc(short(near))} reaches ${n(near.iq/best.iq*100,0)}% of the leader's score at ${n(near.p/best.p*100,0)}% of its price.`);
  if(open)li.push(`<b>Best from open-model labs:</b> ${esc(short(open))}, score ${n(open.iq,1)}.`);
  id('pan').innerHTML=li.map(x=>`<li>${x}</li>`).join('');
  draw();
 }).catch(()=>{id('psub').textContent='';id('pkpi').innerHTML='';id('prank').textContent='Benchmark scores are unavailable right now.'});
}
function radar(){if(!radarOn){radarOn=true;panels(RADAR,'radar','rd');perf();mzWatch()}}
let lqOn=false;
function vmap(el,l){
 l=l.filter(x=>x.w>0&&!/kalshi|polymarket/i.test(x.n)).map(x=>({...x,n:x.n.replace(/ \(?Futures\)?$/i,'')})).sort((a,b)=>b.w-a.w).slice(0,14);if(!l.length){id(el).textContent='Volume data is unavailable.';return}
 id(el).innerHTML=split(l,0,0,W,H).map(([i,x,y,w,h],k)=>`<div class="tl lq fade" title="${esc(i.n)} $${big(i.w)}" style="${box(x,y,w,h)};animation-delay:${k*50}ms;background:hsl(${150+k*5} 62% ${42-k}%);font-size:clamp(9px,${Math.min(w/(i.n.length*.66),h*.24)/W*100}cqw,28px)"><b>${esc(i.n)}</b><small>$${big(i.w)}</small></div>`).join('');
}
const LIQ=@@LIQ@@;let lqh=24,lqby=0;
function liqs(){
 if(!LIQ||!LIQ.rows.length){id('lqm').innerHTML='<p style="padding:1rem">Liquidation data is not set up or unavailable. Add the COINALYZE_API_KEY secret, then run the workflow.</p>';return}
 id('lqw').innerHTML=[1,4,12,24].map(h=>`<button data-lh="${h}" aria-pressed="${h===lqh}">${h}h</button>`).join('');
 id('lqv').innerHTML=['Exchange','Coin'].map((t,i)=>`<button data-lb="${i}" aria-pressed="${i===lqby}">${t}</button>`).join('');
 const g={};let L=0,S=0;LIQ.rows.filter(r=>r[2]>=LIQ.at-lqh*3600-3599).forEach(r=>{const k=r[lqby],o=g[k]=g[k]||{n:k,w:0,s:0};o.w+=r[3]+r[4];o.s+=r[4];L+=r[3];S+=r[4]});
 const l=Object.values(g).filter(x=>x.w>0).sort((a,b)=>b.w-a.w);
 const el=id('lqm'),EW=el.clientWidth||1200,EH=el.clientHeight||600,clr=p=>p>=.5?'#f23645':'#a81d31',side=p=>`${p>=.5?'Short':'Long'} ${(Math.max(p,1-p)*100).toFixed(1)}%`;
 el.innerHTML=split(l.map(x=>({...x,v:x.w,w:Math.pow(x.w,.42)})),0,0,W,H).map(([i,x,y,w,h])=>{const p=i.s/i.v,pw=w/W*EW,ph=h/H*EH,f=Math.max(11,Math.min(pw/(Math.max(i.n.length,5)*.72),ph/4.6,38));
  return`<div class="tl lqt fade" title="${esc(i.n)} $${big(i.v)} · ${side(p)}" style="${box(x,y,w,h)};background:${clr(p)};font-size:${f}px"><b>${esc(i.n)}</b>${ph>f*3?`<span>$${big(i.v)}</span>`:''}${ph>f*4.2?`<small>${side(p)}</small>`:''}</div>`}).join('');
 const top=l.length?l[0].w:1;
 id('lql').innerHTML=l.map((x,n)=>{const p=x.s/x.w;return`<div class="lqrow"><u>${n+1}</u><b>${esc(x.n)}</b><i style="--w:${Math.max(x.w/top*100,2)}%"><em style="width:${(1-p)*100}%"></em><s style="width:${p*100}%"></s></i><strong>$${big(x.w)}</strong><span class="${p>=.5?'down':'up'}">${side(p)}</span></div>`}).join('');
 const k=(a,b)=>`<div><small>${a}</small><b>${b}</b></div>`;
 id('lqk').innerHTML=k('Total','$'+big(L+S))+k('Longs liquidated',`<span class="down">$${big(L)}</span>`)+k('Shorts liquidated',`<span class="up">$${big(S)}</span>`);
 id('lqs').innerHTML=`Snapshot ${new Date(LIQ.at*1000).toLocaleTimeString('en-GB',{timeZone:'Asia/Jakarta',hour:'2-digit',minute:'2-digit'})} WIB · 10 major coins · No data from source: ${(LIQ.nodata||[]).join(', ')||'none'} · Bright red: shorts dominate, dark red: longs dominate · Data by <a href="https://coinalyze.net" target="_blank" rel="noopener">Coinalyze</a>`;
 $('[data-lh]').forEach(b=>b.onclick=()=>{lqh=+b.dataset.lh;liqs()});$('[data-lb]').forEach(b=>b.onclick=()=>{lqby=+b.dataset.lb;liqs()});
}
const VOL=@@VOL@@;
async function volumes(){
 vmap('vs',VOL.vs);vmap('vd',VOL.vd);if(VOL.vp.length)vmap('vp',VOL.vp);else id('vp').textContent='Perp DEX data is unavailable in this update.';
 const [d,h]=await Promise.allSettled([J('https://api.llama.fi/overview/dexs?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true'),hl({type:'metaAndAssetCtxs'})]);
 const l=(d.value?.protocols||[]).map(p=>({n:p.name,w:p.total24h}));vmap('vx',l);
}

const rnd=k=>{const x=Math.sin(k*99.7)*1e4;return x-Math.floor(x)};
const ART={
 candles:()=>[...Array(26)].map((_,i)=>{const h=20+rnd(i)*50,y=20+rnd(i+7)*40,c=rnd(i+3)>.45?'#2fbf71':'#f0616d';return`<g style="animation-delay:${i*80}ms" class="bob"><line x1="${i*15+8}" x2="${i*15+8}" y1="${y-10}" y2="${y+h+10}" stroke="${c}"/><rect x="${i*15+3}" y="${y}" width="10" height="${h}" rx="2" fill="${c}"/></g>`}).join(''),
 waves:()=>[0,1,2].map(k=>`<path class="wave" style="animation-duration:${6+k*3}s" stroke="${['#34d399','#2ee6bd','#c58cff'][k]}" d="M-400 ${60+k*12}${' q50 -40 100 0 t100 0'.repeat(5)}"/>`).join(''),
 orbit:()=>`<g transform="translate(200 65)"><circle r="34" fill="#34d39922" stroke="#34d399"/>${[0,60,120].map((r,i)=>`<g transform="rotate(${r})"><ellipse rx="34" ry="13" stroke="#34d39966"/><ellipse rx="${75+i*25}" ry="${22+i*9}" stroke="#ffffff22"/><circle r="4" fill="${['#ffb020','#f0616d','#2ee6bd'][i]}"><animateMotion dur="${5+i*2}s" repeatCount="indefinite" path="M${75+i*25} 0A${75+i*25} ${22+i*9} 0 1 1 ${-75-i*25} 0A${75+i*25} ${22+i*9} 0 1 1 ${75+i*25} 0"/></circle></g>`).join('')}</g>`,
 towers:()=>[...Array(20)].map((_,i)=>`<rect class="grow2" style="animation-delay:${i*90}ms" x="${i*20+4}" y="${120-20-rnd(i)*85}" width="13" height="${20+rnd(i)*85}" rx="3" fill="hsl(${140+i*3} 65% 50%)"/>`).join('')};
for(const [p,art,t,sub] of [['market','candles','Markets','Live tape, screener and predictions'],['macro','waves','Macro','Where the data pushes each asset'],['outlook','orbit','Outlook','The whole board in one view'],['trump','towers','Trump tracker','Posts, orders and tension'],['risk','orbit','World risk','Conflict, sanctions, diplomacy and energy'],['pe','towers','Private equity','Deals, funds, credit and exits']]){
 const pg=document.querySelector(`[data-page="${p}"]`);if(!pg)continue;const h=pg.querySelector('h2');if(h&&h.textContent.toLowerCase().startsWith(t.split(' ')[0].toLowerCase()))h.remove();
 pg.insertAdjacentHTML('afterbegin',`<div class="ban"><div><h2>${t}</h2><p>${sub}</p></div><svg viewBox="0 0 400 130" preserveAspectRatio="xMaxYMid slice" fill="none">${ART[art]()}</svg></div>`)}
function visuals(){
 const m=Object.entries(SERIES).map(([k,a])=>[k,chg(a,21)]),sec=(G['US sectors']||[]).map(k=>[k,chg(SERIES[k]||[1,1],21)]).sort((a,b)=>b[1]-a[1]),mx=Math.max(1,...sec.map(x=>Math.abs(x[1])));
 id('secbars').innerHTML=sec.map(([k,v],i)=>`<div class="bias"><span>${k}</span><div><i class="${v<0?'neg':'pos'}" style="width:${Math.abs(v)/mx*50}%;animation-delay:${i*60}ms"></i></div><b class="${v<0?'down':'up'}">${v.toFixed(1)}%</b></div>`).join('')||'<small>No sector data.</small>';
 id('momo').innerHTML='<div class="momo">'+m.sort((a,b)=>b[1]-a[1]).map(([k,v],i)=>`<i class="fade" title="${esc(tr(k))} ${v.toFixed(1)}%" style="animation-delay:${i*8}ms;background:hsl(${v<0?355:150} 55% ${24+Math.min(Math.abs(v),15)*1.6}%)">${esc(tr(k))}<b>${v>0?'+':''}${v.toFixed(0)}%</b></i>`).join('')+'</div>';
}
visuals();
new MutationObserver(()=>$('.radar table:not([data-b])').forEach(t=>{t.dataset.b=1;const num=x=>parseFloat(x.replace(/[$,]/g,''))*({K:1e3,M:1e6,B:1e9,T:1e12}[x.slice(-1)]||1),cells=[...t.querySelectorAll('tr')].slice(1).map(r=>r.children[1]).filter(Boolean),v=cells.map(c=>num(c.textContent)),mx=Math.max(...v.filter(isFinite));
 cells.forEach((c,i)=>{if(isFinite(v[i])&&mx>0&&/[KMBT]$|^\d/.test(c.textContent)){c.style.background=`linear-gradient(90deg,transparent ${100-v[i]/mx*100}%,#34d39933 0)`}})})).observe(document.body,{childList:true,subtree:true});
function pulseStrip(){
 const t=(k,v,sub,go)=>`<button data-go="${go}"><small>${k}</small><b>${v}</b><span>${sub}</span></button>`,out=[];
 if(LIQ&&LIQ.rows.length){const L=LIQ.rows.reduce((a,r)=>a+r[3],0),S=LIQ.rows.reduce((a,r)=>a+r[4],0);out.push(t('Liquidations, 24h','$'+big(L+S),`${S>L?'Shorts':'Longs'} hit hardest · 10 coins`,'ex'))}
 const mv=Object.entries(SERIES).filter(x=>x[0]!=='VIX'&&x[1].length>1).map(([k,a])=>[k,chg(a,1)]).sort((a,b)=>b[1]-a[1]);
 if(mv.length){for(const [l,m] of [['Top gainer',mv[0]],['Top loser',mv.at(-1)]])out.push(t(l,esc(tr(m[0])),pc(m[1])+' last session','scr'))}
 id('pulse').innerHTML=out.join('');
 $('[data-go]').forEach(b=>b.onclick=()=>{location.hash='market';document.querySelector(`[data-k="${b.dataset.go}"]`).click();scrollTo(0,0)});
}
pulseStrip();
function orderOutlook(){
 const main=document.querySelector('[data-page="outlook"]'),more=document.querySelector('[data-page="outlook"].more');if(!main)return;
 const all=[...document.querySelectorAll('[data-page="outlook"] .box')],by=t=>all.find(b=>(b.querySelector('h3')?.textContent||'').startsWith(t)),q=x=>document.querySelector('[data-page="outlook"] '+x),el=id;
 const secs=[['The verdict','Where the market stands now',[q('.gauge'),by('Asset class view')]],
  ['Why','Scorecard, macro data and FRED',[by('Regime scorecard'),by('US sector'),by('Liquidity and macro')]],
  ['Momentum and sentiment','What is moving and how people feel',[by('Momentum map'),el('fng'),el('etf')]],
  ['News','What is driving the headlines',[by('Dominant news'),by('News tone')]],
  ['What could change','Triggers to watch',[by('What turns it risk-on'),by('What turns it risk-off'),el('cal')]],
  ['Crypto and currencies','On-chain structure and FX',[el('chain'),el('stable'),el('tvl'),el('mkt')]]];
 const wrap=document.createElement('div');
 secs.forEach(([t,sub,items],i)=>{const l=items.filter(Boolean);if(!l.length)return;wrap.insertAdjacentHTML('beforeend',`<section class="osec"><div class="ohd"><i>${i+1}</i><div><h2>${t}</h2><small>${sub}</small></div></div><div class="ofl"></div></section>`);wrap.lastElementChild.lastElementChild.append(...l)});
 const keep=[main.querySelector('.ban'),wrap,...[...main.children].filter(c=>c.tagName==='SMALL')].filter(Boolean);
 main.replaceChildren(...keep);main.classList.add('ol');if(more)more.remove();
}
orderOutlook();
function show(){
 const v=['market','macro','outlook','radar','trump','risk','pe'].includes(location.hash.slice(1))?location.hash.slice(1):'today';
 $('[data-page]').forEach(p=>p.hidden=p.dataset.page!==v);
 $('[data-v]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.v===v));
 if(v==='radar')radar();
 if(v==='market'&&!lqOn){lqOn=true;liqs();volumes()}
 if(v==='outlook'&&!mktOn){mktOn=true;panels(MKT,'mkt','mk')}
 if(done[v])return;done[v]=1;
 if(v==='market'){tape();setInterval(()=>{if(mk==='tape'&&location.hash==='#market')tape()},120000);cex();dex();setInterval(()=>{if(!id('cex').closest('[data-page]').hidden){cex();dex()}},60000)}
 
}
let lim=20;
function filter(){
 const k=id('q').value.toLowerCase();
 $('[data-cat]').forEach(s=>{let n=0;s.querySelectorAll('article').forEach(x=>{x.hidden=!x.textContent.toLowerCase().includes(k);if(!x.hidden&&++n>(cat?lim*4:lim))x.hidden=true});s.hidden=!n||(cat&&s.dataset.cat!==cat)});
 $('button[data-c]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.c===cat));
}
$('[data-v]').forEach(b=>b.onclick=()=>{location.hash=b.dataset.v;scrollTo(0,0)});
$('button[data-c]').forEach(b=>b.onclick=()=>{cat=b.dataset.c;lim=20;filter()});
id('more').onclick=()=>{lim+=60;filter()};
id('q').oninput=filter;
id('theme').onclick=()=>{try{localStorage.setItem('light',get()==='1'?'0':'1')}catch(e){}location.reload()};
const BFCH=@@BFCH@@,BFC=['#2ee6bd','#e7b45a','#a78bfa','#f08aa0'];
function bfDraw(fig){
 const ch=BFCH[fig.dataset.c],W=360,H=170,L=40,R=8,T=8,B=20,all=ch.series.flatMap(s=>s.pts);if(!all.length)return;
 const xs=all.map(p=>+new Date(p[0])),x0=Math.min(...xs),x1=Math.max(...xs);let y0=Math.min(...all.map(p=>p[1])),y1=Math.max(...all.map(p=>p[1]));
 if(ch.zero){y0=Math.min(y0,0);y1=Math.max(y1,0)}const pd=(y1-y0)*.08||1;y0-=pd;y1+=pd;
 const X=t=>L+(t-x0)/(x1-x0||1)*(W-L-R),Y=v=>H-B-(v-y0)/(y1-y0)*(H-T-B),f=v=>Math.abs(v)>=1e4?(v/1e3).toFixed(0)+'k':Math.abs(v)>=100?v.toFixed(0):Math.abs(v)>=10?v.toFixed(1):v.toFixed(2);
 const day=t=>new Date(t).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'2-digit'});
 let g=nice(y0,y1).map(v=>`<line class="${Math.abs(v)<1e-9?'zero':'gl'}" x1="${L}" x2="${W-R}" y1="${Y(v)}" y2="${Y(v)}"/><text x="${L-6}" y="${Y(v)+4}" text-anchor="end">${f(v)}</text>`).join('');
 g+=[0,.5,1].map(k=>`<text x="${X(x0+(x1-x0)*k)}" y="${H-6}" text-anchor="${['start','middle','end'][k*2]}">${day(x0+(x1-x0)*k)}</text>`).join('');
 g+=ch.series.map((s,i)=>`<path style="stroke:${BFC[i]}" d="${s.pts.map((p,j)=>(j?'L':'M')+X(+new Date(p[0])).toFixed(1)+' '+Y(p[1]).toFixed(1)).join('')}"/>`).join('');
 fig.querySelector('.leg').innerHTML=ch.series.map((s,i)=>s.pts.length?`<span><i style="background:${BFC[i]}"></i>${s.name} <b>${f(s.pts.at(-1)[1])}</b></span>`:'').join('');
 const box=fig.querySelector('.pl');box.innerHTML=`<svg class="ln" viewBox="0 0 ${W} ${H}">${g}<line class="cr" y1="${T}" y2="${H-B}" x1="-9" x2="-9"/></svg><div class="tip" hidden></div>`;
 const svg=box.firstChild,cr=svg.querySelector('.cr'),tip=box.lastChild;
 svg.onpointermove=e=>{const r=svg.getBoundingClientRect(),px=Math.max(L,Math.min(W-R,(e.clientX-r.left)/r.width*W)),t=x0+(px-L)/(W-L-R)*(x1-x0);
  cr.setAttribute('x1',px);cr.setAttribute('x2',px);tip.hidden=false;tip.style.left=Math.min(px/W*100,62)+'%';
  tip.innerHTML=`<b>${day(t)}</b>`+ch.series.map((s,i)=>{let b=null;for(const p of s.pts){if(+new Date(p[0])<=t)b=p;else break}return b?`<div><i style="background:${BFC[i]}"></i>${s.name} ${f(b[1])}</div>`:''}).join('')};
 svg.onpointerleave=()=>{tip.hidden=true;cr.setAttribute('x1',-9);cr.setAttribute('x2',-9)};
}
$('.bf figure').forEach(bfDraw);
macro();fredview();bigChart();screener();id('sq').oninput=screener;onhashchange=show;calendar();show();filter();prices();setInterval(prices,120000);
if('serviceWorker' in navigator)navigator.serviceWorker.register('sw.js');

/* warna status: merah = buruk/risk-off, kuning = netral, hijau = baik/risk-on */
(()=>{
 const R={red:/^(risk-off|bearish|headwind|high|negative|strong down|lean down)$/i,yellow:/^(mixed|neutral|elevated|unclear|not enough data)$/i,green:/^(risk-on|bullish|supportive|calm|positive|strong up|lean up)$/i};
 const pick=t=>Object.keys(R).find(k=>R[k].test(t));
 function paint(){
  document.querySelectorAll('.lead h2,.gauge h2,td,.tone,.ac>small,.bias b').forEach(el=>{
   const t=el.textContent.trim().split(' · ')[0],k=pick(t);
   if(k&&!el.classList.contains('st-'+k)){el.classList.remove('st-red','st-yellow','st-green');el.classList.add('st-'+k);
    const box=el.closest('.lead,.gauge');if(box&&el.tagName==='H2'){box.classList.remove('bx-red','bx-yellow','bx-green');box.classList.add('bx-'+k)}}
  });
  document.querySelectorAll('.tension h2').forEach(h=>{const k=pick((h.textContent.match(/(High|Elevated|Calm)\s*$/)||[''])[0].trim());if(k){h.classList.add('st-'+k);h.closest('.tension').classList.add('bx-'+k)}});
  document.querySelectorAll('.tch b').forEach(b=>{const v=+b.textContent;b.classList.add('st-'+(v>=70?'red':v>=45?'yellow':'green'))});
  document.querySelectorAll('.ac:not(.u):not(.d) strong').forEach(e=>e.classList.add('st-yellow'));
 }
 paint();
 let wait;new MutationObserver(()=>{clearTimeout(wait);wait=setTimeout(paint,150)}).observe(document.body,{childList:true,subtree:true});
})();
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

def preview_image(url):
    # foto pratinjau (og:image) yang disediakan penerbit untuk tautan
    try:
        with requests.get(url, timeout=8, stream=True, headers={"User-Agent": "ai-news-reader/1.0"}) as r:
            r.raise_for_status()
            page = next(r.iter_content(250_000), b"").decode("utf-8", "ignore")
        for tag in re.findall(r"<meta[^>]+>", page):
            if re.search(r'(?:property|name)=["\'](?:og:image|twitter:image)["\']', tag):
                m = re.search(r'content=["\'](https://[^"\']+)', tag)
                if m:
                    return html.unescape(m.group(1))
    except Exception:
        pass
    return ""

def fill_images(data, per_category=40):
    from concurrent.futures import ThreadPoolExecutor
    need = {i[3] for v in data.values() for i in sorted(v, reverse=True)[:per_category] if not i[5] and "news.google." not in i[3]}
    with ThreadPoolExecutor(12) as pool:
        found = dict(zip(need, pool.map(preview_image, need)))
    for c, v in data.items():
        data[c] = [i if i[5] else (*i[:5], found.get(i[3], "")) for i in v]
    print(f"foto: {sum(map(bool, found.values()))} dari {len(need)} ditemukan", file=sys.stderr)

def main():
    data, failed = {}, []
    for cat, feeds in CATS.items():
        data[cat] = []
        for name, url in feeds.items():
            try:
                got = fetch(name, url)
                if not got:
                    raise ValueError("kosong")
                data[cat] += got[:50]
            except Exception as ex:
                print(f"{name}: {ex}", file=sys.stderr)
                failed.append(name)
        data[cat].sort(reverse=True)
    if not any(data.values()):
        sys.exit("Semua feed gagal; situs lama dibiarkan.")
    fill_images(data)
    out = Path("public")
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(render(data, failed), encoding="utf-8")
    (out / "sw.js").write_text(SW)
    for n in (192, 512):
        (out / f"icon-{n}.png").write_bytes(png(n))
    (out / "manifest.json").write_text(json.dumps({"name": "Hola Bitches", "short_name": "Hola", "start_url": "./", "display": "standalone",
        "background_color": "#0f1115", "theme_color": "#0f1115",
        "icons": [{"src": f"icon-{n}.png", "sizes": f"{n}x{n}", "type": "image/png"} for n in (192, 512)]}))
    print("situs ditulis")

if __name__ == "__main__":
    main()
