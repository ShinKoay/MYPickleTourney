import json
import re
import uuid
from datetime import datetime, timezone
from bs4 import BeautifulSoup
import requests

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
    )
}

JUNK_TITLES = re.compile(
    r"^(series|view details|small local|featured|all|on going|login|register)$",
    re.I,
)

MY_KEYWORDS = (
    "malaysia", "selangor", "kuala lumpur", "kl", "penang", "george town",
    "johor", "jb", "sabah", "sarawak", "kuching", "petaling jaya", "subang",
    "shah alam", "ipoh", "melaka", "negeri sembilan", "pahang",
)

SWP_URL = (
    "https://solemas.com/swp_rest/player/tournament_v2/tournament_list/all_tournament"
)
SWP_PARAMS = {
    "appVersion": "2.813.0",
    "platformCode": "web_player",
    "userType": "player",
    "deviceName": "chrome",
    "hardwareName": "windows",
    "deviceOS": "windows",
    "deviceType": "web",
    "region-code": "MY",
    "lang": "en",
}
# Paste the exact JSON payload from DevTools -> Payload if {} returns empty
SWP_BODY = {
    "filter": {"date": "2026-12-22"},
    "selectedTab": "all_tournament",
    "sportType": "all",
    "offSet": 0,
    "nearbyFilter": {},
    "queryText": None,
    "userCoordinate": {"la": 0, "lo": 0},
    "user-id": "",
}


def is_junk_title(title: str) -> bool:
    t = " ".join((title or "").split()).strip()
    return len(t) < 4 or bool(JUNK_TITLES.match(t))


def fetch_sports_we_play():
    headers = {
        **HEADERS,
        "Accept": "*/*",
        "Content-Type": "application/json",
        "Origin": "https://www.swp.solemas.com",
        "Referer": "https://www.swp.solemas.com/",
        "X-Timezone": "Asia/Singapore",
        "device-id": uuid.uuid4().hex,
    }

    items = []
    seen_ids = set()
    offset = 0

    for _ in range(25):  # safety cap: up to 500 tournaments
        body = {
            "filter": {"date": "2026-12-22"},
            "selectedTab": "all_tournament",
            "sportType": "all",
            "offSet": offset,
            "nearbyFilter": {},
            "queryText": None,
            "userCoordinate": {"la": 0, "lo": 0},
            "user-id": "",
        }
        resp = requests.post(
            SWP_URL, params=SWP_PARAMS, headers=headers, json=body, timeout=25
        )
        resp.raise_for_status()
        payload = resp.json()

        rows = (
            payload.get("data")
            if isinstance(payload.get("data"), list)
            else payload.get("data", {}).get("list")
            or payload.get("data", {}).get("records")
            or payload.get("list")
            or []
        )
        print(
            "[SWP] offset:", offset,
            "status:", resp.status_code,
            "keys:", list(payload.keys()) if isinstance(payload, dict) else type(payload),
            "rows:", len(rows),
        )
        if not rows:
            print("[SWP] empty payload sample:", str(payload)[:400])
            break

        new_in_page = 0
        for row in rows:
            name = (
                row.get("tournamentName") or row.get("name") or row.get("title") or ""
            ).strip()
            if is_junk_title(name):
                continue
            raw_id = str(row.get("id") or row.get("tournamentId") or f"{name}-{row.get('startDate', '')}")
            if raw_id in seen_ids:
                continue
            seen_ids.add(raw_id)
            new_in_page += 1

            start = str(row.get("startDate") or row.get("start_date") or "")
            end = str(row.get("endDate") or row.get("end_date") or "")
            year = int(start[:4]) if len(start) >= 4 and start[:4].isdigit() else 2026

            items.append({
                "id": f"swp-{raw_id}",
                "platform": "Sports We Play",
                "sport": row.get("sportName") or row.get("sport") or "Pickleball",
                "name": name,
                "year": year,
                "dates": f"{start} - {end}".strip(" -") if (start or end) else None,
                "venue": row.get("venueName") or row.get("venue") or row.get("location"),
                "state": row.get("stateName") or row.get("state") or "Malaysia",
                "categories": [],
                "url": row.get("shareUrl") or row.get("url") or "https://www.swp.solemas.com/tournament",
            })

        if new_in_page == 0 or len(rows) < 20:
            break
        offset += len(rows)

    return items

def fetch_sportssync():
    url = "https://www.sportssync.asia/tournament/index"
    resp = requests.get(url, headers=HEADERS, timeout=25)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    items = []
    for card in soup.select("a[href*='/tournament/'], .tournament-card, article"):
        title = " ".join(card.get_text(" ", strip=True).split())
        href = card.get("href") or ""
        if is_junk_title(title) or "/tournament/index" in href:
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
        if is_junk_title(text) or href.endswith("/upcoming"):
            continue
        if not any(k in text.lower() for k in MY_KEYWORDS):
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
    for fn in (fetch_sports_we_play, fetch_sportssync, fetch_baseline):
        try:
            records.extend(fn())
        except Exception as exc:
            print(f"[WARN] {fn.__name__} failed: {exc}")

    cleaned = dedupe(records)
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(cleaned),
        "tournaments": cleaned,
    }
    with open("tournaments.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
