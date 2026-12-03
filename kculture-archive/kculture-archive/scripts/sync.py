"""Fetch new posts from the Naver blog RSS feed (and the inbox/ folder),
turn each relevant one into an English page with the Claude API,
and save the result as JSON in content/posts/.

Run:  python scripts/sync.py            (needs ANTHROPIC_API_KEY)
      python scripts/sync.py --dry-run  (no API call; writes placeholder pages for testing)
      python scripts/sync.py --feed path/to/local.xml   (read a saved feed file instead)
"""
import argparse
import email.utils
import html
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POSTS_DIR = ROOT / "content" / "posts"
INBOX_DIR = ROOT / "inbox"
DONE_DIR = INBOX_DIR / "done"
STATE_FILE = ROOT / "content" / "state.json"
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))

UA = "Mozilla/5.0 (compatible; kculture-archive/1.0; +https://github.com)"


# ---------- helpers ----------

def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"seen": []}


def save_state(state):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def strip_html(raw):
    raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw or "")
    raw = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", raw)
    raw = re.sub(r"<[^>]+>", " ", raw)
    raw = html.unescape(raw)
    raw = re.sub(r"[ \t ]+", " ", raw)
    return re.sub(r"\n\s*\n+", "\n\n", raw).strip()


def clean_link(link):
    """https://blog.naver.com/id/123456?fromRss=true -> https://blog.naver.com/id/123456"""
    link = (link or "").strip().split("?")[0]
    m = re.search(r"blog\.naver\.com/([^/]+)/(\d+)", link)
    if m:
        return f"https://blog.naver.com/{m.group(1)}/{m.group(2)}"
    m = re.search(r"logNo=(\d+)", link)
    if m:
        return f"https://blog.naver.com/{CONFIG['naver_blog_id']}/{m.group(1)}"
    return link


def post_id_from_link(link):
    m = re.search(r"/(\d+)$", link)
    return m.group(1) if m else re.sub(r"\W+", "-", link)[-40:]


def parse_date(text):
    try:
        return email.utils.parsedate_to_datetime(text).astimezone(timezone.utc).date().isoformat()
    except Exception:
        return datetime.now(timezone.utc).date().isoformat()


# ---------- sources ----------

def read_feed(feed_path=None):
    if feed_path:
        data = Path(feed_path).read_bytes()
    else:
        url = f"https://rss.blog.naver.com/{CONFIG['naver_blog_id']}.xml"
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
    root = ET.fromstring(data)
    keywords = [k.lower() for k in CONFIG["category_keywords"]]
    items = []
    for it in root.iter("item"):
        category = (it.findtext("category") or "").strip()
        if keywords and not any(k in category.lower() for k in keywords):
            continue
        link = clean_link(it.findtext("link") or it.findtext("guid"))
        items.append({
            "id": post_id_from_link(link),
            "title_ko": (it.findtext("title") or "").strip(),
            "source_url": link,
            "category": category,
            "date": parse_date(it.findtext("pubDate") or ""),
            "text_ko": strip_html(it.findtext("description") or ""),
            "tags_ko": [t.strip() for t in (it.findtext("tag") or "").split(",") if t.strip()],
            "origin": "rss",
        })
    return items


def read_inbox():
    """inbox/*.txt  -- line 1: Naver post URL, line 2: date (YYYY-MM-DD, optional),
    line 3: Korean title, rest: Korean body (paste it as-is)."""
    items = []
    for f in sorted(INBOX_DIR.glob("*.txt")):
        lines = f.read_text(encoding="utf-8").splitlines()
        if len(lines) < 3:
            print(f"[inbox] {f.name}: needs URL, date, title, body - skipped")
            continue
        link = clean_link(lines[0])
        date = lines[1].strip() if re.match(r"\d{4}-\d{2}-\d{2}$", lines[1].strip()) else ""
        rest = lines[2:] if date else lines[1:]
        items.append({
            "id": post_id_from_link(link),
            "title_ko": rest[0].strip(),
            "source_url": link,
            "category": "study",
            "date": date or datetime.now(timezone.utc).date().isoformat(),
            "text_ko": "\n".join(rest[1:]).strip(),
            "tags_ko": [],
            "origin": "inbox",
            "_file": f,
        })
    return items


# ---------- Claude ----------

