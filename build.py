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

def indices():
    out = []
    for name, sym in (("S&P 500", "%5EGSPC"), ("QQQ", "QQQ")):
        try:
            r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=1mo&interval=1d", timeout=30, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            p = [x for x in r.json()["chart"]["result"][0]["indicators"]["quote"][0]["close"] if x]
            out.append([name, p[-1], (p[-1] / p[-2] - 1) * 100, p])
        except Exception as ex:
            print(name, ex, file=sys.stderr)
    return out

# analisa otomatis berbasis kata kunci
THEMES = [
 ("Suku bunga", r"\b(rates?|fed|ecb|central bank|suku bunga)\b", "USD, emas, saham, kripto", "Sinyal bunga naik biasanya menekan aset berisiko; bunga turun sebaliknya."),
 ("Inflasi", r"\b(inflation|cpi|ppi|inflasi)\b", "USD, obligasi, emas", "Inflasi di atas perkiraan memperbesar peluang bunga tetap tinggi."),
 ("Perang & geopolitik", r"\b(war|strikes?|missile|ceasefire|sanctions?|military|perang)\b", "Minyak, emas, saham", "Eskalasi cenderung mengangkat minyak dan emas; gencatan senjata meredakannya."),
 ("Regulasi", r"\b(sec|law|bill|court|regulat\w+|lawsuit|ban)\b", "Sektor terkait", "Periksa apakah ini sudah berlaku atau baru usulan."),
 ("ETF & institusi", r"\b(etf|institution\w*|fund|treasury)\b", "BTC, ETH, saham", "Arus dana besar bisa menopang permintaan; lihat nilainya."),
 ("AI & chip", r"\b(ai|chips?|nvidia|openai|anthropic)\b", "NVDA, QQQ, semikonduktor", "Berdampak ke ekspektasi belanja modal teknologi."),
]
UP = r"\b(surg\w+|jump\w*|rall\w+|gains?|rises?|soar\w*|record|approv\w+|deal|ceasefire|naik|menguat)\b"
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
    run = "".join(f'<section data-cat="{E(c)}"><h2>{E(c)}</h2>' + "".join(story(i) for i in v[:12]) + "</section>" for c, v in data.items() if v)
    o = odds()
    parts = {"DATE": f"{datetime.now(WIB):%d/%m/%Y, %H:%M} WIB" + (f". Gagal diambil: {', '.join(failed)}" if failed else ""),
        "TREND": trend, "PULSE": pulse(data), "IDX": json.dumps(indices()), "COVER": cover, "LEADH": a(lead[0]), "LEADP": E(lead[0][4]), "LEADS": src(lead[0]),
        "COUNT": f"{len(lead)} artikel dari {len({i[1] for i in lead})} media", "OLDER": older,
        "TOP": "".join(f"<div>{src(g[0])}{a(g[0])}</div>" for g in top), "WIRES": wires, "CHIPS": chips, "RUN": run,
        "ODDS": f"<section class='box'><h2>Peluang di Polymarket</h2><ul>{o}</ul><em>Harga pasar saat diperbarui, bukan kepastian.</em></section>" if o else ""}
    return re.sub(r"@@(\w+)@@", lambda m: parts[m[1]], PAGE)

