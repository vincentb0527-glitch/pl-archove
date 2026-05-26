#!/usr/bin/env python3
"""
ParadisLabs archive updater — same format as yan-labs/serenity-aleabitoreddit.

Uses saved Playwright session to scrape tweets, merges with existing archive,
refreshes CSV + ticker_stats. Run from repo root: python update_paradislabs.py

Rate-limit safe: only fetches ~20 most recent tweets, long sleeps between actions.
"""
import sys, site, os, json, csv, re, asyncio
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter, defaultdict

# Ensure playwright is importable
user_site = site.getusersitepackages()
if user_site not in sys.path:
    sys.path.insert(0, user_site)

from playwright.async_api import async_playwright

USER = "ParadisLabs"
HERE = Path(__file__).parent
DATA = HERE / "data"
ARCH = DATA / "paradislabs_tweets.json"
STATE_FILE = Path.home() / "AlphaClaw" / "twitter-signal-processor" / "twitter_state.json"

# Fallback state locations
if not STATE_FILE.exists():
    STATE_FILE = HERE.parent / "twitter-signal-processor" / "twitter_state.json"
if not STATE_FILE.exists():
    STATE_FILE = HERE / "twitter_state.json"

TICK = re.compile(r"\$([A-Za-z]{1,6})\b")


def parse_count(s):
    s = str(s).replace(",", "").strip() if s else "0"
    if "K" in s:
        return int(float(s.replace("K", "")) * 1000)
    if "M" in s:
        return int(float(s.replace("M", "")) * 1000000)
    return int(s) if s.isdigit() else 0


def parse_tweet_time(time_str):
    """Parse Twitter time attribute to ISO format."""
    if not time_str:
        return "", ""
    try:
        dt = datetime.fromisoformat(time_str.replace("Z", "+00:00"))
        iso = dt.isoformat()
        local = dt.strftime("%Y-%m-%d %H:%M")
        return iso, local
    except:
        return time_str, time_str[:16]


def build_tweet_object(tweet_data):
    """Convert scraped data to serenity archive format."""
    text = tweet_data.get("text", "")
    created_iso, created_local = parse_tweet_time(tweet_data.get("time", ""))

    # Extract media URLs
    media = []
    for url in tweet_data.get("media_urls", []):
        media.append({"type": "photo", "url": url, "width": 0, "height": 0})

    return {
        "id": str(tweet_data.get("id", "")),
        "text": text,
        "author": {
            "id": "",
            "name": "Paradis",
            "screenName": USER,
            "profileImageUrl": "",
            "verified": False,
        },
        "metrics": {
            "likes": tweet_data.get("likes", 0),
            "retweets": tweet_data.get("retweets", 0),
            "replies": tweet_data.get("replies", 0),
            "quotes": 0,
            "views": 0,
            "bookmarks": 0,
        },
        "createdAt": "",
        "createdAtISO": created_iso,
        "createdAtLocal": created_local,
        "media": media,
        "urls": tweet_data.get("link_urls", []),
        "isRetweet": False,
        "retweetedBy": None,
        "lang": "en",
        "score": None,
    }


async def scrape_tweets():
    if not STATE_FILE.exists():
        print(f"ERROR: No saved login state found at {STATE_FILE}")
        print("Run auto_login_twitter.py first to save session.")
        return []

    print(f"Loading session from {STATE_FILE}")
    tweets_scraped = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(storage_state=str(STATE_FILE))
        page = await context.new_page()

        url = f"https://x.com/{USER}/with_replies"
        print(f"Navigating to {url} ...")
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(8)  # Let content load

        # Check login wall
        if "log in" in (await page.title()).lower():
            print("ERROR: Hit login wall. Session expired.")
            await browser.close()
            return []

        # Scrape tweets
        articles = await page.query_selector_all("article[data-testid='tweet']")
        print(f"Found {len(articles)} tweet elements")

        for i, article in enumerate(articles[:25]):
            try:
                text_el = await article.query_selector("[data-testid='tweetText']")
                if not text_el:
                    continue
                text = await text_el.inner_text()

                # Skip retweets (check if author matches)
                author_el = await article.query_selector("[data-testid='User-Name'] a")
                author_href = await author_el.get_attribute("href") if author_el else ""
                if author_href and USER.lower() not in author_href.lower():
                    continue  # Skip retweets from others

                time_el = await article.query_selector("time")
                time_str = await time_el.get_attribute("datetime") if time_el else ""

                likes_el = await article.query_selector("[data-testid='like']")
                likes = await likes_el.inner_text() if likes_el else "0"

                retweets_el = await article.query_selector("[data-testid='retweet']")
                retweets = await retweets_el.inner_text() if retweets_el else "0"

                replies_el = await article.query_selector("[data-testid='reply']")
                replies = await replies_el.inner_text() if replies_el else "0"

                # Extract tweet ID from link
                link_el = await article.query_selector("a[href*='/status/']")
                tweet_id = ""
                if link_el:
                    href = await link_el.get_attribute("href")
                    if href and "/status/" in href:
                        tweet_id = href.split("/status/")[-1].split("?")[0]

                # Extract media
                media_urls = []
                media_els = await article.query_selector_all("img[src*='pbs.twimg.com']")
                for mel in media_els:
                    src = await mel.get_attribute("src")
                    if src and "profile" not in src and "emoji" not in src:
                        media_urls.append(src)

                tweet_data = {
                    "id": tweet_id,
                    "text": text,
                    "time": time_str,
                    "likes": parse_count(likes),
                    "retweets": parse_count(retweets),
                    "replies": parse_count(replies),
                    "media_urls": media_urls,
                    "link_urls": [],
                }
                tweets_scraped.append(build_tweet_object(tweet_data))

            except Exception as e:
                print(f"  Error on tweet {i}: {e}")
                continue

        await browser.close()

    return tweets_scraped


