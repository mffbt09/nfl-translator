"""
ESPN / Adam Schefter (Englisch) -> Deutsch -> ntfy-Push aufs Handy

Einmal-Skript für GitHub Actions. Quellen (unten ein-/ausschaltbar):
  1. Adam Schefters Meldungen von seiner ESPN-Contributor-Seite
  2. ESPN-NFL-News per RSS

Übersetzt kostenlos (deep-translator / Google Translate, ohne API-Key)
und schickt per ntfy.sh eine Push-Nachricht.

Umgebungsvariablen:
    NTFY_TOPIC   dein geheimer Themenname (als GitHub-Secret hinterlegen)
    TEST         "1" = nur eine Test-Nachricht senden und beenden
"""

import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urljoin

import feedparser
import requests
from bs4 import BeautifulSoup
from deep_translator import GoogleTranslator

# ---------- Einstellungen ----------
INCLUDE_SCHEFTER = True    # Adam Schefters Meldungen
INCLUDE_RSS = False        # allgemeine ESPN-NFL-News (auf True stellen, wenn gewünscht)

SCHEFTER_URL = "https://www.espn.com/contributor/adam-schefter"
FEED_URLS = ["https://www.espn.com/espn/rss/nfl/news"]

MAX_POSTS_PER_RUN = 10
SEEN_FILE = Path("seen.json")
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}
# -----------------------------------

TOPIC = os.environ["NTFY_TOPIC"]
translator = GoogleTranslator(source="en", target="de")


def load_seen() -> list[str]:
    if SEEN_FILE.exists():
        return json.loads(SEEN_FILE.read_text())
    return []


def save_seen(seen: list[str]) -> None:
    SEEN_FILE.write_text(json.dumps(seen[-1000:], indent=0))


def translate(text: str) -> str:
    """Übersetzt ins Deutsche; bei Fehler bleibt der Originaltext."""
    if not text:
        return ""
    try:
        return translator.translate(text[:4500])
    except Exception as e:
        print(f"Übersetzung fehlgeschlagen: {e}")
        return text


def push(title: str, message: str, link: str = "") -> bool:
    payload = {"topic": TOPIC, "title": title[:250], "message": message[:3900]}
    if link:
        payload["click"] = link
    try:
        r = requests.post("https://ntfy.sh", json=payload, timeout=20)
    except requests.RequestException as e:
        print(f"ntfy nicht erreichbar: {e}")
        return False
    if not r.ok:
        print(f"ntfy-Fehler {r.status_code}: {r.text[:200]}")
    return r.ok


def fetch_schefter() -> list[dict]:
    """Liest Schefters Meldungen von der ESPN-Contributor-Seite (älteste zuerst)."""
    try:
        r = requests.get(SCHEFTER_URL, headers=HEADERS, timeout=20)
        r.raise_for_status()
    except requests.RequestException as e:
        print(f"Schefter-Seite nicht abrufbar: {e}")
        return []

    soup = BeautifulSoup(r.text, "html.parser")
    posts: dict[str, dict] = {}  # Reihenfolge der Seite bleibt erhalten
    for a in soup.find_all("a", href=True):
        m = re.search(r"/contributor/adam-schefter/([0-9a-f]{6,})", a["href"])
        if not m:
            continue
        pid = m.group(1)
        text = a.get_text(" ", strip=True)
        if pid not in posts:
            posts[pid] = {
                "uid": f"schefter:{pid}",
                "source": "schefter",
                "title": "🏈 Adam Schefter",
                "summary": text,
                "link": urljoin(SCHEFTER_URL, a["href"]),
                "translate_title": False,
            }
        elif len(text) > len(posts[pid]["summary"]):
            posts[pid]["summary"] = text

    items = [p for p in posts.values() if len(p["summary"]) >= 10]
    if not items:
        print("Warnung: Auf der Schefter-Seite wurden keine Meldungen gefunden "
              "(Seitenaufbau geändert oder Zugriff blockiert?).")
    items.reverse()  # Seite listet neueste zuerst -> älteste zuerst senden
    return items


def fetch_rss() -> list[dict]:
    items = []
    for url in FEED_URLS:
        for e in reversed(feedparser.parse(url).entries):
            uid = e.get("id") or e.get("link")
            if uid:
                items.append({
                    "uid": uid,
                    "source": "rss",
                    "title": e.get("title", ""),
                    "summary": e.get("summary", ""),
                    "link": e.get("link", ""),
                    "translate_title": True,
                })
    return items


def main() -> int:
    if os.environ.get("TEST") == "1":
        ok = push("Test erfolgreich ✅", "Dein NFL-Übersetzer kann dich erreichen.")
        print("Test gesendet." if ok else "Test fehlgeschlagen.")
        return 0 if ok else 1

    first_run = not SEEN_FILE.exists()
    seen = load_seen()
    seen_set = set(seen)

    # Eine Quelle, die noch nie gelaufen ist, wird still initialisiert,
    # damit nicht auf einmal alte Meldungen als Push ankommen.
    has_schefter = any(s.startswith("schefter:") for s in seen)
    has_rss = any(not s.startswith("schefter:") for s in seen)
    silent = set()
    if first_run or not has_schefter:
        silent.add("schefter")
    if first_run or not has_rss:
        silent.add("rss")

    items = []
    if INCLUDE_SCHEFTER:
        items += fetch_schefter()
    if INCLUDE_RSS:
        items += fetch_rss()

    new_items = [i for i in items if i["uid"] not in seen_set]

    sent = 0
    for item in new_items:
        if item["source"] in silent:
            seen.append(item["uid"])
            continue
        if sent >= MAX_POSTS_PER_RUN:
            break
        title = translate(item["title"]) if item["translate_title"] else item["title"]
        summary = translate(item["summary"])
        if push(title or "NFL-News", summary or title, item["link"]):
            seen.append(item["uid"])
            sent += 1
            time.sleep(1)

    save_seen(seen)
    print(f"{len(new_items)} neue Einträge, {sent} gesendet.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