PAGE = r"""<!doctype html><html lang="id"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Arus: berita, pasar, makro</title><link rel="manifest" href="manifest.json"><link rel="apple-touch-icon" href="icon-192.png">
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
</style>
<div class="w head"><div><h1>Arus</h1><small>Berita, pasar, makro</small></div><div><small>@@DATE@@</small> <button id="theme">Gelap / terang</button></div></div>
<nav><div class="w row"><button data-v="today">Hari ini</button><button data-v="brief">Briefing lengkap</button><button data-v="market">Pasar</button><button data-v="macro">Makro</button></div></nav>
<main class="w">
<div data-page="today"><div class="nums" id="nums"></div><div class="trend">@@TREND@@</div>
<div class="hero">@@COVER@@<div><em>Fokus hari ini</em><h1>@@LEADH@@</h1></div></div><div class="top4">@@TOP@@</div>
<div class="cols"><div>
<div class="box lead"><h2>Sekilas berita utama</h2><p>@@LEADP@@</p>@@LEADS@@<p><b>Liputan:</b> @@COUNT@@</p><ul>@@OLDER@@</ul></div>

<h2>Kabar terkini</h2>@@WIRES@@</div>
<aside>@@ODDS@@<section class="box"><h2>Agenda terdekat</h2><div id="agenda"></div></section></aside></div></div>
<div data-page="brief" class="run"><div class="row"><button data-c="">Semua</button>@@CHIPS@@</div><p><small>Nada dan catatan dibuat otomatis dari kata kunci. Bisa keliru, dan bukan saran investasi.</small></p><div class="nums">@@PULSE@@</div><p><input id="q" type="search" placeholder="Cari judul" aria-label="Cari judul"></p>@@RUN@@</div>
<div data-page="market"><h2>Heatmap Binance, 40 pasangan teramai</h2><div id="heat" class="heat">Memuat…</div>
<div class="grid"><div class="box"><h3>Naik terbesar 24 jam</h3><div id="gain"></div></div><div class="box"><h3>Turun terbesar 24 jam</h3><div id="lose"></div></div>
<div class="box"><h3>Harga antar CEX</h3><div id="cex"></div></div><div class="box"><h3>Hyperliquid: funding dan open interest</h3><div id="hl"></div></div>
<div class="box wide"><h3>DEX teramai (DexScreener)</h3><div id="dex"></div></div></div></div>
<div data-page="macro">
<div class="nums" id="rem"></div>
<div class="row" id="mtabs"><button data-m="sig">Signal board</button><button data-m="cal">Kalender ekonomi</button></div>
<div data-sub="sig"><div class="sticky"><div class="row" id="groups"></div><div class="row" id="inds"></div><div class="row" id="dirs"></div></div><div class="box lead" id="insight"></div><div id="board"></div>
<small>Arah dan persentase berasal dari tabel skor tetap di MacroBoard, bukan hasil pengukuran langsung.</small></div>
<div data-sub="cal"><h2>Jadwal bertanggal</h2><div id="cal" class="grid"></div>
<h2>Pola rilis rutin</h2><p>Hari dan jam (UTC) adalah kebiasaan umum, bukan tanggal pasti.</p>
<div class="row" id="imp"></div><div class="row" id="cats"></div><div class="box scroll" id="week"></div></div></div>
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
async function binance(){
 try{
  const all=(await J(BN+'ticker/24hr')).filter(t=>t.symbol.endsWith('USDT')&&!/^(USDC|FDUSD|TUSD|USD1|EUR|USDE)USDT$/.test(t.symbol)&&+t.quoteVolume>5e6);
  all.sort((a,b)=>b.quoteVolume-a.quoteVolume);
  id('heat').innerHTML=all.slice(0,40).map(t=>{const c=+t.priceChangePercent,v=Math.sqrt(t.quoteVolume)/300;
   return `<div class="tile" style="flex:${v} 1 ${Math.max(5,v/4)}rem;background:hsl(${c<0?355:150} 55% ${22+Math.min(Math.abs(c),10)*2}%)"><b>${esc(t.symbol.slice(0,-4))}</b>${c.toFixed(2)}%</div>`}).join('');
  const by=[...all].sort((a,b)=>b.priceChangePercent-a.priceChangePercent),rows=l=>table(['Koin','Harga','24j'],l.map(t=>[esc(t.symbol.slice(0,-4)),n(t.lastPrice,6),pc(t.priceChangePercent)]));
  id('gain').innerHTML=rows(by.slice(0,8));id('lose').innerHTML=rows(by.slice(-8).reverse());
 }catch(e){id('heat').textContent='Binance belum bisa diakses dari jaringan ini.'}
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
/* logika dari MacroBoard */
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

const FLAGS={US:'🇺🇸',EU:'🇪🇺',UK:'🇬🇧',JP:'🇯🇵',AU:'🇦🇺',CA:'🇨🇦',CH:'🇨🇭',CN:'🇨🇳'};
const COUNTRY_PAIR={US:'EUR/USD · USD/JPY',EU:'EUR/USD',UK:'GBP/USD',JP:'USD/JPY',AU:'AUD/USD',CA:'USD/CAD',CH:'USD/CHF',CN:'AUD/USD'};
const CATS={rate:'INT.RATE',infl:'INFLATION',gdp:'GDP',labor:'LABOUR',biz:'BIZ.CONF',energy:'ENERGY',holiday:'HOLIDAY',earnings:'EARNINGS'};
const CAT_CP={rate:'cp-rate',infl:'cp-infl',gdp:'cp-gdp',labor:'cp-labor',biz:'cp-biz',energy:'cp-energy',holiday:'cp-holiday',earnings:'cp-earnings'};

const CALENDAR=[
  {day:1,country:'US',name:'ISM Manufacturing PMI',desc:'Survei pabrik AS — leading indicator GDP. Above 50 = ekspansi.',time:'14:00',impact:'high',cat:'biz',signal:'Beat → USD & equities positif. Below 50 = kontraksi, risk-off.'},
  {day:1,country:'CN',name:'Caixin Manufacturing PMI',desc:'Aktivitas pabrik China — proxy demand komoditas global.',time:'01:45',impact:'high',cat:'biz',signal:'Beat → copper & AUD naik. Miss → keduanya anjlok.'},
  {day:1,country:'EU',name:'ECB Bank Lending Survey',desc:'Kondisi kredit perbankan Eropa — proxy growth momentum.',time:'09:00',impact:'med',cat:'biz',signal:'Tight lending = risk-off EUR, growth melambat.'},
  {day:1,country:'UK',name:'UK Manufacturing PMI',desc:'Kondisi industri Inggris.',time:'09:30',impact:'med',cat:'biz',signal:'Beat → GBP naik moderat.'},
  {day:2,country:'AU',name:'RBA Rate Decision',desc:'Reserve Bank Australia putuskan suku bunga. Langsung gerakkan AUD.',time:'03:30',impact:'high',cat:'rate',signal:'Hike / hawkish → AUD naik tajam. Cut / dovish → AUD crash.'},
  {day:2,country:'US',name:'JOLTS Job Openings',desc:'Jumlah lowongan terbuka — leading indicator NFP.',time:'14:00',impact:'high',cat:'labor',signal:'Beat → USD naik, gold turun (Fed hawkish). Miss → sebaliknya.'},
  {day:2,country:'EU',name:'ZEW Economic Expectations',desc:'Survei sentimen investor Jerman — paling penting di Eropa.',time:'10:00',impact:'high',cat:'biz',signal:'Beat → EUR naik, EURUSD naik. Miss → EUR turun.'},
  {day:2,country:'US',name:'CB Consumer Confidence',desc:'Kepercayaan konsumen AS — 70% GDP adalah consumer spending.',time:'14:00',impact:'high',cat:'biz',signal:'Beat → spending naik → USD & equities naik.'},
  {day:3,country:'US',name:'Core CPI MoM',desc:'Inflasi inti AS bulan ke bulan — paling diawasi Fed dan market.',time:'12:30',impact:'high',cat:'infl',signal:'Beat → Fed hawkish → USD naik, gold mixed, BTC turun. Miss → pivot hope naik.'},
  {day:3,country:'US',name:'ADP Nonfarm Employment',desc:'Survey gaji swasta AS — preview mini sebelum NFP Jumat.',time:'12:15',impact:'high',cat:'labor',signal:'Beat → market prediksi NFP bagus → USD naik sementara.'},
  {day:3,country:'US',name:'FOMC Meeting Minutes',desc:'Detail diskusi rapat Fed — ungkap hawkish/dovish tone.',time:'18:00',impact:'high',cat:'rate',signal:'Hawkish → USD naik, gold & crypto turun. Dovish → sebaliknya.'},
  {day:3,country:'US',name:'EIA Crude Oil Inventories',desc:'Stok minyak mentah AS — event terpenting trader oil.',time:'14:30',impact:'high',cat:'energy',signal:'Build (stok naik) → oil turun. Draw (stok turun) → oil naik.'},
  {day:3,country:'CN',name:'Caixin Services PMI',desc:'Aktivitas sektor jasa China.',time:'01:45',impact:'med',cat:'biz',signal:'Beat → risk-on global, AUD naik.'},
  {day:4,country:'EU',name:'ECB Rate Decision',desc:'Bank Sentral Eropa putuskan suku bunga.',time:'13:15',impact:'high',cat:'rate',signal:'Hike / hawkish → EUR naik. Cut / dovish → EUR crash, EURUSD bisa turun 100+ pips.'},
  {day:4,country:'US',name:'Initial Jobless Claims',desc:'Klaim pengangguran mingguan — snapshot real-time labor market.',time:'12:30',impact:'high',cat:'labor',signal:'Claims naik (banyak PHK) → ekonomi lemah → gold naik, USD turun.'},
  {day:4,country:'UK',name:'BOE Rate Decision',desc:'Bank Sentral Inggris putuskan suku bunga.',time:'12:00',impact:'high',cat:'rate',signal:'Hike → GBP naik kuat. Cut → GBP sell-off.'},
  {day:4,country:'CH',name:'SNB Rate Decision',desc:'Swiss National Bank — CHF sangat volatile.',time:'08:30',impact:'high',cat:'rate',signal:'Hike / hawkish → CHF menguat, USDCHF turun. Cut → CHF sell-off.'},
  {day:4,country:'US',name:'PPI Final Demand MoM',desc:'Inflasi di level produsen — leading indicator CPI.',time:'12:30',impact:'med',cat:'infl',signal:'Beat → inflasi akan datang → hawkish expectations naik.'},
  {day:5,country:'US',name:'Nonfarm Payrolls (NFP)',desc:'★ EVENT TERBESAR: Jumlah pekerjaan baru non-pertanian AS. Gerakkan semua aset sekaligus.',time:'12:30',impact:'high',cat:'labor',signal:'Beat → USD naik kuat, USDJPY naik, gold turun, EURUSD turun. Miss → semua terbalik. SANGAT VOLATILE.',nfp:true},
  {day:5,country:'US',name:'Unemployment Rate',desc:'Tingkat pengangguran AS — dirilis bersamaan NFP.',time:'12:30',impact:'high',cat:'labor',signal:'Rate turun → Fed hawkish → USD naik. Rate naik → sebaliknya.'},
  {day:5,country:'US',name:'Average Hourly Earnings MoM',desc:'Pertumbuhan upah — leading indicator inflasi konsumen.',time:'12:30',impact:'high',cat:'infl',signal:'Beat → wage inflation → Fed hawkish lebih lama → USD naik, gold turun.'},
  {day:5,country:'CA',name:'Canada Employment Change',desc:'Jumlah pekerjaan baru di Canada.',time:'12:30',impact:'high',cat:'labor',signal:'Beat → CAD naik, USDCAD turun. Miss → CAD dijual.'},
  {day:5,country:'US',name:'UoM Consumer Sentiment',desc:'Kepercayaan konsumen versi University of Michigan.',time:'14:00',impact:'med',cat:'biz',signal:'Beat → spending kuat → USD & equities positif.'},
  {day:'monthly',country:'US',name:'FOMC Rate Decision',desc:'★ PALING KRITIS: Fed putuskan suku bunga. 8x per tahun. Bisa gerakkan semua aset 1-3%.',time:'18:00',impact:'high',cat:'rate',signal:'Hike surprise → USD spike, crypto & gold crash. Cut surprise → massive risk-on rally. Dot plot & press conference sama pentingnya.'},
  {day:'monthly',country:'US',name:'Core PCE Price Index MoM',desc:'★ Inflasi favorit Fed: Personal Consumption Expenditures (inti).',time:'12:30',impact:'high',cat:'infl',signal:'Beat → Fed tidak bisa pivot → hawkish longer → USD naik, BTC & gold turun.'},
  {day:'monthly',country:'US',name:'ISM Services PMI',desc:'70% GDP AS adalah sektor jasa — ini paling representatif.',time:'14:00',impact:'high',cat:'biz',signal:'Above 52 + inflasi subindex tinggi = very hawkish → USD naik kuat.'},
  {day:'monthly',country:'US',name:'Retail Sales MoM',desc:'Penjualan ritel AS — 40% GDP adalah consumer spending.',time:'12:30',impact:'high',cat:'gdp',signal:'Beat → GDP growth kuat → USD naik, equities naik.'},
  {day:'monthly',country:'US',name:'GDP Advance Estimate QoQ',desc:'Estimasi awal GDP kuartalan — bisa revisi besar.',time:'12:30',impact:'high',cat:'gdp',signal:'Beat → ekonomi kuat → USD naik, risk-on. Miss → resesi fear → gold & JPY naik.'},
  {day:'monthly',country:'EU',name:'Eurozone CPI Flash YoY',desc:'Estimasi cepat inflasi Eropa — ECB sangat memperhatikan ini.',time:'09:00',impact:'high',cat:'infl',signal:'Beat → ECB hawkish → EUR naik. Miss → EUR turun.'},
  {day:'monthly',country:'UK',name:'UK CPI YoY',desc:'Tingkat inflasi Inggris — BOE decision driver.',time:'07:00',impact:'high',cat:'infl',signal:'Beat → BOE harus naikkan rate → GBP naik. Miss → GBP turun.'},
  {day:'monthly',country:'JP',name:'BOJ Rate Decision',desc:'Bank Sentral Jepang — sedang berubah dari ultra-dovish. Setiap kejutan sangat volatile.',time:'03:00',impact:'high',cat:'rate',signal:'Hawkish surprise (hike/YCC tweak) → JPY menguat TAJAM, USDJPY bisa turun 200-400 pips.'},
  {day:'monthly',country:'AU',name:'Australia CPI QoQ',desc:'Inflasi Australia — RBA decision driver.',time:'01:30',impact:'high',cat:'infl',signal:'Beat → RBA hawkish → AUD naik. Miss → AUD turun.'},
  {day:'monthly',country:'CA',name:'BOC Rate Decision',desc:'Bank Sentral Canada.',time:'14:00',impact:'high',cat:'rate',signal:'Hike → CAD naik, USDCAD turun. Cut → CAD sell-off.'},
  {day:'monthly',country:'CN',name:'China NBS Manufacturing PMI',desc:'PMI resmi China — indikator ekonomi China terluas.',time:'01:30',impact:'high',cat:'biz',signal:'Above 50 = ekspansi → AUD & copper naik. Below 50 = kontraksi.'},
  {day:'monthly',country:'CN',name:'China Industrial Production YoY',desc:'Output industri China — proxy demand komoditas.',time:'02:00',impact:'high',cat:'gdp',signal:'Beat → copper, AUD naik. Miss → commodity pressure.'},
  {day:'monthly',country:'US',name:'EIA Natural Gas Storage',desc:'Stok gas alam AS — volatile untuk natural gas & energy stocks.',time:'14:30',impact:'med',cat:'energy',signal:'Draw (stok turun) → gas naik. Build → gas turun.'},
  {day:'monthly',country:'US',name:'Earnings Season (S&P 500)',desc:'Laporan laba Q1 Apr, Q2 Jul, Q3 Okt, Q4 Jan. Guidance > actual numbers.',time:'varied',impact:'high',cat:'earnings',signal:'Beat → saham naik, bisa drag index. Miss → sell-off. Forward guidance lebih penting.'},
  {day:'special',country:'US',name:'Fed Chair Speech (Powell)',desc:'★ SANGAT VOLATILE: Pernyataan Fed Chair bisa gerakkan pasar lebih besar dari data apapun.',time:'varies',impact:'high',cat:'rate',signal:'Hawkish tone → USD spike, semua risk assets turun. Dovish → risk-on rally besar.'},
  {day:'special',country:'US',name:'US Debt Ceiling / Gov Shutdown',desc:'Negosiasi batas utang AS — tail risk jika tidak terselesaikan.',time:'varies',impact:'high',cat:'gdp',signal:'Risk of default → USD bisa turun paradoxically, gold & JPY naik, equities sell-off.'},
  {day:'special',country:'EU',name:'ECB President Speech',desc:'Pernyataan Presiden ECB bisa ubah EUR outlook dalam satu kalimat.',time:'varies',impact:'med',cat:'rate',signal:'Hawkish → EUR naik. Dovish → EUR turun.'},
  {day:'special',country:'US',name:'FOMC Press Conference',desc:'Konferensi pers pasca-FOMC — seringkali lebih volatile dari keputusan rate itu sendiri.',time:'18:30',impact:'high',cat:'rate',signal:'Tone hawkish atau dovish dari jawaban Q&A bisa gerakkan pasar 0.5-1%.'},
];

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


const LABEL={2:'LONG ↑↑',1:'LONG ↑',0:'NETRAL','-1':'SHORT ↓','-2':'SHORT ↓↓'};
const btn=(k,v,t,on)=>`<button data-${k}="${esc(v)}" aria-pressed="${on}">${esc(t)}</button>`;
const bind=(k,f)=>$(`[data-${k}]`).forEach(b=>b.onclick=()=>f(b.dataset[k]));
function board(){
 const g=IND_GROUPS.find(x=>x.id===ST.group)||IND_GROUPS[0],up=ST.dir===1;
 id('groups').innerHTML=IND_GROUPS.map(x=>btn('g',x.id,x.label,x===g)).join('');
 id('inds').innerHTML=g.inds.map(x=>btn('i',x.id,x.id,x.id===ST.ind)).join('');
 id('dirs').innerHTML=btn('d',1,`▲ ${ST.ind} naik`,up)+btn('d',-1,`▼ ${ST.ind} turun`,!up);
 const d=g.inds.find(x=>x.id===ST.ind);
 const [,title,text]=INSIGHTS[ST.ind+(up?'+1':'-1')]||[0,ST.ind+(up?' naik':' turun'),up?(d?d.desc:''):'Efek kebalikan dari saat indikator naik.'];
 const all=SECTIONS.flatMap(x=>x.assets).map(a=>({id:a.id,s:getScore(a.id)}));
 const names=v=>all.filter(a=>a.s===v).map(a=>a.id).join(', ')||'-';
 id('insight').innerHTML=`<h2>${esc(title)}</h2><p>${esc(text)}</p><p><b class="up">Paling bullish:</b> ${names(2)}<br><b class="down">Paling bearish:</b> ${names(-2)}</p>`;
 id('board').innerHTML=SECTIONS.map(sec=>`<h3>${sec.label}</h3><div class="assets">`+sec.assets.map(a=>{
  const s=getScore(a.id);if(s===null)return'';
  const cls=s>0?'up':s<0?'down':'',lit=[1,3,5][Math.abs(s)],why=s?getReason(a.id,ST.ind,s,ST.dir):'';
  return `<div class="asset ${Math.abs(s)===2?'strong ':''}${cls}"><div><b>${a.id}</b><span>${LABEL[s]}</span></div><small>${a.sub||''}</small>
  <div class="meter">${[1,2,3,4,5].map(i=>`<i class="${i<=lit?'on':''}" style="height:${i*3+4}px"></i>`).join('')}<em>${pct(s)}%</em></div>${why?`<p>${esc(why)}</p>`:''}</div>`}).join('')+'</div>').join('');
 bind('g',v=>{ST.group=v;ST.ind=IND_GROUPS.find(x=>x.id===v).inds[0].id;ST.dir=1;board()});
 bind('i',v=>{ST.ind=v;ST.dir=1;board()});
 bind('d',v=>{ST.dir=+v;board()});
}
let imp='all',ck='all';
function week(){
 const today=new Date().getUTCDay(),days={1:'Senin',2:'Selasa',3:'Rabu',4:'Kamis',5:'Jumat',monthly:'Bulanan',special:'Khusus'};
 id('imp').innerHTML=[['all','Semua'],['high','Dampak tinggi'],['today','Hari ini']].map(([k,l])=>btn('f',k,l,k===imp)).join('');
 id('cats').innerHTML=[['all','Semua kategori'],...Object.entries(CATS).filter(([k])=>k!=='holiday')].map(([k,l])=>btn('k',k,l,k===ck)).join('');
 const rows=Object.entries(days).map(([d,label])=>{
  const l=CALENDAR.filter(e=>String(e.day)===d&&(imp!=='high'||e.impact==='high')&&(imp!=='today'||e.day===today)&&(ck==='all'||e.cat===ck));
  return l.length?`<tr><th colspan="4">${label}${+d===today?' (hari ini)':''}</th></tr>`+l.map(e=>`<tr><td>${e.time}<br>${FLAGS[e.country]||''} ${e.country}<br><small>${COUNTRY_PAIR[e.country]||''}</small></td><td><b>${esc(e.name)}</b><br><small>${esc(e.desc)}</small></td><td class="${e.impact==='high'?'down':''}">${e.impact==='high'?'Tinggi':'Sedang'}<br><small>${CATS[e.cat]}</small></td><td>${esc(e.signal)}</td></tr>`).join(''):'';
 }).join('');
 id('week').innerHTML=rows?`<table class="wk"><tr><th>UTC</th><th>Event</th><th>Dampak</th><th>Sinyal jika di atas perkiraan</th></tr>${rows}</table>`:'<p>Tidak ada event untuk filter ini.</p>';
 bind('f',v=>{imp=v;week()});bind('k',v=>{ck=v;week()});
}
function calendar(){
 const now=new Date(),t0=Date.UTC(now.getUTCFullYear(),now.getUTCMonth(),now.getUTCDate());
 const all=ALL_SCHEDULED.map(e=>({...e,d:new Date(`${e.date}T${e.time}:00Z`)}));
 all.push({name:'Initial Jobless Claims',flag:'🇺🇸',d:nextJoblessClaims(new Date(t0))},{name:'Options Expiry (bulanan)',flag:'📈',d:nextOptionsExpiry(new Date(t0))});
 const up=all.filter(e=>e.d>=t0).sort((a,b)=>a.d-b.d);
 const days=e=>{const n=remDaysBetween(now,e.d);return n?n+' hari lagi':'hari ini'};
 const date=e=>e.d.toLocaleDateString('id-ID',{timeZone:'UTC',dateStyle:'medium'});
 const item=(e,h)=>`<div><small>${h||date(e)}</small><br><b>${e.flag} ${esc(e.name)}</b><br><span class="up">${days(e)}</span>${h?` <small>${date(e)}</small>`:''}</div>`;
 const fomc=up.find(e=>e.name==='FOMC Rate Decision'),find=n=>up.find(e=>e.name.startsWith(n));
 id('rem').innerHTML=[[up[0],'Event terdekat'],[fomc,'FOMC berikutnya'],[find('Initial'),'Jobless claims'],[find('Options'),'Options expiry']].filter(x=>x[0]).map(x=>item(...x)).join('');
 id('cal').innerHTML=up.slice(0,12).map(e=>`<div class="box">${item(e)}</div>`).join('');
 id('agenda').innerHTML=up.slice(0,5).map(e=>`<div class="box">${item(e)}</div>`).join('');
}
let sub='sig';
function subtab(v){sub=v;$('[data-sub]').forEach(p=>p.hidden=p.dataset.sub!==v);$('[data-m]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.m===v))}
bind('m',subtab);subtab(sub);
function show(){
 const v=['brief','market','macro'].includes(location.hash.slice(1))?location.hash.slice(1):'today';
 $('[data-page]').forEach(p=>p.hidden=p.dataset.page!==v);
 $('[data-v]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.v===v));
 if(done[v])return;done[v]=1;
 if(v==='market'){binance();cex();dex();setInterval(()=>{if(!id('heat').closest('[data-page]').hidden){binance();cex();dex()}},60000)}
 if(v==='macro'){board();week()}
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
