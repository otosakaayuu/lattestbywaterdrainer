import calendar, html, json, re, struct, sys, time, zlib
from datetime import datetime, timezone, timedelta
from pathlib import Path
import feedparser, requests

FEEDS = {
    "OpenAI": "https://openai.com/news/rss.xml",
    "Google DeepMind": "https://deepmind.google/blog/rss.xml",
    "Google Research": "https://research.google/blog/rss",
    "Hugging Face": "https://huggingface.co/blog/feed.xml",
    "Mistral": "https://mistral.ai/news/rss",
    "Ars Technica": "https://arstechnica.com/ai/feed/",
    "TechCrunch": "https://techcrunch.com/category/artificial-intelligence/feed/",
    "The Verge": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
    "arXiv": "https://rss.arxiv.org/rss/cs.AI",
}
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

TOPICS = {
    "Model baru": r"\b(introduc\w*|launch\w*|releas\w*|model|gpt|claude|gemini|llama)\b",
    "Agen": r"\bagent\w*",
    "Riset": r"\b(research|paper|benchmark|study|arxiv)\b",
    "Bisnis": r"\b(funding|raises?|valuation|revenue|acqui\w+|ipo|deal)\b",
    "Regulasi & keamanan": r"\b(law|regulat\w+|policy|safety|security|lawsuit|court)\b",
    "Chip & komputasi": r"\b(chips?|gpus?|nvidia|data cent\w+|compute)\b",
}
COMPANIES = ["OpenAI", "Anthropic", "Google", "Meta", "Microsoft", "Nvidia", "Apple", "Mistral", "DeepSeek", "xAI"]

def topics(i):
    text = f"{i[2]} {i[4]}"
    found = [t for t, p in TOPICS.items() if re.search(p, text, re.I)]
    if i[1] == "arXiv" and "Riset" not in found:
        found.append("Riset")
    return found or ["Lainnya"]

def link(i):
    return f'<a href="{html.escape(i[3])}" target="_blank" rel="noopener">{html.escape(i[2])}</a>'

def card(i):
    ts, src, title, url, text, img = i
    esc = html.escape
    d = datetime.fromtimestamp(ts, WIB)
    pic = f'<img src="{esc(img)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">' if img else ""
    tags = topics(i)
    hue = zlib.crc32(src.encode()) % 360
    pic = f'<div class="cover" style="--h:{hue}"><span>{esc(src)}</span>{pic}</div>'
    return (f'<article data-s="{esc(src)}" data-g="{esc("|".join(tags))}" data-u="{esc(url)}" data-t="{ts}">{pic}'
            f'<small>{esc(src)}, {d:%d/%m %H:%M} <b></b></small><h3>{link(i)}</h3><p>{esc(text)}</p>'
            f'<footer><span>{esc(", ".join(tags))}</span><button class="save">Simpan</button></footer></article>')

def digest(items):
    days = {}
    for i in items:
        days.setdefault(datetime.fromtimestamp(i[0], WIB).date(), []).append(i)
    out = []
    for n, (day, news) in enumerate(sorted(days.items(), reverse=True)[:7]):
        groups = {}
        for i in news:
            groups.setdefault(topics(i)[0], []).append(i)
        body = "".join(
            f"<h4>{html.escape(t)} ({len(g)})</h4><ul>" + "".join(f"<li>{link(i)}</li>" for i in g[:4]) + "</ul>"
            for t, g in sorted(groups.items(), key=lambda x: -len(x[1])))
        out.append(f'<details {"open" if n == 0 else ""}><summary>{day:%d/%m/%Y}: {len(news)} berita</summary>{body}</details>')
    return "".join(out)

def bars(title, counts):
    top = max(counts.values(), default=0) or 1
    rows = "".join(f'<div class="bar"><span>{html.escape(k)}</span><i style="width:{v/top*45:.0f}%"></i>{v}</div>'
                   for k, v in sorted(counts.items(), key=lambda x: -x[1]) if v)
    return f"<section><h3>{title}</h3>{rows}</section>"

def trends(items):
    week = [i for i in items if i[0] > time.time() - 7 * 86400]
    t = {k: sum(k in topics(i) for i in week) for k in TOPICS}
    c = {k: sum(bool(re.search(rf"\b{k}\b", f"{i[2]} {i[4]}", re.I)) for i in week) for k in COMPANIES}
    return ("<p>Jumlah berita 7 hari terakhir dari yang tersedia di feed.</p>"
            + bars("Topik", t) + bars("Perusahaan yang disebut", c))