def write_csv(rows):
    cols = ["id", "url", "createdAtISO", "createdAtLocal", "lang", "isRetweet",
            "retweetedBy", "likes", "retweets", "replies", "quotes", "views",
            "bookmarks", "media_count", "media_urls", "link_urls",
            "quoted_id", "quoted_author", "quoted_text", "text"]

    def csv_text(text):
        return " ".join(line.rstrip() for line in (text or "").replace("\r", " ").split("\n"))

    with open(DATA / "paradislabs_tweets.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for t in rows:
            m = t.get("metrics") or {}
            media = t.get("media") or []
            w.writerow({
                "id": t.get("id"),
                "url": f"https://x.com/{USER}/status/{t.get('id')}",
                "createdAtISO": t.get("createdAtISO"),
                "createdAtLocal": t.get("createdAtLocal"),
                "lang": t.get("lang"),
                "isRetweet": t.get("isRetweet"),
                "retweetedBy": t.get("retweetedBy"),
                "likes": m.get("likes"),
                "retweets": m.get("retweets"),
                "replies": m.get("replies"),
                "quotes": m.get("quotes"),
                "views": m.get("views"),
                "bookmarks": m.get("bookmarks"),
                "media_count": len(media),
                "media_urls": " | ".join(x.get("url", "") for x in media if isinstance(x, dict)),
                "link_urls": " | ".join(t.get("urls") or []),
                "quoted_id": "",
                "quoted_author": "",
                "quoted_text": "",
                "text": csv_text(t.get("text")),
            })


def write_ticker_stats(rows):
    counts, first, last = Counter(), {}, {}
    for t in sorted(rows, key=lambda x: x.get("createdAtISO", "")):
        txt = t.get("text", "")
        d = (t.get("createdAtISO") or "")[:10]
        for m in set(TICK.findall(txt)):
            u = m.upper()
            counts[u] += 1
            first.setdefault(u, d)
            last[u] = d

    with open(DATA / "ticker_stats.txt", "w", encoding="utf-8") as f:
        f.write(f"Total tweets: {len(rows)}\nDistinct $tickers: {len(counts)}\n\n")
        f.write("ticker  mentions  first_seen  last_seen\n")
        for tk, n in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
            if n >= 2:
                f.write(f"{tk:8} {n:6}   {first[tk]}  {last[tk]}\n")


def write_chunks(rows):
    CHUNK_DIR = DATA / "chunks"
    CHUNK_DIR.mkdir(exist_ok=True)

    by_month = defaultdict(list)
    for t in rows:
        by_month[(t.get("createdAtISO") or "")[:7]].append(t)

    def line(t):
        m = t.get("metrics") or {}
        d = (t.get("createdAtISO") or "")[:16].replace("T", " ")
        txt = (t.get("text") or "").replace("\n", " ").strip()
        return f"[{d}] ♥{m.get('likes',0)} ↻{m.get('retweets',0)} {txt}"

    for mo in sorted(by_month):
        with open(CHUNK_DIR / f"{mo}.txt", "w", encoding="utf-8") as f:
            f.write(f"# Paradis (@{USER}) tweets — {mo} — {len(by_month[mo])} tweets\n\n")
            for t in by_month[mo]:
                f.write(line(t) + "\n")


async def main():
    arch = json.load(open(ARCH, encoding="utf-8"))
    have = {t["id"] for t in arch if t.get("id")}
    print(f"Archive has {len(arch)} tweets, {len(have)} unique IDs")

    new_raw = await scrape_tweets()
    new = [t for t in new_raw if t["id"] and t["id"] not in have]
    new.sort(key=lambda t: t.get("createdAtISO", ""))

    if new:
        merged = {t["id"]: t for t in arch if t.get("id")}
        for t in new:
            merged[t["id"]] = t
        rows = sorted(merged.values(), key=lambda t: t.get("createdAtISO", ""), reverse=True)

        json.dump(rows, open(ARCH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        write_csv(rows)
        write_ticker_stats(rows)
        write_chunks(rows)

        for t in new:
            print(f"  + {t['createdAtISO'][:16]} {t['id']} {(t.get('text') or '')[:60].replace(chr(10),' ')}")
        print(f"TOTAL={len(rows)} NEWEST={rows[0]['createdAtISO']}")
    else:
        print("No new tweets found.")

    print(f"NEW={len(new)}")


if __name__ == "__main__":
    asyncio.run(main())
