"""Bot Telegram: kayjib l akhbar mn RSS w kaynchrhom f channel."""
import html
import json
import os
import random
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

# Bddl had l list ila bghiti masadir wla lougha khra
FEEDS = {
    "TechCrunch AI": "https://techcrunch.com/category/artificial-intelligence/feed/",
    "BBC Technology": "https://feeds.bbci.co.uk/news/technology/rss.xml",
    "MIT Technology Review": "https://www.technologyreview.com/feed/",
    "Ars Technica": "https://feeds.arstechnica.com/arstechnica/index",
    # Hackers w l amn l ma3loumati
    "The Hacker News": "https://feeds.feedburner.com/TheHackersNews",
    "BleepingComputer": "https://www.bleepingcomputer.com/feed/",
    # Siyassa w akhbar l 3alam
    "BBC World": "https://feeds.bbci.co.uk/news/world/rss.xml",
    "Al Jazeera": "https://www.aljazeera.com/xml/rss/all.xml",
}
MAX_PER_RUN = 2  # ch7al mn khbar f kol merra
SENT_FILE = Path(__file__).with_name("sent.json")


def fetch_items(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 NewsBot"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return parse_items(r.read())


def parse_items(data):
    items = []
    for item in ET.fromstring(data).iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if title and link:
            items.append((title, link, find_image(item), summarize(item.findtext("description"))))
    return items


def summarize(text, limit=300):
    """Kayn9i l wsf mn HTML w kayqssro (MyMemory kayqbl 7tta 500 byte)."""
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = " ".join(text.split())
    if len(text.encode()) <= min(limit, 450):
        return text
    cut = text.encode()[:limit].decode(errors="ignore")
    return cut.rsplit(" ", 1)[0] + "…"


def find_image(item):
    """Kayqelleb 3la tswira f l khbar (media:thumbnail, media:content, enclosure)."""
    media = "{http://search.yahoo.com/mrss/}"
    for tag in (media + "content", media + "thumbnail", "enclosure"):
        for el in item.iter(tag):
            kind = el.get("type") or el.get("medium") or "image"
            if el.get("url") and kind.startswith("image"):
                return el.get("url")
    return None


def translate(text):
    """Tarjama mn l ngliziya l l 3arbiya b MyMemory (fabor). None ila ma khdmatch."""
    params = {"q": text, "langpair": "en|ar"}
    email = os.environ.get("MYMEMORY_EMAIL")
    if email:  # b email l limite katwlli kbira
        params["de"] = email
    url = "https://api.mymemory.translated.net/get?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            data = json.loads(r.read())
        if str(data.get("responseStatus")) != "200":
            print("Tarjama ma khdmatch:", data.get("responseDetails"))
            return None
        return html.unescape(data["responseData"]["translatedText"])
    except Exception as e:
        print("Tarjama ma khdmatch:", e)
        return None


def format_message(source, title, link, summary="", ar_title=None, ar_summary=None):
    parts = []
    if ar_title:
        parts.append(f"📰 <b>{html.escape(ar_title)}</b>")
        if ar_summary:
            parts.append(html.escape(ar_summary))
    parts.append(f"🇬🇧 <b>{html.escape(title)}</b>")
    if summary:
        parts.append(html.escape(summary))
    parts.append(f"{html.escape(source)} | <a href=\"{html.escape(link)}\">قراءة المزيد · Read more</a>")
    return "\n\n".join(parts)


def call(token, method, payload):
    body = json.dumps(payload).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        r.read()


def send(token, chat_id, text, image=None):
    if image:
        try:
            call(token, "sendPhoto", {"chat_id": chat_id, "photo": image,
                                      "caption": text, "parse_mode": "HTML"})
            return
        except urllib.error.HTTPError as e:
            if e.code != 400:  # 400 = Telegram ma qblch tswira
                raise
    call(token, "sendMessage", {"chat_id": chat_id, "text": text, "parse_mode": "HTML"})


def pick_new(per_source, sent, limit):
    """Khbar mn kol masdar b nouba, bla tikrar."""
    queues = {s: [i for i in items if i[1] not in sent] for s, items in per_source.items()}
    picked, seen = [], set()
    order = list(queues.items())
    random.shuffle(order)  # bach kol masdar tkoun 3ndo forssa
    while len(picked) < limit and any(queues.values()):
        for source, q in order:
            if q and len(picked) < limit:
                title, link, image, summary = q.pop(0)
                if link not in seen:
                    seen.add(link)
                    picked.append((source, title, link, image, summary))
    return picked


def main():
    token = os.environ["BOT_TOKEN"]
    chat_id = os.environ["CHANNEL_ID"]
    sent = json.loads(SENT_FILE.read_text()) if SENT_FILE.exists() else []

    per_source = {}
    for source, url in FEEDS.items():
        try:
            per_source[source] = fetch_items(url)
            print(f"{source}: {len(per_source[source])} khbar")
        except Exception as e:  # ila tah masdar wa7ed, lokhrin kaykmlo
            print(f"Mochkil f {source}: {e}")

    for source, title, link, image, summary in pick_new(per_source, set(sent), MAX_PER_RUN):
        ar_title = translate(title)
        ar_summary = translate(summary) if summary and ar_title else None
        text = format_message(source, title, link, summary, ar_title, ar_summary)
        send(token, chat_id, text, image)
        sent.append(link)
        SENT_FILE.write_text(json.dumps(sent[-1000:], ensure_ascii=False))
        time.sleep(3)  # bach Telegram mayblokich


if __name__ == "__main__":
    main()
