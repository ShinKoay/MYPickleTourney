import json
import re
from datetime import datetime, timezone
from bs4 import BeautifulSoup
import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; MYTourneySync/1.0; +https://github.com)"
}


def fetch_sportssync():
    url = "https://www.sportssync.asia/tournament/index"
    resp = requests.get(url, headers=HEADERS, timeout=25)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    items = []
    # Adjust selectors if SportsSync updates its markup
    for card in soup.select("a[href*='/tournament/'], .tournament-card, article"):
        title = " ".join(card.get_text(" ", strip=True).split())
        href = card.get("href") or ""
        if not title or "/tournament/index" in href:
            continue
        full_url = href if href.startswith("http") else f"https://www.sportssync.asia{href}"
        year_match = re.search(r"\b(202[5-9])\b", title)
        items.append({
            "id": f"sportssync-{abs(hash(full_url))}",
            "platform": "SportsSync",
            "sport": "Pickleball",
            "name": title[:140],
            "year": int(year_match.group(1)) if year_match else 2027,
            "dates": None,
            "venue": None,
            "state": None,
            "categories": [],
            "url": full_url,
        })
    return items


def fetch_baseline():
    url = "https://baseline.my/tournaments/upcoming"
    resp = requests.get(url, headers=HEADERS, timeout=25)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    items = []
    for link in soup.select("a[href*='/tournaments/']"):
        text = " ".join(link.get_text(" ", strip=True).split())
        href = link.get("href") or ""
        if not text or href.endswith("/upcoming"):
            continue
        full_url = href if href.startswith("http") else f"https://baseline.my{href}"
        year_match = re.search(r"\b(202[5-9])\b", text)
        items.append({
            "id": f"baseline-{abs(hash(full_url))}",
            "platform": "Baseline",
            "sport": "Pickleball / Multi-sport",
            "name": text[:140],
            "year": int(year_match.group(1)) if year_match else 2027,
            "dates": None,
            "venue": None,
            "state": None,
            "categories": [],
            "url": full_url,
        })
    return items


def fetch_reclub_stub():
    # Reclub public event/club pages are frequently JS-rendered or rate-limited;
    # swap in Playwright or a maintained seed list here.
    return []


def fetch_sportsweplay_stub():
    # Sports We Play primarily routes tournament discovery through its app/portal;
    # add an authorized feed or manual overrides here.
    return []


def dedupe(records):
    seen = set()
    out = []
    for r in records:
        key = (r["platform"].lower(), r["name"].lower(), r["url"])
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


def main():
    records = []
    for fn in (fetch_sportssync, fetch_baseline, fetch_reclub_stub, fetch_sportsweplay_stub):
        try:
            records.extend(fn())
        except Exception as exc:
            print(f"[WARN] {fn.__name__} failed: {exc}")

    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(dedupe(records)),
        "tournaments": dedupe(records),
    }
    with open("tournaments.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
