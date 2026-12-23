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
            return u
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
            if len(text) > 140:
                text = text[:140].rsplit(" ", 1)[0] + "…"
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

def render(data, failed):
    items = sorted((i for v in data.values() for i in v), reverse=True)
    groups = cluster([i for i in items if i[0] > time.time() - 2 * 86400] or items)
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
    run = "".join(f'<section data-cat="{E(c)}"><h2>{E(c)}</h2>' + "".join(
        f'<article><h3>{a(i)}</h3><p>{E(i[4])}</p>{src(i)}</article>' for i in v[:12]) + "</section>" for c, v in data.items() if v)
    o = odds()
    parts = {"DATE": f"{datetime.now(WIB):%d/%m/%Y, %H:%M} WIB" + (f". Gagal diambil: {', '.join(failed)}" if failed else ""),
        "TREND": trend, "COVER": cover, "LEADH": a(lead[0]), "LEADP": E(lead[0][4]), "LEADS": src(lead[0]),
        "COUNT": f"{len(lead)} artikel dari {len({i[1] for i in lead})} media", "OLDER": older,
        "TOP": "".join(f"<div>{src(g[0])}{a(g[0])}</div>" for g in top), "WIRES": wires, "CHIPS": chips, "RUN": run,
        "ODDS": f"<section class='box'><h2>Peluang di Polymarket</h2><ul>{o}</ul><em>Harga pasar saat diperbarui, bukan kepastian.</em></section>" if o else ""}
    return re.sub(r"@@(\w+)@@", lambda m: parts[m[1]], PAGE)

