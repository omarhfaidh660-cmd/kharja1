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

UA = "KharjaTounsi-import/1.2 (GitHub Actions)"

SELECTORS = {
    "beach": ['["natural"="beach"]'],
    "restaurant": ['["amenity"="restaurant"]'],
    "cafe": ['["amenity"="cafe"]'],
    "hotel": ['["tourism"~"^(hotel|resort|guest_house)$"]'],
    "tourism": ['["tourism"~"^(attraction|viewpoint)$"]'],
    "nature": [
        '["leisure"="nature_reserve"]',
        '["natural"~"^(waterfall|hot_spring|cave_entrance)$"]',
    ],
    "mountain": ['["natural"="peak"]', '["natural"="wood"]'],
    "park": ['["leisure"="park"]'],
    "fun": ['["tourism"="theme_park"]', '["leisure"="water_park"]'],
    "historic": [
        '["historic"~"^(archaeological_site|ruins|castle|fort|monument|city_gate)$"]'
    ],
    "arcade": ['["leisure"="amusement_arcade"]'],
    "sports": ['["leisure"~"^(sports_centre|stadium)$"]'],
    "family": ['["tourism"~"^(zoo|aquarium)$"]'],
}


def build_query(sels):
    body = "".join(f'nwr{s}["name"](area.a);' for s in sels)
    return (
        '[out:json][timeout:180];'
        'area["ISO3166-1"="TN"][admin_level=2]->.a;'
        f'({body});out center tags;'
    )


def request_endpoint(url, data):
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "User-Agent": UA,
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=180) as response:
            status = response.status
            raw = response.read()
    except urllib.error.HTTPError as e:
        # HTTPError is also a URLError, so catch it first to retain status/body.
        body = e.read(500).decode("utf-8", errors="replace")
        raise RuntimeError(
            f"HTTP {e.code} {e.reason}; response: {body[:300]!r}"
        ) from e

    if not raw or not raw.strip():
        raise RuntimeError(f"HTTP {status}: server returned an empty response")

    try:
        result = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        preview = raw[:300].decode("utf-8", errors="replace")
        raise RuntimeError(
            f"HTTP {status}: response was not valid JSON; "
            f"content preview: {preview!r}"
        ) from e

    if not isinstance(result, dict) or "elements" not in result:
        preview = repr(result)[:300]
        raise RuntimeError(
            f"HTTP {status}: unexpected JSON structure: {preview}"
        )

    return result


def fetch(query):
    data = urllib.parse.urlencode({"data": query}).encode("utf-8")
    errors = []

    # Two rounds through all endpoints. Do not hide the actual HTTP response.
    for attempt in range(2):
        for url in ENDPOINTS:
            try:
                print(f"  Trying {url}", flush=True)
                return request_endpoint(url, data)
            except (
                urllib.error.URLError,
                TimeoutError,
                RuntimeError,
                OSError,
            ) as e:
                message = f"{url}: {type(e).__name__}: {e}"
                errors.append(message)
                print(f"  Endpoint failed: {message}", file=sys.stderr, flush=True)

        if attempt == 0:
            print("  Waiting 20 seconds before the final round...", flush=True)
            time.sleep(20)

    details = "\n    ".join(errors)
    raise RuntimeError(f"All Overpass endpoints failed:\n    {details}")


def clean(value, limit):
    return " ".join(str(value).split())[:limit] if value else ""


def rows_from(elements, category):
    rows = []

    for element in elements:
        tags = element.get("tags") or {}
        name = clean(
            tags.get("name:ar")
            or tags.get("name")
            or tags.get("name:fr")
            or tags.get("name:en"),
            120,
        )

        center = element.get("center") or {}
        lat = element.get("lat", center.get("lat"))
        lng = element.get("lon", center.get("lon"))

        if len(name) < 2 or lat is None or lng is None:
            continue

        if not (30 <= lat <= 38 and 7 <= lng <= 12):
            continue

        website = clean(
            tags.get("website") or tags.get("contact:website"), 300
        )
        if website and not website.startswith(("http://", "https://")):
            website = ""

        rows.append({
            "osm_id": f"{element['type']}/{element['id']}",
            "cat": category,
            "name": name,
            "city": clean(
                tags.get("addr:city")
                or tags.get("addr:town")
                or tags.get("addr:village"),
                80,
            ),
            "lat": round(lat, 6),
            "lng": round(lng, 6),
            "phone": clean(
                tags.get("phone") or tags.get("contact:phone"), 30
            ),
            "website": website,
            "hours": clean(tags.get("opening_hours"), 300),
        })

    return rows


def main():
    argument = sys.argv[1].strip() if len(sys.argv) > 1 else ""
    categories = (
        [item.strip() for item in argument.split(",") if item.strip()]
        or list(SELECTORS)
    )

    unknown = [category for category in categories if category not in SELECTORS]
    if unknown:
        raise SystemExit(
            f"Unknown categories: {unknown}. Allowed: {list(SELECTORS)}"
        )

    seen = set()
    rows = []
    failed = []

    for index, category in enumerate(categories, start=1):
        print(f"\n[{index}/{len(categories)}] {category}", flush=True)

        try:
            result = fetch(build_query(SELECTORS[category]))
            downloaded = rows_from(result.get("elements", []), category)

            new_rows = [
                row for row in downloaded if row["osm_id"] not in seen
            ]
            seen.update(row["osm_id"] for row in new_rows)
            rows.extend(new_rows)

            print(f"  {len(new_rows)} places", flush=True)

        except Exception as error:
            failed.append(category)
            print(
                f"  CATEGORY FAILED: {category}: {error}",
                file=sys.stderr,
                flush=True,
            )

        if index < len(categories):
            time.sleep(3)

    if not rows:
        raise SystemExit(
            "No places downloaded. osm.csv was not created; "
            f"failed categories: {failed}"
        )

    columns = [
        "osm_id", "cat", "name", "city",
        "lat", "lng", "phone", "website", "hours",
    ]

    with open("osm.csv", "w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nTotal: {len(rows)} places -> osm.csv", flush=True)

    if failed:
        # Keep the workflow successful when at least some categories were
        # downloaded and osm.csv was written. This allows the next GitHub
        # Actions step to load the available rows into Supabase.
        print(
            f"WARNING: Some categories were skipped: {', '.join(failed)}. "
            f"Continuing with {len(rows)} downloaded places.",
            file=sys.stderr,
            flush=True,
        )


if __name__ == "__main__":
    main()
    
