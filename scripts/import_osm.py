#!/usr/bin/env python3
"""ينزّل أماكن تونس من OpenStreetMap (Overpass API) ويكتب osm.csv ليحمّله import_osm.sql."""
import csv
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
UA = "KharjaTounsi-import/1.0 (GitHub Actions)"

SELECTORS = {
    "beach": ['["natural"="beach"]'],
    "restaurant": ['["amenity"="restaurant"]'],
    "cafe": ['["amenity"="cafe"]'],
    "hotel": ['["tourism"~"^(hotel|resort|guest_house)$"]'],
    "tourism": ['["tourism"~"^(attraction|viewpoint)$"]'],
    "nature": ['["leisure"="nature_reserve"]', '["natural"~"^(waterfall|hot_spring|cave_entrance)$"]'],
    "mountain": ['["natural"="peak"]', '["natural"="wood"]'],
    "park": ['["leisure"="park"]'],
    "fun": ['["tourism"="theme_park"]', '["leisure"="water_park"]'],
    "historic": ['["historic"~"^(archaeological_site|ruins|castle|fort|monument|city_gate)$"]'],
    "arcade": ['["leisure"="amusement_arcade"]'],
    "sports": ['["leisure"~"^(sports_centre|stadium)$"]'],
    "family": ['["tourism"~"^(zoo|aquarium)$"]'],
}


def build_query(sels):
    body = "".join(f'nwr{s}["name"](area.a);' for s in sels)
    return f'[out:json][timeout:180];area["ISO3166-1"="TN"][admin_level=2]->.a;({body});out center tags;'


def fetch(query):
    data = urllib.parse.urlencode({"data": query}).encode()
    last = None
    for attempt in range(4):
        for url in ENDPOINTS:
            try:
                req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=240) as r:
                    return json.loads(r.read().decode("utf-8"))
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
                last = e
                print(f"  retry ({url}): {e}", file=sys.stderr)
        time.sleep(10 * (attempt + 1))
    raise SystemExit(f"Overpass failed: {last}")


def clean(v, n):
    return " ".join(str(v).split())[:n] if v else ""


def rows_from(elements, cat):
    out = []
    for el in elements:
        t = el.get("tags") or {}
        name = clean(t.get("name:ar") or t.get("name") or t.get("name:fr") or t.get("name:en"), 120)
        lat = el.get("lat", (el.get("center") or {}).get("lat"))
        lng = el.get("lon", (el.get("center") or {}).get("lon"))
        if len(name) < 2 or lat is None or lng is None:
            continue
        if not (30 <= lat <= 38 and 7 <= lng <= 12):
            continue
        site = clean(t.get("website") or t.get("contact:website"), 300)
        if site and not site.startswith(("http://", "https://")):
            site = ""
        out.append({
            "osm_id": f"{el['type']}/{el['id']}",
            "cat": cat,
            "name": name,
            "city": clean(t.get("addr:city") or t.get("addr:town") or t.get("addr:village"), 80),
            "lat": round(lat, 6),
            "lng": round(lng, 6),
            "phone": clean(t.get("phone") or t.get("contact:phone"), 30),
            "website": site,
            "hours": clean(t.get("opening_hours"), 300),
        })
    return out


def main():
    arg = sys.argv[1].strip() if len(sys.argv) > 1 else ""
    cats = [c.strip() for c in arg.split(",") if c.strip()] or list(SELECTORS)
    bad = [c for c in cats if c not in SELECTORS]
    if bad:
        raise SystemExit(f"unknown categories: {bad}. allowed: {list(SELECTORS)}")
    seen, rows = set(), []
    for i, cat in enumerate(cats):
        print(f"[{i + 1}/{len(cats)}] {cat}")
        data = fetch(build_query(SELECTORS[cat]))
        got = rows_from(data.get("elements", []), cat)
        new = [r for r in got if r["osm_id"] not in seen]
        seen.update(r["osm_id"] for r in new)
        rows.extend(new)
        print(f"  {len(new)} places")
        time.sleep(5)
    if not rows:
        raise SystemExit("no rows downloaded")
    cols = ["osm_id", "cat", "name", "city", "lat", "lng", "phone", "website", "hours"]
    with open("osm.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print(f"total: {len(rows)} -> osm.csv")


if __name__ == "__main__":
    main()