PAGE = """<!doctype html><html lang="id"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Arus: berita, pasar, makro</title><link rel="manifest" href="manifest.json"><link rel="apple-touch-icon" href="icon-192.png">
<link href="https://fonts.googleapis.com/css2?family=Source+Serif+4:wght@600;700&family=IBM+Plex+Sans:wght@400;600&display=swap" rel="stylesheet">
<style>
:root{color-scheme:dark;--bg:light-dark(#f6f7f9,#090d13);--card:light-dark(#fff,#111823);--fg:light-dark(#141b26,#e8edf3);--dim:light-dark(#586476,#8d99ab);--a:light-dark(#00775f,#2ee6bd);--l:light-dark(#d7dde5,#222d3c)}
:root.light{color-scheme:light}
*{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 'IBM Plex Sans',sans-serif;border-top:3px solid var(--a)}
.w{max-width:72rem;margin:auto;padding:0 1rem} a{color:inherit;text-decoration:none} a:hover{color:var(--a)}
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
</style>
<div class="w head"><div><h1>Arus</h1><small>Berita, pasar, makro</small></div><div><small>@@DATE@@</small> <button id="theme">Gelap / terang</button></div></div>
<nav><div class="w row"><button data-v="today">Hari ini</button><button data-v="brief">Briefing lengkap</button><button data-v="market">Pasar</button><button data-v="macro">Makro</button></div></nav>
<main class="w">
<div data-page="today"><div class="trend">@@TREND@@</div>
<div class="hero">@@COVER@@<div><em>Fokus hari ini</em><h1>@@LEADH@@</h1></div></div><div class="top4">@@TOP@@</div>
<div class="cols"><div>
<div class="box lead"><h2>Sekilas berita utama</h2><p>@@LEADP@@</p>@@LEADS@@<p><b>Liputan:</b> @@COUNT@@</p><ul>@@OLDER@@</ul></div>
<h2>Angka hari ini</h2><div class="nums" id="nums"><small>Memuat harga…</small></div>
<h2>Kabar terkini</h2>@@WIRES@@</div>
<aside>@@ODDS@@<section class="box"><h2>Agenda ekonomi</h2><div id="agenda"></div></section></aside></div></div>
<div data-page="brief" class="run"><div class="row"><button data-c="">Semua</button>@@CHIPS@@</div><p><input id="q" type="search" placeholder="Cari judul" aria-label="Cari judul"></p>@@RUN@@</div>
<div data-page="market"><div id="heat"></div></div>
<div data-page="macro" id="macro"></div>
</main>
<script>
const $=s=>[...document.querySelectorAll(s)],id=x=>document.getElementById(x),done={};
let cat='';
const get=()=>{try{return localStorage.getItem('light')}catch(e){}};
document.documentElement.classList.toggle('light',get()==='1');
function tv(el,name,cfg,h){
 const d=document.createElement('div'),s=document.createElement('script');d.className='tv';d.style.height=h+'px';
 d.innerHTML='<div class="tradingview-widget-container__widget"></div><a href="https://www.tradingview.com/" target="_blank" rel="noopener"><small>Data oleh TradingView</small></a>';
 s.src=`https://s3.tradingview.com/external-embedding/embed-widget-${name}.js`;s.async=true;
 s.textContent=JSON.stringify({colorTheme:get()==='1'?'light':'dark',locale:'id',width:'100%',height:h-20,...cfg});
 d.append(s);id(el).append(d);
}
function show(){
 const v=['brief','market','macro'].includes(location.hash.slice(1))?location.hash.slice(1):'today';
 $('[data-page]').forEach(p=>p.hidden=p.dataset.page!==v);
 $('[data-v]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.v===v));
 if(done[v])return;done[v]=1;
 if(v==='today')tv('agenda','events',{importanceFilter:'0,1',countryFilter:'us,eu,gb,jp,cn,id'},520);
 if(v==='market'){
  tv('heat','crypto-coins-heatmap',{dataSource:'Crypto',blockSize:'market_cap_calc',blockColor:'change'},560);
  tv('heat','stock-heatmap',{dataSource:'SPX500',blockSize:'market_cap_basic',blockColor:'change',grouping:'sector'},560);
  tv('heat','market-overview',{tabs:[{title:'Forex & komoditas',symbols:['FX_IDC:USDIDR','FX:EURUSD','FX:USDJPY','OANDA:XAUUSD','TVC:UKOIL'].map(s=>({s}))},{title:'Saham AI',symbols:['NASDAQ:NVDA','NASDAQ:MSFT','NASDAQ:GOOGL','NASDAQ:META','NASDAQ:AMD'].map(s=>({s}))}]},520);
 }
 if(v==='macro')id('macro').innerHTML='<p><a href="https://otosakaayuu.github.io/Macro-Correlation/" target="_blank" rel="noopener">Buka MacroBoard layar penuh</a></p><iframe title="MacroBoard" src="https://otosakaayuu.github.io/Macro-Correlation/"></iframe>';
}
async function prices(){
 try{
  const r=await fetch('https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&ids=bitcoin,ethereum,solana,pax-gold&sparkline=true');
  if(!r.ok)throw 0;
  id('nums').innerHTML=(await r.json()).map(c=>{
   const p=c.sparkline_in_7d.price,lo=Math.min(...p),span=Math.max(...p)-lo||1,ch=c.price_change_percentage_24h||0;
   const pts=p.map((y,i)=>`${i/(p.length-1)*100},${32-(y-lo)/span*30}`).join(' ');
   return `<div class="${ch<0?'down':'up'}"><small>${c.name}, 24 jam</small><strong>$${c.current_price.toLocaleString('en-US')}</strong>${ch.toFixed(2)}%<svg viewBox="0 0 100 34" preserveAspectRatio="none"><polyline vector-effect="non-scaling-stroke" points="${pts}"/></svg><small>Grafik 7 hari, CoinGecko</small></div>`}).join('');
 }catch(e){id('nums').innerHTML='<small>Harga belum bisa dimuat. Coba muat ulang sebentar lagi.</small>'}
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
onhashchange=show;show();filter();prices();setInterval(prices,120000);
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
    (out / "manifest.json").write_text(json.dumps({"name": "Arus", "short_name": "Arus", "start_url": "./", "display": "standalone",
        "background_color": "#090d13", "theme_color": "#090d13",
        "icons": [{"src": f"icon-{n}.png", "sizes": f"{n}x{n}", "type": "image/png"} for n in (192, 512)]}))
    print("situs ditulis")

if __name__ == "__main__":
    main()
