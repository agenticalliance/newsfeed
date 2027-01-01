#!/usr/bin/env python3
"""Agentic Alliance newsfeed collector.

Reads the sources in feeds.json, keeps each new item's headline, link, date and
source (never article text), and appends them to data/YYYY-MM-DD.jsonl, one file
per day collected. Then rebuilds index.html, a local page showing the items by
day, week and month.

Usage:  python3 collect.py                 collect, then rebuild the page
        python3 collect.py --html          rebuild the page only
        python3 collect.py --data DIR      keep the daily files in DIR (default: ./data beside this script)
        python3 collect.py --out FILE      write the page to FILE (default: ./index.html beside this script)
        python3 collect.py --prune         delete daily files too old to be shown (used by the website build)
Set GITHUB_TOKEN to raise the GitHub search limit. Standard library only.
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = ROOT / "index.html"
USER_AGENT = "aa-newsfeed/0.1 (feed reader)"
TIMEOUT = 30
MAX_AGE_DAYS = 31        # ignore items published longer ago than this
DEFAULT_MAX = 40         # newest items taken from one feed per run
AI_TITLE = re.compile(
    r"\b(AI|AGI|LLMs?|GPT|ChatGPT|Claude|Gemini|OpenAI|Anthropic|DeepMind|Mistral|Llama|"
    r"agents?|agentic|MCP|machine learning|neural|transformers?|diffusion|Codex|Copilot|"
    r"Hugging ?Face|DeepSeek|Qwen|Nvidia|inference|prompts?|alignment|superintelligence)\b", re.I)
PRERELEASE = re.compile(r"(alpha|beta|nightly|canary|preview|\brc\b|-rc|\.dev|a\d+$|b\d+$|rc\d+)", re.I)
NOW = datetime.now(timezone.utc)

# Topic pages in the viewer. An item gets every topic whose pattern matches its
# headline; rules are applied when index.html is built, so they can be changed freely.
TOPICS = [
    ("Agents", r"\bagents?\b|agentic|multi-agent|orchestrat|autonomous|harness|swarm|computer use"),
    ("Coding", r"\bcod(e|ing)\b|codex|claude code|cursor|copilot|developer|programming|software engineering|"
               r"\bIDE\b|\bgit\b|repositor|pull request|vibe cod|compiler|\brust\b|python"),
    ("MCP & protocols", r"\bMCP\b|model context protocol|\bA2A\b|protocol|AG-UI|\bskills?\b"),
    ("Models", r"\bmodels?\b|\bLLMs?\b|GPT-?\d|\bgrok\b|qwen|llama|gemini|deepseek|mistral|\bopus\b|sonnet|"
               r"benchmark|leaderboard|open[- ]weights?|inference|fine-?tun|multimodal|diffusion|\bTTS\b"),
    ("Safety & security", r"safety|alignment|securit|hack|vulnerab|malware|jailbreak|injection|privacy|\bleak|"
                          r"breach|spyware|decepti|guardrail|attack|fraud|cryptograph|encryption|misuse"),
    ("Policy & law", r"\blaws?\b|\bbill\b|regulat|court|lawsuit|class action|\bFCC\b|\bEU\b|congress|"
                     r"white house|trump|\bbans?\b|outlaw|copyright|government|policy|\bsu(e|es|ed|ing)\b|legislat"),
    ("Business", r"funding|raises|valuation|revenue|\bIPO\b|acqui|billion|\$\d|startup|hedge fund|investor|"
                 r"\bmarket\b|earnings|layoff|lost more money|contract"),
    ("Compute", r"nvidia|\bchips?\b|\bGPUs?\b|data ?cent|compute|semiconductor|TSMC|energy|electricity|satellite"),
]
TOPICS = [(name, re.compile(pattern, re.I)) for name, pattern in TOPICS]


def topics_for(item):
    found = [name for name, rx in TOPICS if rx.search(item["title"])]
    if item["category"] == "Papers":
        found.append("Research")
    if item["category"] == "Releases":
        found.append("Releases")
    return found or ["Other"]


def fetch(url):
    headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        body = resp.read()
    if body[:2] == b"\x1f\x8b":
        body = gzip.decompress(body)
    return body


def parse_date(text):
    """Return an aware UTC datetime, or None."""
    if not text:
        return None
    text = text.strip()
    try:
        d = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc)


def local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def child_text(node, *names):
    for child in node:
        if local(child.tag) in names and child.text and child.text.strip():
            return child.text.strip()
    return None


def read_rss(feed):
    """RSS 2.0, RDF and Atom."""
    root = ET.fromstring(fetch(feed["url"]))
    out = []
    for node in root.iter():
        if local(node.tag) not in ("item", "entry"):
            continue
        if child_text(node, "announce_type") not in (None, "new"):
            continue  # arXiv: skip cross-lists and replacements
        title = child_text(node, "title")
        link = child_text(node, "link")
        if not link:
            links = [c for c in node if local(c.tag) == "link" and c.get("href")]
            alt = [c for c in links if c.get("rel") in (None, "alternate")]
            link = (alt or links)[0].get("href") if links else None
        if not link:
            link = child_text(node, "guid", "id")
        if not title or not link or not link.startswith("http"):
            continue
        date = parse_date(child_text(node, "pubDate", "published", "date", "updated"))
        out.append({"title": " ".join(title.split()), "url": link, "published": date})
    return out


def read_hn(feed):
    since = int(time.time()) - 7 * 86400
    query = urllib.parse.urlencode({
        "tags": "story", "hitsPerPage": 1000,
        "numericFilters": f"created_at_i>{since},points>{feed.get('min_points', 100)}"})
    hits = json.loads(fetch("https://hn.algolia.com/api/v1/search?" + query))["hits"]
    out = []
    for h in hits:
        if not h.get("title") or not AI_TITLE.search(h["title"]):
            continue
        discussion = f"https://news.ycombinator.com/item?id={h['objectID']}"
        out.append({"title": h["title"], "url": h.get("url") or discussion, "discussion": discussion,
                    "published": parse_date(h["created_at"]), "score": h.get("points", 0)})
    return out


def read_hf_papers(feed):
    out = []
    for item in json.loads(fetch(feed["url"])):
        paper = item.get("paper") or {}
        if not paper.get("id"):
            continue
        out.append({"title": " ".join((item.get("title") or paper.get("title") or "").split()),
                    "url": f"https://huggingface.co/papers/{paper['id']}",
                    "published": parse_date(item.get("publishedAt")), "score": paper.get("upvotes", 0)})
    return out


def read_github_search(feed):
    since = (NOW - timedelta(days=7)).strftime("%Y-%m-%d")
    seen, out = set(), []
    for topic in feed["topics"]:
        url = ("https://api.github.com/search/repositories?q=topic:%s+created:%%3E%s"
               "&sort=stars&order=desc&per_page=50" % (topic, since))
        for repo in json.loads(fetch(url)).get("items", []):
            if repo["id"] in seen or repo["stargazers_count"] < feed.get("min_stars", 0):
                continue
            seen.add(repo["id"])
            desc = " ".join((repo.get("description") or "").split())[:140]
            out.append({"title": repo["full_name"] + (f": {desc}" if desc else ""), "url": repo["html_url"],
                        "published": parse_date(repo["created_at"]), "score": repo["stargazers_count"]})
        time.sleep(2)  # stay well inside the unauthenticated search limit
    return out


READERS = {"rss": read_rss, "hn": read_hn, "hf_papers": read_hf_papers, "github_search": read_github_search}


def collect_one(feed):
    """Return (feed, items, error)."""
    try:
        items = READERS[feed.get("type", "rss")](feed)
    except Exception as exc:  # one bad feed must not stop the run
        return feed, [], f"{type(exc).__name__}: {exc}"[:160]
    cutoff = NOW - timedelta(days=MAX_AGE_DAYS)
    kept = []
    for it in items:
        if it["published"] and it["published"] < cutoff:
            continue
        if feed.get("ai_only") and not AI_TITLE.search(it["title"]):
            continue
        if feed.get("stable_only") and PRERELEASE.search(it["title"] + " " + it["url"]):
            continue
        kept.append(it)
    kept.sort(key=lambda it: it["published"] or NOW, reverse=True)
    return feed, kept[: feed.get("max", DEFAULT_MAX)], None


def load_items():
    items = []
    for path in sorted(DATA.glob("20*.jsonl")):
        with path.open(encoding="utf-8") as fh:
            items.extend(json.loads(line) for line in fh if line.strip())
    return items


def collect():
    feeds = json.loads((ROOT / "feeds.json").read_text(encoding="utf-8"))["feeds"]
    DATA.mkdir(parents=True, exist_ok=True)
    known = {it["id"]: it for it in load_items()}
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(collect_one, feeds))

    stamp = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")
    fresh, status = [], []
    for feed, items, error in results:
        added = 0
        for it in items:
            item_id = hashlib.sha1(it["url"].encode()).hexdigest()[:16]
            if item_id in known:
                continue
            record = {"id": item_id, "title": it["title"], "url": it["url"],
                      "published": (it["published"] or NOW).strftime("%Y-%m-%dT%H:%M:%SZ"),
                      "source": feed["name"], "category": feed["category"], "collected": stamp}
            for extra in ("score", "discussion"):
                if it.get(extra):
                    record[extra] = it[extra]
            known[item_id] = record
            fresh.append(record)
            added += 1
        newest = max((it["published"] for it in items if it["published"]), default=None)
        status.append({"source": feed["name"], "category": feed["category"], "ok": error is None,
                       "error": error, "seen": len(items), "new": added,
                       "newest": newest.strftime("%Y-%m-%d") if newest else None})

    if fresh:
        with (DATA / f"{NOW.astimezone():%Y-%m-%d}.jsonl").open("a", encoding="utf-8") as fh:
            for record in fresh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    (DATA / "status.json").write_text(json.dumps({"run": stamp, "feeds": status}, indent=1), encoding="utf-8")

    failed = [s for s in status if not s["ok"]]
    quiet = [s for s in status if s["ok"] and s["seen"] == 0]
    print(f"{stamp}: {len(fresh)} new items from {len(feeds) - len(failed)} of {len(feeds)} feeds")
    for s in failed:
        print(f"  FAILED  {s['source']}: {s['error']}")
    for s in quiet:
        print(f"  empty   {s['source']} (nothing in the last {MAX_AGE_DAYS} days)")
    return len(failed)


def prune():
    """Delete daily files whose items are all too old to appear on the page."""
    oldest = (NOW - timedelta(days=MAX_AGE_DAYS + 3)).strftime("%Y-%m-%d")
    for path in DATA.glob("20*.jsonl"):
        if path.stem < oldest:
            path.unlink()
            print(f"pruned {path.name}")


def build_html():
    cutoff = (NOW - timedelta(days=MAX_AGE_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    items = [it for it in load_items() if it["published"] >= cutoff]
    items.sort(key=lambda it: it["published"], reverse=True)
    for it in items:
        it["topics"] = topics_for(it)
    picks_path = ROOT / "picks.json"   # optional: [{"url": "...", "note": "why it matters"}]
    picks = json.loads(picks_path.read_text(encoding="utf-8")) if picks_path.exists() else []
    status_path = DATA / "status.json"
    status = json.loads(status_path.read_text(encoding="utf-8")) if status_path.exists() else {"run": None, "feeds": []}
    payload = json.dumps({"items": items, "status": status, "picks": picks,
                          "topics": [name for name, _ in TOPICS] + ["Research", "Releases", "Other"]}, ensure_ascii=False).replace("</", "<\\/")
    page = (ROOT / "template.html").read_text(encoding="utf-8").replace("/*DATA*/null", payload)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(page, encoding="utf-8")
    print(f"{OUT.name} rebuilt with {len(items)} items")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Collect AI news headlines and build the newsfeed page.")
    parser.add_argument("--html", action="store_true", help="rebuild the page without collecting")
    parser.add_argument("--data", type=Path, help="folder for the daily files")
    parser.add_argument("--out", type=Path, help="where to write the page")
    parser.add_argument("--prune", action="store_true", help="delete daily files too old to be shown")
    args = parser.parse_args()
    if args.data:
        DATA = args.data.resolve()
    if args.out:
        OUT = args.out.resolve()
    if not args.html:
        collect()
    if args.prune:
        prune()
    build_html()
    sys.exit(0)
