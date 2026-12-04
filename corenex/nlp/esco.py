"""Versioned acquisition of the English ESCO skills pillar."""

import json
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from math import ceil
from urllib.parse import parse_qsl, urlencode, urlsplit

from corenex.ingestion.acquisition import acquire_asset, http_session
from .settings import CONFIG, DATA


def esco_asset(key, params):
    settings = CONFIG["esco"]
    query = urlencode({"language": "en", "selectedVersion": settings["version"],
                       "viewObsolete": "false", **params})
    return {
        "id": key, "source": "European Commission ESCO",
        "origin": "https://esco.ec.europa.eu/en/use-esco/use-esco-services-api/esco-web-service-api",
        "version": settings["version"], "url": f"{settings['endpoint']}?{query}",
        "format": "json_object", "licence": "EU reuse decision 2011/833/EU", "decision": "approved",
    }


def asset(page):
    settings = CONFIG["esco"]
    item = esco_asset(f"esco_skills_{page:04}", {"isInScheme": settings["scheme"],
                                                   "limit": settings["page_size"], "offset": page})
    release = sha256(item["version"].encode()).hexdigest()[:20]
    provenance = DATA / "raw" / "phase2-esco" / item["id"] / release / "manifest.json"
    if provenance.exists():
        # The first acquisition serialized query parameters in a different order.
        # Reuse the exact recorded URL after checking host, path and all parameter values.
        recorded = json.loads(provenance.read_bytes())["url"]
        received, expected = urlsplit(recorded), urlsplit(item["url"])
        if (received[:3] != expected[:3] or received.fragment
                or sorted(parse_qsl(received.query)) != sorted(parse_qsl(expected.query))):
            raise ValueError(f"ESCO page {page} does not match its pinned query")
        item["url"] = recorded
    return item


def linked_assets(uris):
    ordered = sorted(uris)
    for i in range(0, len(ordered), 25):
        joined = ",".join(ordered[i:i + 25])
        key = sha256(joined.encode()).hexdigest()[:12]
        yield esco_asset(f"esco_linked_{key}", {"uris": joined})


def fetch(item):
    with http_session() as session:
        path, _ = acquire_asset(session, item, DATA / "raw" / "phase2-esco")
    return json.loads(path.read_bytes())


def collect():
    """Keep each documented API page and its Phase 1-style acquisition manifest."""
    first = fetch(asset(0))
    total = first["total"]
    number = ceil(total / CONFIG["esco"]["page_size"])
    seen = set(first["_embedded"])
    with ThreadPoolExecutor(max_workers=3) as pool:
        for page, response in enumerate(pool.map(fetch, map(asset, range(1, number))), start=1):
            entries = response["_embedded"]
            if (response["total"] != total or response["offset"] != page or not entries
                    or set(entries) & seen or len(entries) != response["count"]):
                raise ValueError(f"ESCO unexpected coverage or overlapping page {page}")
            seen.update(entries)
    if len(seen) != total:
        raise ValueError(f"ESCO pagination ended with {len(seen)} of {total} skills")
    return total


def collect_linked():
    from .taxonomy import phase1

    _, _, relationships, _ = phase1()
    found = set()
    with ThreadPoolExecutor(max_workers=2) as pool:
        for result in pool.map(fetch, linked_assets(relationships)):
            found.update(result["_embedded"])
    if found != relationships.keys():
        raise ValueError(f"ESCO linked collection has {len(found)} of {len(relationships)} requested skills")
    return len(found)


if __name__ == "__main__":
    import argparse
    import logging

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--linked", action="store_true")
    options = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(collect_linked() if options.linked else collect())
