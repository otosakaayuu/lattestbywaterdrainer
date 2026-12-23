import calendar, html, re, sys, time
from datetime import datetime, timezone, timedelta
from pathlib import Path
import feedparser, requests

FEEDS = {
    "OpenAI": "https://openai.com/news/rss.xml",
    "Google DeepMind": "https://deepmind.google/blog/rss.xml",
    "Hugging Face": "https://huggingface.co/blog/feed.xml",
    "Ars Technica": "https://arstechnica.com/ai/feed/",
    "TechCrunch": "https://techcrunch.com/category/artificial-intelligence/feed/",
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

def card(item):
    ts, src, title, link, text, img = item
    esc = html.escape
    d = datetime.fromtimestamp(ts, WIB)
    pic = f'<img src="{esc(img)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">' if img else ""
    return (f'<article data-s="{esc(src)}" data-u="{esc(link)}" data-t="{ts}">{pic}'
            f'<small>{esc(src)}, {d:%d/%m %H:%M} <b></b></small>'
            f'<h2><a href="{esc(link)}" target="_blank" rel="noopener">{esc(title)}</a></h2>'
            f'<p>{esc(text)}</p><button class="save">Simpan</button></article>')

PAGE = """<!doctype html><html lang="id"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kabar AI</title>
<style>
:root{color-scheme:light dark;--bg:light-dark(#eef2f8,#0f1728);--card:light-dark(#fff,#18233a);--fg:light-dark(#111c33,#e8eefa);--dim:light-dark(#566079,#9ba9c4);--a:light-dark(#c2185b,#ff7aae)}
*{box-sizing:border-box} body{margin:0 auto;max-width:70rem;padding:1rem;background:var(--bg);color:var(--fg);font:1rem/1.5 system-ui,sans-serif}
header{border-bottom:4px solid var(--fg);margin-bottom:1rem} h1{font:900 clamp(2.5rem,9vw,5rem)/1 Georgia,serif;margin:0}
input,button{font:inherit;color:var(--fg);background:var(--card);border:1px solid var(--dim);border-radius:4px;padding:.4rem .8rem;cursor:pointer}
input{width:100%;margin-bottom:.6rem;cursor:text} nav button{margin:0 .3rem .4rem 0} [aria-pressed=true]{background:var(--fg);color:var(--bg)}
main{display:grid;grid-template-columns:repeat(auto-fill,minmax(17rem,1fr));gap:1rem;margin-top:1rem}
article{background:var(--card);padding:1rem;display:flex;flex-direction:column;align-items:flex-start;overflow-wrap:anywhere}
article img{width:100%;aspect-ratio:16/9;object-fit:cover;margin-bottom:.6rem}
article:first-child{grid-column:1/-1;border-top:4px solid var(--a)} article:first-child img{max-height:24rem} article:first-child h2{font-size:clamp(1.5rem,4vw,2.4rem)}
h2{font:700 1.2rem/1.3 Georgia,serif;margin:.3rem 0} a{color:inherit;text-decoration:none} a:hover{color:var(--a);text-decoration:underline}
small,p{color:var(--dim)} b{color:var(--a)} .save{margin-top:auto;font-size:.85rem} [hidden]{display:none!important}
</style>
<header><h1>Kabar AI</h1><p>Berita AI dari sumber aslinya. Diperbarui @@TIME@@ WIB</p></header>
<input id="q" type="search" placeholder="Cari berita, misalnya: agent" aria-label="Cari berita">
<nav>@@NAV@@</nav><p id="empty" hidden>Tidak ada berita yang cocok.</p>
<main>@@CARDS@@</main>
<script>
const $=s=>[...document.querySelectorAll(s)],q=document.getElementById('q');
let saved=[],src='Semua';
try{saved=JSON.parse(localStorage.getItem('saved'))||[]}catch(e){}
function show(){
 let n=0;const k=q.value.toLowerCase();
 $('article').forEach(a=>{
  const on=saved.includes(a.dataset.u);
  a.querySelector('.save').textContent=on?'Tersimpan':'Simpan';
  a.hidden=!((src==='Semua'||(src==='Disimpan'?on:a.dataset.s===src))&&a.textContent.toLowerCase().includes(k));
  if(!a.hidden)n++;
 });
 $('nav button').forEach(b=>b.setAttribute('aria-pressed',b.textContent===src));
 document.getElementById('empty').hidden=n>0;
}
$('nav button').forEach(b=>b.onclick=()=>{src=b.textContent;show()});
$('.save').forEach(b=>b.onclick=()=>{
 const u=b.parentElement.dataset.u;
 saved=saved.includes(u)?saved.filter(x=>x!==u):[...saved,u];
 try{localStorage.setItem('saved',JSON.stringify(saved))}catch(e){}
 show();
});
$('article').forEach(a=>{if(Date.now()/1000-a.dataset.t<86400)a.querySelector('b').textContent='Baru'});
q.oninput=show;show();
</script>"""

def render(items, failed):
    nav = "".join(f"<button>{html.escape(s)}</button>" for s in ["Semua", *FEEDS, "Disimpan"])
    stamp = f"{datetime.now(WIB):%d/%m/%Y %H:%M}"
    if failed:
        stamp += f" (gagal: {', '.join(failed)})"
    cards = "".join(card(i) for i in items)
    return PAGE.replace("@@TIME@@", stamp).replace("@@NAV@@", nav).replace("@@CARDS@@", cards)

def main():
    items, failed = [], []
    for name, url in FEEDS.items():
        try:
            got = fetch(name, url)
            if not got:
                raise ValueError("kosong")
            items += got
        except Exception as ex:
            print(f"{name}: {ex}", file=sys.stderr)
            failed.append(name)
    if not items:
        sys.exit("Semua feed gagal; situs lama dibiarkan.")
    items.sort(reverse=True)
    Path("public").mkdir(exist_ok=True)
    Path("public/index.html").write_text(render(items[:100], failed), encoding="utf-8")
    print(f"{len(items[:100])} berita ditulis")

if __name__ == "__main__":
    main()