PAGE = """<!doctype html><html lang="id"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Arus AI</title><link rel="manifest" href="manifest.json"><link rel="apple-touch-icon" href="icon-192.png">
<meta name="theme-color" content="#2b2fd4">
<style>
:root{color-scheme:light dark;--bg:light-dark(#eef0f8,#0e1022);--card:light-dark(#fff,#191c35);--fg:light-dark(#14163a,#e9eaff);--dim:light-dark(#5a5d7e,#a3a6c8);--a:light-dark(#2b2fd4,#9da1ff)}
*{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--fg);font:1rem/1.5 system-ui,sans-serif}
header{background:#2b2fd4;color:#fff;padding:1rem max(1rem,calc(50% - 35rem))} h1{margin:0;font:800 clamp(2.2rem,8vw,4rem)/1.1 Georgia,serif}
.wrap{max-width:72rem;margin:auto;padding:0 1rem 2rem}
.tabs{position:sticky;top:0;background:var(--bg);padding:.6rem 0;z-index:1}
button,input,select{font:inherit;color:var(--fg);background:var(--card);border:1px solid var(--dim);border-radius:2rem;padding:.35rem .8rem;cursor:pointer}
.row{display:flex;gap:.4rem;overflow-x:auto;padding-bottom:.4rem} .row button{white-space:nowrap}
input{flex:1;min-width:0;cursor:text} [aria-pressed=true]{background:var(--a);color:var(--bg)}
main{display:grid;grid-template-columns:repeat(auto-fill,minmax(17rem,1fr));gap:1rem}
article,details,section{background:var(--card);padding:1rem;border-radius:.6rem;overflow-wrap:anywhere}
article{display:flex;flex-direction:column} article img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:.4rem;margin-bottom:.6rem}
article.lead{grid-column:1/-1;border-top:5px solid var(--a)} .lead img{max-height:24rem} .lead h3{font-size:clamp(1.5rem,4vw,2.4rem)}
h3{font:700 1.2rem/1.3 Georgia,serif;margin:.3rem 0} a{color:inherit;text-decoration:none} a:hover{color:var(--a);text-decoration:underline}
small,p,footer span{color:var(--dim)} b{color:var(--a)} footer{margin-top:auto;display:flex;justify-content:space-between;align-items:center;gap:.5rem;font-size:.85rem}
details,section{margin-bottom:1rem} summary{font-weight:700;cursor:pointer}
.bar{display:flex;gap:.5rem;align-items:center;margin:.3rem 0} .bar span{width:11rem;flex:none} .bar i{height:1rem;background:var(--a);border-radius:3px}
[hidden]{display:none!important}
.wrap{max-width:80rem} header{background:linear-gradient(120deg,#1b1e9e,#2b2fd4 55%,#8b2fc9)}
.tick{overflow:hidden;white-space:nowrap;background:var(--card);padding:.5rem 0} .tick div{display:inline-block;animation:t 90s linear infinite}
.tick a{margin-right:2.5rem} .tick:hover div,.tick:focus-within div{animation-play-state:paused}
@keyframes t{to{transform:translateX(-50%)}} @media(prefers-reduced-motion:reduce){.tick{overflow-x:auto}.tick div{animation:none}}
.cols{display:grid;grid-template-columns:minmax(0,1fr) 20rem;gap:1.2rem;margin-top:.6rem} aside li{margin-bottom:.7rem} aside li small{display:block} aside ol{padding-left:1.2rem}
@media(max-width:60rem){.cols{grid-template-columns:minmax(0,1fr)}}
.cover{position:relative;aspect-ratio:16/9;border-radius:.4rem;overflow:hidden;background:linear-gradient(135deg,hsl(var(--h) 65% 35%),hsl(calc(var(--h) + 60) 70% 50%));display:grid;place-items:center;color:#fff;font:700 1.4rem Georgia,serif;margin-bottom:.6rem;cursor:pointer}
.cover img{position:absolute;inset:0;height:100%;margin:0} .lead .cover{max-height:24rem;width:100%}
article.read h3{color:var(--dim)} .kw{margin:0 .3rem .3rem 0} .tools{align-items:center;justify-content:flex-end} #count{margin-right:auto;color:var(--dim)}
main.list{grid-template-columns:1fr} .list .cover,.list article p{display:none} #more{display:block;margin:1rem auto}
dialog{max-width:36rem;width:92%;border:0;border-radius:.8rem;background:var(--card);color:var(--fg);padding:1.2rem} dialog::backdrop{background:#000a} dialog .cover img{position:absolute}
:root[data-t=dark]{color-scheme:dark} :root[data-t=light]{color-scheme:light}
</style>
<header><h1>Arus AI</h1>Apa yang terjadi di dunia AI. Diperbarui @@TIME@@ WIB</header>
<div class="tick"><div>@@TICK@@</div></div>
<div class="wrap">
<div class="tabs row"><button data-v="home">Beranda</button><button data-v="digest">Rangkuman harian</button><button data-v="trend">Tren</button><button data-v="saved">Disimpan</button></div>
<div id="filters"><div class="row"><input id="q" type="search" placeholder="Cari berita" aria-label="Cari berita"><select id="src" aria-label="Sumber">@@SRC@@</select></div>
<div class="row" id="topics">@@TOPICS@@</div></div>
<p id="empty" hidden>Belum ada berita di sini. Ubah filter, atau tekan Simpan pada sebuah berita.</p>
<div class="cols"><div>
<div class="row tools"><span id="count"></span><button id="unread">Belum dibaca</button><button id="layout">Tampilan daftar</button><button id="theme">Gelap / terang</button></div>
<main>@@CARDS@@</main><button id="more">Muat lebih banyak</button><div id="digest" hidden>@@DIGEST@@</div><div id="trend" hidden>@@TREND@@</div></div><aside>@@SIDE@@</aside></div>
<dialog id="dlg"></dialog>
</div>
<script>
const $=s=>[...document.querySelectorAll(s)],id=x=>document.getElementById(x);
let view='home',topic='Semua',saved=[];
try{saved=JSON.parse(localStorage.getItem('saved'))||[]}catch(e){}
function show(){
 const list=view==='home'||view==='saved',k=id('q').value.toLowerCase(),s=id('src').value;
 let first=true,n=0;
 $('article').forEach(a=>{
  const on=saved.includes(a.dataset.u);
  a.querySelector('.save').textContent=on?'Tersimpan':'Simpan';
  a.hidden=!((view!=='saved'||on)&&(!s||a.dataset.s===s)&&(topic==='Semua'||a.dataset.g.split('|').includes(topic))&&a.textContent.toLowerCase().includes(k));
  a.classList.toggle('lead',!a.hidden&&first);
  if(!a.hidden){first=false;n++}
 });
 $('main')[0].hidden=id('filters').hidden=!list;
 id('digest').hidden=view!=='digest';id('trend').hidden=view!=='trend';
 id('empty').hidden=!list||n>0;
 $('[data-v]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.v===view));
 $('#topics button').forEach(b=>b.setAttribute('aria-pressed',b.textContent===topic));
}
$('[data-v]').forEach(b=>b.onclick=()=>{view=b.dataset.v;show()});
$('#topics button').forEach(b=>b.onclick=()=>{topic=b.textContent;show()});
$('.save').forEach(b=>b.onclick=()=>{
 const u=b.closest('article').dataset.u;
 saved=saved.includes(u)?saved.filter(x=>x!==u):[...saved,u];
 try{localStorage.setItem('saved',JSON.stringify(saved))}catch(e){}
 show();
});
$('article').forEach(a=>{if(Date.now()/1000-a.dataset.t<86400)a.querySelector('b').textContent='Baru'});
id('q').oninput=id('src').onchange=show;show();
let read=[],limit=24,onlyNew=false;
const get=k=>{try{return localStorage.getItem(k)}catch(e){return null}},put=(k,v)=>{try{localStorage.setItem(k,v)}catch(e){}};
try{read=JSON.parse(get('read'))||[]}catch(e){}
if(get('theme'))document.documentElement.dataset.t=get('theme');
const base=show;
show=()=>{base();let n=0;
 $('article').forEach(a=>{const r=read.includes(a.dataset.u);a.classList.toggle('read',r);if(onlyNew&&r)a.hidden=true;
  if(!a.hidden&&++n>limit)a.hidden=true});
 $('article').forEach(a=>a.classList.remove('lead'));const l=$('article').find(a=>!a.hidden);if(l)l.classList.add('lead');
 id('count').textContent=n+' berita';id('more').hidden=n<=limit||!(view==='home'||view==='saved');
 document.querySelector('.tools').hidden=!(view==='home'||view==='saved');
 id('unread').setAttribute('aria-pressed',onlyNew);
};
const mark=u=>{if(!read.includes(u)){read=[...read,u].slice(-500);put('read',JSON.stringify(read))}};
$('article').forEach(a=>{
 const u=a.dataset.u,h=(Date.now()/1000-a.dataset.t)/3600;
 a.querySelector('small').append(h<1?' (baru saja)':h<24?` (${h|0} jam lalu)`:` (${h/24|0} hari lalu)`);
 const sh=document.createElement('button');sh.textContent='Bagikan';
 sh.onclick=async()=>{try{if(navigator.share)await navigator.share({url:u,title:a.querySelector('h3').textContent});else{await navigator.clipboard.writeText(u);sh.textContent='Link disalin'}}catch(e){}};
 a.querySelector('footer').append(sh);
 a.querySelector('h3 a').addEventListener('click',()=>{mark(u);show()});
 a.querySelector('.cover').onclick=()=>{
  const d=id('dlg'),x=document.createElement('button');x.textContent='Tutup';x.onclick=()=>d.close();
  d.replaceChildren(...['.cover','small','h3','p'].map(q=>a.querySelector(q).cloneNode(true)),Object.assign(a.querySelector('h3 a').cloneNode(),{textContent:'Baca di sumber asli'}),document.createElement('br'),x);
  mark(u);d.showModal();show();
 };
});
$('.kw').forEach(b=>b.onclick=()=>{view='home';topic='Semua';id('src').value='';id('q').value=b.textContent;limit=24;show();scrollTo(0,0)});
id('more').onclick=()=>{limit+=24;show()};
id('unread').onclick=()=>{onlyNew=!onlyNew;show()};
id('layout').onclick=()=>{const l=$('main')[0].classList.toggle('list');id('layout').textContent=l?'Tampilan kartu':'Tampilan daftar'};
id('theme').onclick=()=>{const r=document.documentElement,d=r.dataset.t?r.dataset.t==='dark':matchMedia('(prefers-color-scheme: dark)').matches;r.dataset.t=d?'light':'dark';put('theme',r.dataset.t)};
addEventListener('keydown',e=>{if(e.key==='/'&&document.activeElement!==id('q')){e.preventDefault();id('q').focus()}});
show();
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

def render(items, failed):
    stamp = f"{datetime.now(WIB):%d/%m/%Y %H:%M}" + (f" (gagal: {', '.join(failed)})" if failed else "")
    parts = {
        "TIME": stamp,
        "SRC": '<option value="">Semua sumber</option>' + "".join(f"<option>{html.escape(s)}</option>" for s in FEEDS),
        "TOPICS": "".join(f"<button>{html.escape(t)}</button>" for t in ["Semua", *TOPICS, "Lainnya"]),
        "CARDS": "".join(card(i) for i in items),
        "DIGEST": digest(items),
        "TREND": trends(items),
        "SIDE": side(items),
        "TICK": " ".join(link(i) for i in items[:8]),
    }
    return re.sub(r"@@(\w+)@@", lambda m: parts[m[1]], PAGE)

def main():
    items, failed = [], []
    for name, url in FEEDS.items():
        try:
            got = fetch(name, url)
            if not got:
                raise ValueError("kosong")
            items += got[:15] if name == "arXiv" else got
        except Exception as ex:
            print(f"{name}: {ex}", file=sys.stderr)
            failed.append(name)
    if not items:
        sys.exit("Semua feed gagal; situs lama dibiarkan.")
    items.sort(reverse=True)
    out = Path("public")
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(render(items[:200], failed), encoding="utf-8")
    (out / "sw.js").write_text(SW)
    for n in (192, 512):
        (out / f"icon-{n}.png").write_bytes(png(n))
    (out / "manifest.json").write_text(json.dumps({
        "name": "Arus AI", "short_name": "Arus AI", "start_url": "./", "display": "standalone",
        "background_color": "#2b2fd4", "theme_color": "#2b2fd4",
        "icons": [{"src": f"icon-{n}.png", "sizes": f"{n}x{n}", "type": "image/png"} for n in (192, 512)]}))
    print(f"{len(items[:200])} berita ditulis")

if __name__ == "__main__":
    main()
