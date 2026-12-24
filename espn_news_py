"""
ESPN (Englisch) -> Deutsch -> ntfy-Push aufs Handy

Einmal-Skript für GitHub Actions: holt neue Meldungen aus ESPN-RSS-Feeds,
übersetzt sie kostenlos (deep-translator / Google Translate, ohne API-Key)
und schickt sie per ntfy.sh als Push-Nachricht.

Umgebungsvariablen:
    NTFY_TOPIC   dein geheimer Themenname (als GitHub-Secret hinterlegen)
    TEST         "1" = nur eine Test-Nachricht senden und beenden
"""

import json
import os
import sys
import time
from pathlib import Path

import feedparser
import requests
from deep_translator import GoogleTranslator

FEED_URLS = [
    "https://www.espn.com/espn/rss/nfl/news",
]

SEEN_FILE = Path("seen.json")
MAX_POSTS_PER_RUN = 10   # Schutz gegen Flut

TOPIC = os.environ["NTFY_TOPIC"]
translator = GoogleTranslator(source="en", target="de")


def load_seen() -> list[str]:
    if SEEN_FILE.exists():
        return json.loads(SEEN_FILE.read_text())
    return []


def save_seen(seen: list[str]) -> None:
    SEEN_FILE.write_text(json.dumps(seen[-1000:], indent=0))


def translate(text: str) -> tuple[str, bool]:
    """Gibt (Text, übersetzt?) zurück. Bei Fehler bleibt der Originaltext."""
    if not text:
        return "", True
    try:
        return translator.translate(text[:4500]), True
    except Exception as e:
        print(f"Übersetzung fehlgeschlagen: {e}")
        return text, False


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


def main() -> int:
    if os.environ.get("TEST") == "1":
        ok = push("Test erfolgreich ✅", "Dein NFL-Übersetzer kann dich erreichen.")
        print("Test gesendet." if ok else "Test fehlgeschlagen.")
        return 0 if ok else 1

    first_run = not SEEN_FILE.exists()
    seen = load_seen()
    seen_set = set(seen)

    entries = []
    for url in FEED_URLS:
        entries.extend(feedparser.parse(url).entries)

    new_entries = []
    for entry in reversed(entries):  # älteste zuerst
        uid = entry.get("id") or entry.get("link")
        if uid and uid not in seen_set:
            new_entries.append((uid, entry))

    # Erster Lauf: nur merken, nichts senden
    if first_run:
        seen.extend(uid for uid, _ in new_entries)
        save_seen(seen)
        print(f"Erster Lauf: {len(new_entries)} Meldungen vorgemerkt, nichts gesendet.")
        return 0

    sent = 0
    for uid, entry in new_entries:
        if sent >= MAX_POSTS_PER_RUN:
            break
        title, _ = translate(entry.get("title", ""))
        summary, _ = translate(entry.get("summary", ""))
        if push(title or "NFL-News", summary or title, entry.get("link", "")):
            seen.append(uid)
            sent += 1
            time.sleep(1)

    save_seen(seen)
    print(f"{sent} Meldungen gesendet.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
