
#!/usr/bin/env python3
"""Import Tunisia places from OpenStreetMap using Overpass API."""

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
    "https://overpass.private.coffee/api/interpreter",
]

UA = "KharjaTounsi-import/1.1"

SELECTORS = {
    "beach": ['["natural"="beach"]'],
    "restaurant": ['["amenity"="restaurant"]'],
    "cafe": ['["amenity"="cafe"]'],
    "hotel": ['["tourism"~"^(hotel|resort|guest_house)$"]'],
    "tourism": ['["tourism"~"^(attraction|viewpoint)$"]'],
    "nature": [
        '["leisure"="nature_reserve"]',
        '["natural"~"^(waterfall|hot_spring|cave_entrance)$"]'
    ],
    "mountain": ['["natural"="peak"]', '["natural"="wood"]'],
    "park": ['["leisure"="park"]'],
    "fun": [
        '["tourism"="theme_park"]',
        '["leisure"="water_park"]'
    ],
    "historic": [
        '["historic"~"^(archaeological_site|ruins|castle|fort|monument|city_gate)$"]'
    ],
    "arcade": ['["leisure"="amusement_arcade"]'],
    "sports": ['["leisure"~"^(sports_centre|stadium)$"]'],
    "family": ['["tourism"~"^(zoo|aquarium)$"]'],
}


def build_query(sels):
    body = "".join(
        f'nwr{s}["name"](area.a);' for s in sels
    )
    return (
        '[out:json][timeout:180];'
        'area["ISO3166-1"="TN"][admin_level=2]->.a;'
        f'({body});out center tags;'
    )


def fetch(query):
    data = urllib.parse.urlencode(
        {"data": query}
    ).encode()

    last = None

    for attempt in range(4):
        for url in ENDPOINTS:
            try:
                req = urllib.request.Request(
                    url,
                    data=data,
                    headers={
                        "User-Agent": UA,
                        "Accept": "application/json",
                    },
                )

                with urllib.request.urlopen(req, timeout=240) as r:
                    raw = r.read().decode("utf-8")
                    result = json.loads(raw)

                    if not isinstance(result, dict):
                        raise ValueError("Invalid API response")

                    if "elements" not in result:
                        raise ValueError("Missing elements in API response")

                    return result

            except (
                urllib.error.URLError,
                urllib.error.HTTPError,
                TimeoutError,
                json.JSONDecodeError,
                UnicodeDecodeError,
                ValueError,
            ) as e:
                last = e
                print(
                    f"  Failed {url}: {e}",
                    file=sys.stderr
                )

        wait = 15 * (attempt + 1)
        print(f"  Waiting {wait}s before retry...")
        time.sleep(wait)

    raise RuntimeError(f"Overpass failed: {last}")


def clean(v, n):
    return " ".join(str(v).split())[:n] if v else ""


def rows_from(elements, cat):
    out = []

    for el in elements:
        t = el.get("tags") or {}

        name = clean(
            t.get("name:ar")
            or t.get("name")
            or t.get("name:fr")
            or t.get("name:en"),
            120,
        )

        lat = el.get(
            "lat",
            (el.get("center") or {}).get("lat")
        )
        lng = el.get(
            "lon",
            (el.get("center") or {}).get("lon")
        )

        if len(name) < 2 or lat is None or lng is None:
            continue

        if not (30 <= lat <= 38 and 7 <= lng <= 12):
            continue

        site = clean(
            t.get("website") or t.get("contact:website"),
            300,
        )

        if site and not site.startswith(("http://", "https://")):
            site = ""

        out.append({
            "osm_id": f"{el['type']}/{el['id']}",
            "cat": cat,
            "name": name,
            "city": clean(
                t.get("addr:city")
                or t.get("addr:town")
                or t.get("addr:village"),
                80,
            ),
            "lat": round(lat, 6),
            "lng": round(lng, 6),
            "phone": clean(
                t.get("phone") or t.get("contact:phone"),
                30,
            ),
            "website": site,
            "hours": clean(t.get("opening_hours"), 300),
        })

    return out


def main():
    arg = sys.argv[1].strip() if len(sys.argv) > 1 else ""

    cats = (
        [c.strip() for c in arg.split(",") if c.strip()]
        or list(SELECTORS)
    )

    bad = [c for c in cats if c not in SELECTORS]

    if bad:
        raise SystemExit(
            f"unknown categories: {bad}. "
            f"allowed: {list(SELECTORS)}"
        )

    seen = set()
    rows = []
    failed = []

    for i, cat in enumerate(cats):
        print(f"\n[{i + 1}/{len(cats)}] {cat}")

        try:
            data = fetch(build_query(SELECTORS[cat]))
            got = rows_from(data.get("elements", []), cat)

            new = [
                r for r in got
                if r["osm_id"] not in seen
            ]

            seen.update(r["osm_id"] for r in new)
            rows.extend(new)

            print(f"  {len(new)} places")

        except Exception as e:
            failed.append(cat)
            print(f"  CATEGORY FAILED: {cat}: {e}", file=sys.stderr)

        if i < len(cats) - 1:
            time.sleep(5)

    if not rows:
        raise SystemExit(
            "No places downloaded. CSV was not created."
        )

    cols = [
        "osm_id", "cat", "name", "city",
        "lat", "lng", "phone", "website", "hours"
    ]

    with open(
        "osm.csv",
        "w",
        newline="",
        encoding="utf-8"
    ) as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

    print(f"\nTotal: {len(rows)} -> osm.csv")

    if failed:
        print(
            f"WARNING: Failed categories: {', '.join(failed)}",
            file=sys.stderr,
        )
        raise SystemExit(1)


if __name__ == "__main__":
    main()
        