PROMPT = """You are helping a Korean blogger publish English summaries of her Korean-language study notes on Korean cultural policy, for international readers who find them through Google.

Below is one blog post (Korean). {excerpt_note}

Write an English page based ONLY on what the post says. Rules:
- Summarise and explain; do not translate the whole post word for word.
- Do not add facts, figures, dates, laws or names that are not in the post. If something is unclear in the post, leave it out rather than guess.
- Give Korean institutions/terms in English with the Korean in brackets the first time, e.g. "Ministry of Culture, Sports and Tourism (문화체육관광부)".
- Neutral, clear tone suitable for researchers and students abroad.

Return ONLY a JSON object, no other text:
{{
  "on_topic": true or false   // is this post mainly about Korean culture, arts, content industry or cultural policy?
  "title_en": "clear, searchable English title (max 80 chars)",
  "slug": "lowercase-hyphenated-english-slug (max 6 words)",
  "description": "one-sentence meta description (max 155 chars)",
  "summary": ["paragraph 1", "paragraph 2", "..."],   // 2-5 paragraphs
  "key_points": ["short point", "..."],               // 3-6 items
  "glossary": [{{"en": "...", "ko": "..."}}],          // 0-6 Korean terms that appear in the post
  "topics": ["1-3 broad topics, e.g. Content Industry, Regional Culture, Arts Funding, Cultural Diplomacy, Copyright, Heritage, Media Policy"]
}}

Korean title: {title}
Korean body:
{body}
"""


def call_claude(item):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        sys.exit("ANTHROPIC_API_KEY is not set")
    body = item["text_ko"][:30000]
    excerpt_note = ("The feed may contain only the beginning of the post; if the text stops abruptly, "
                    "summarise only what is there.") if item["origin"] == "rss" else ""
    payload = {
        "model": CONFIG["model"],
        "max_tokens": 2500,
        "messages": [{"role": "user", "content": PROMPT.format(
            excerpt_note=excerpt_note, title=item["title_ko"], body=body)}],
    }
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps(payload).encode(),
        headers={"x-api-key": key, "anthropic-version": "2023-06-01",
                 "content-type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        resp = json.loads(r.read())
    text = "".join(b.get("text", "") for b in resp.get("content", []))
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("No JSON in model reply")
    return json.loads(m.group(0))


def fake_result(item):
    return {
        "on_topic": True,
        "title_en": f"[Draft] {item['title_ko']}",
        "slug": f"post-{item['id']}",
        "description": "Placeholder page generated in dry-run mode.",
        "summary": ["This is a placeholder summary generated without calling the API.",
                    item["text_ko"][:200]],
        "key_points": ["Dry-run point one", "Dry-run point two", "Dry-run point three"],
        "glossary": [{"en": "Ministry of Culture, Sports and Tourism", "ko": "문화체육관광부"}],
        "topics": ["Cultural Policy"],
    }


# ---------- main ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--feed")
    args = ap.parse_args()

    POSTS_DIR.mkdir(parents=True, exist_ok=True)
    DONE_DIR.mkdir(parents=True, exist_ok=True)
    state = load_state()
    seen = set(state["seen"])

    items = read_inbox()
    try:
        items += read_feed(args.feed)
    except Exception as e:
        print(f"[rss] could not read feed: {e}")

    new = [i for i in items if i["id"] not in seen]
    print(f"{len(items)} candidate posts, {len(new)} new")
    for item in new[: CONFIG["max_new_posts_per_run"]]:
        if len(item["text_ko"]) < 80:
            print(f"[skip] {item['title_ko']}: almost no text in feed")
            seen.add(item["id"])
            continue
        try:
            result = fake_result(item) if args.dry_run else call_claude(item)
        except Exception as e:
            print(f"[error] {item['title_ko']}: {e}")
            continue
        seen.add(item["id"])
        if CONFIG["skip_off_topic"] and not result.get("on_topic", True):
            print(f"[off-topic] {item['title_ko']}")
        else:
            slug = re.sub(r"[^a-z0-9-]", "", result.get("slug", "").lower())[:60] or f"post-{item['id']}"
            post = {k: v for k, v in item.items() if not k.startswith("_") and k != "text_ko"}
            post.update(result, slug=f"{slug}-{item['id'][-4:]}",
                        generated=datetime.now(timezone.utc).isoformat(timespec="seconds"))
            (POSTS_DIR / f"{item['id']}.json").write_text(
                json.dumps(post, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"[ok] {post['title_en']}")
        if item.get("_file"):
            item["_file"].rename(DONE_DIR / item["_file"].name)

    state["seen"] = sorted(seen)
    save_state(state)


if __name__ == "__main__":
    main()
