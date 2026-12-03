"""Build the static site from content/posts/*.json into _site/."""
import html
import json
import re
import shutil
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POSTS_DIR = ROOT / "content" / "posts"
OUT = ROOT / "_site"
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
BASE = CONFIG["site_url"].rstrip("/")
e = html.escape


def topic_slug(t):
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")


CSS = """
:root{--ink:#1d2433;--muted:#5d6678;--line:#e3e6ec;--bg:#fbfaf7;--accent:#b4442c;--card:#fff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:17px/1.65 Georgia,"Times New Roman",serif}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
.wrap{max-width:760px;margin:0 auto;padding:0 22px}
header.site{border-bottom:1px solid var(--line);padding:22px 0;margin-bottom:34px}
header.site a.brand{font:600 20px/1.2 system-ui,-apple-system,sans-serif;color:var(--ink)}
header.site p{margin:4px 0 0;color:var(--muted);font:14px/1.4 system-ui,sans-serif}
nav.topics{margin:12px 0 0;display:flex;flex-wrap:wrap;gap:8px}
nav.topics a,.chip{font:13px/1 system-ui,sans-serif;border:1px solid var(--line);border-radius:99px;
padding:6px 11px;background:var(--card);color:var(--ink)}
h1{font-size:32px;line-height:1.25;margin:0 0 10px}h2{font:600 15px/1.3 system-ui,sans-serif;
text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin:38px 0 12px}
.meta{color:var(--muted);font:14px/1.5 system-ui,sans-serif;margin-bottom:26px}
ul.posts{list-style:none;padding:0;margin:0}ul.posts li{padding:18px 0;border-bottom:1px solid var(--line)}
ul.posts .t{font-size:20px}ul.posts .d{color:var(--muted);font-size:15px;margin-top:4px}
ul.posts .m{color:var(--muted);font:13px/1.4 system-ui,sans-serif;margin-top:6px}
.points li{margin-bottom:6px}
table.gloss{border-collapse:collapse;width:100%;font-size:15px}
table.gloss td{border-bottom:1px solid var(--line);padding:8px 6px}
.source{background:var(--card);border:1px solid var(--line);border-left:3px solid var(--accent);
padding:14px 16px;margin-top:34px;font:14px/1.5 system-ui,sans-serif}
.note{color:var(--muted);font:13px/1.5 system-ui,sans-serif;margin-top:14px}
footer{margin:60px 0 30px;color:var(--muted);font:13px/1.5 system-ui,sans-serif}
"""


def page(title, desc, path, body, extra_head=""):
    url = f"{BASE}/{path}"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(url)}">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(url)}"><meta property="og:type" content="website">
<link rel="stylesheet" href="{BASE}/style.css">{extra_head}
</head><body><div class="wrap">
<header class="site"><a class="brand" href="{BASE}/">{e(CONFIG['site_title'])}</a>
<p>{e(CONFIG['site_tagline'])}</p></header>
{body}
<footer>English summaries are generated with AI assistance from the author's Korean-language notes
and linked to each original post. Please consult the original for full detail.<br>
&copy; {e(CONFIG['author_name'])}</footer>
</div></body></html>"""


def post_list(posts):
    rows = []
    for p in posts:
        topics = " · ".join(e(t) for t in p.get("topics", []))
        rows.append(f'<li><a class="t" href="{BASE}/posts/{p["slug"]}/">{e(p["title_en"])}</a>'
                    f'<div class="d">{e(p.get("description", ""))}</div>'
                    f'<div class="m">{e(p["date"])} · {topics}</div></li>')
    return '<ul class="posts">' + "".join(rows) + "</ul>"


def main():
    posts = [json.loads(f.read_text(encoding="utf-8")) for f in POSTS_DIR.glob("*.json")]
    posts.sort(key=lambda p: p["date"], reverse=True)
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    (OUT / "style.css").write_text(CSS, encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")

    by_topic = defaultdict(list)
    for p in posts:
        for t in p.get("topics", []):
            by_topic[t].append(p)
    topic_nav = '<nav class="topics">' + "".join(
        f'<a href="{BASE}/topics/{topic_slug(t)}/">{e(t)} ({len(ps)})</a>'
        for t, ps in sorted(by_topic.items())) + "</nav>"

    urls = [""]
    # home
    body = (f"<h1>{e(CONFIG['site_title'])}</h1><div class='meta'>{len(posts)} notes</div>"
            f"<h2>Topics</h2>{topic_nav}<h2>Latest</h2>{post_list(posts)}"
            if posts else "<h1>Coming soon</h1><p>No posts yet.</p>")
    (OUT / "index.html").write_text(page(CONFIG["site_title"], CONFIG["site_tagline"], "", body), encoding="utf-8")

    # topics
    for t, ps in by_topic.items():
        path = f"topics/{topic_slug(t)}/"
        d = OUT / path
        d.mkdir(parents=True)
        body = f"<h1>{e(t)}</h1><div class='meta'>{len(ps)} notes</div>{post_list(ps)}"
        (d / "index.html").write_text(page(f"{t} | {CONFIG['site_title']}",
                                           f"Notes on {t} in Korean cultural policy.", path, body), encoding="utf-8")
        urls.append(path)

    # posts
    for p in posts:
        path = f"posts/{p['slug']}/"
        d = OUT / path
        d.mkdir(parents=True)
        summary = "".join(f"<p>{e(x)}</p>" for x in p.get("summary", []))
        points = "".join(f"<li>{e(x)}</li>" for x in p.get("key_points", []))
        gloss = "".join(f"<tr><td>{e(g.get('en', ''))}</td><td lang='ko'>{e(g.get('ko', ''))}</td></tr>"
                        for g in p.get("glossary", []))
        chips = " ".join(f'<a class="chip" href="{BASE}/topics/{topic_slug(t)}/">{e(t)}</a>'
                         for t in p.get("topics", []))
        body = f"""<article><h1>{e(p['title_en'])}</h1>
<div class="meta">Original post: {e(p['date'])} · {chips}</div>
{summary}
{'<h2>Key points</h2><ul class="points">' + points + '</ul>' if points else ''}
{'<h2>Glossary</h2><table class="gloss">' + gloss + '</table>' if gloss else ''}
<div class="source">Original (Korean): <a href="{e(p['source_url'])}" lang="ko" rel="noopener">{e(p['title_ko'])}</a></div>
<p class="note">This page is an AI-assisted English summary of the original Korean post and may omit detail.</p>
</article>"""
        ld = json.dumps({
            "@context": "https://schema.org", "@type": "Article",
            "headline": p["title_en"], "description": p.get("description", ""),
            "datePublished": p["date"], "inLanguage": "en",
            "author": {"@type": "Person", "name": CONFIG["author_name"]},
            "isBasedOn": p["source_url"], "url": f"{BASE}/{path}",
        }, ensure_ascii=False).replace("</", "<\\/")
        head = f'\n<script type="application/ld+json">{ld}</script>'
        (d / "index.html").write_text(page(f"{p['title_en']} | {CONFIG['site_title']}",
                                           p.get("description", ""), path, body, head), encoding="utf-8")
        urls.append(path)

    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<url><loc>{e(BASE + '/' + u)}</loc></url>" for u in urls) + "</urlset>\n", encoding="utf-8")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE}/sitemap.xml\n", encoding="utf-8")
    print(f"Built {len(posts)} posts, {len(by_topic)} topics -> _site/")


if __name__ == "__main__":
    main()
