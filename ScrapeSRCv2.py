import json
import sys
import time
from pathlib import Path

import requests

API = "https://www.speedrun.com/api/v1"
PAGE_SIZE = 200
MAX_OFFSET = 9800

games = {
    "j1ne5891": {"name": "Main Board", "path": Path("MainBoard.json")},
    "v1ponx76": {"name": "Category Extensions", "path": Path("CategoryExtensions.json")},
    "4d7nxqn6": {"name": "Elusive Targets", "path": Path("ElusiveTargets.json")},
    "kdkmjxg1": {"name": "Escalations", "path": Path("Escalations.json")},
    "76r35zv6": {"name": "Freelancer", "path": Path("Freelancer.json")}
}

combined = Path("CombinedBoards.json")

sys.stdout.reconfigure(encoding="utf-8")

session = requests.Session()
session.headers.update({"User-Agent": "hitman-video-checker"})

current_list = []
all_list = []
incomplete = False

def get_json(path, params=None):
    url = f"{API}{path}"
    for attempt in range(5):
        resp = session.get(url, params=params, timeout=30)
        time.sleep(0.65)
        if resp.status_code == 429:
            wait = int(resp.headers.get("Retry-After") or 15 * (attempt + 1))
            time.sleep(wait)
            continue
        if resp.status_code >= 500:
            time.sleep(5 * (attempt + 1))
            continue
        resp.raise_for_status()
        return resp.json()
    resp.raise_for_status()

def extract_video(run):
    videos = run.get("videos")
    if not videos:
        return None
    links = videos.get("links") or []
    if links:
        return links[-1].get("uri")
    return videos.get("text")

def has_next_page(pagination):
    for link in pagination.get("links") or []:
        if link.get("rel") == "next":
            return True
    return False

def fetch_runs(base_params, seen):
    global incomplete
    offset = 0
    while True:
        params = {**base_params, "max": PAGE_SIZE, "offset": offset}
        try:
            res = get_json("/runs", params=params)
        except Exception as e:
            incomplete = True
            print(f"page failed params={params}: {e}")
            return False

        for r in res.get("data") or []:
            rid = r.get("id")
            if not rid or rid in seen:
                continue
            video = extract_video(r)
            if not video:
                continue
            seen.add(rid)
            item = {
                "weblink": f"https://www.speedrun.com/run/{rid}",
                "video": video
            }
            current_list.append(item)
            all_list.append(item)

        pagination = res.get("pagination") or {}
        if not has_next_page(pagination):
            return False
        if offset >= MAX_OFFSET:
            return True
        offset += PAGE_SIZE

def process_game(gameId):
    global incomplete
    try:
        cats = get_json(f"/games/{gameId}/categories").get("data") or []
    except Exception as e:
        incomplete = True
        print(f"categories failed game={gameId}: {e}")
        return

    seen = set()
    levels = None

    for c in cats:
        base = {
            "game": gameId,
            "category": c["id"],
            "status": "verified",
            "orderby": "submitted",
            "direction": "asc"
        }
        hit_cap = fetch_runs(base, seen)
        if not hit_cap:
            continue

        if c.get("type") == "per-level":
            if levels is None:
                try:
                    levels = get_json(f"/games/{gameId}/levels").get("data") or []
                except Exception as e:
                    incomplete = True
                    print(f"levels failed game={gameId}: {e}")
                    return
            for lvl in levels:
                fetch_runs({**base, "level": lvl["id"]}, seen)
        else:
            fetch_runs({**base, "direction": "desc"}, seen)

def main():
    global current_list, incomplete
    ok = True

    for gid, info in games.items():
        print(f"Scraping {info['name']}", flush=True)

        current_list = []
        incomplete = False
        process_game(gid)

        if incomplete:
            ok = False
            print(f"{info['name']} incomplete, file left unchanged\n", flush=True)
            continue

        with open(info["path"], "w", encoding="utf-8") as f:
            json.dump(current_list, f, indent=2)

        print(f"{info['name']} completed with {len(current_list)} runs\n", flush=True)

    if not ok:
        print("combined file left unchanged")
        sys.exit(1)

    with open(combined, "w", encoding="utf-8") as f:
        json.dump(all_list, f, indent=2)
    
    print(f"Done, combined total of {len(all_list)} runs")

if __name__ == "__main__":
    main()