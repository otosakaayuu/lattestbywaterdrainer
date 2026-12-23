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

def fetch(name, url):
    r = requests.get(url, timeout=30, headers={"User-Agent": "ai-news-reader/1.0"})
    r.raise_for_status()
    items = []
    for e in feedparser.parse(r.content).entries[:30]:
        t = e.get("published_parsed") or e.get("updated_parsed")
        link = e.get("link", "")
        if t and link.startswith("http"):
            title = html.unescape(re.sub(r"<[^>]+>", "", e.get("title", ""))).strip()
            items.append((calendar.timegm(t), name, title, link))
    return items

def render(items, failed):
    esc = html.escape
    out, day = [], None
    for ts, src, title, link in items:
        d = datetime.fromtimestamp(ts, WIB)
        if d.date() != day:
            day = d.date()
            out.append(f"<h2>{d:%d/%m/%Y}</h2>")
        out.append(f'<article data-s="{esc(src)}"><time>{d:%H:%M}</time><div>'
                   f'<a href="{esc(link)}" rel="noopener">{esc(title)}</a><small>{esc(src)}</small></div></article>')
    buttons = "".join(f"<button>{esc(s)}</button>" for s in ["Semua", *FEEDS])
    note = f"<p>Gagal diambil: {esc(', '.join(failed))}</p>" if failed else ""
    return f"""<!doctype html><html lang="id"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kabar AI</title>
<style>
:root{{color-scheme:light dark;--bg:light-dark(#f3f6fb,#101a2e);--fg:light-dark(#14213d,#e6edf8);--dim:light-dark(#56627a,#9aa8c2);--a:light-dark(#1d4ed8,#8fb4ff)}}
body{{margin:0 auto;max-width:44rem;padding:1.5rem 1rem;background:var(--bg);color:var(--fg);font:1rem/1.5 system-ui,sans-serif}}
h1{{font-size:2.5rem;margin:0}} h2{{font-size:1rem;border-bottom:2px solid var(--fg);margin-top:2rem}}
p,small,time{{color:var(--dim)}} small{{display:block}} a{{color:var(--fg);text-decoration:none;font-weight:600}} a:hover{{color:var(--a);text-decoration:underline}}
article{{display:grid;grid-template-columns:3.5rem 1fr;margin:1rem 0}} [hidden]{{display:none}}
button{{font:inherit;margin:0 .4rem .4rem 0;padding:.3rem .7rem;border:1px solid var(--dim);background:none;color:var(--fg);cursor:pointer}}
button[aria-pressed=true]{{background:var(--fg);color:var(--bg)}}
</style>
<h1>Kabar AI</h1><p>Diperbarui {datetime.now(WIB):%d/%m/%Y %H:%M} WIB</p>{note}
<nav>{buttons}</nav>
{''.join(out)}
<script>
const b=[...document.querySelectorAll('button')];
function pick(x){{b.forEach(y=>y.setAttribute('aria-pressed',y===x));
document.querySelectorAll('article').forEach(a=>a.hidden=x.textContent!=='Semua'&&a.dataset.s!==x.textContent);}}
b.forEach(x=>x.onclick=()=>pick(x));pick(b[0]);
</script>"""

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
