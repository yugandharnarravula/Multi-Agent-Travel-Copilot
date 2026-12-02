from __future__ import annotations

import math
import urllib.parse

from agent.state import AtlasState
from utils.parallel import map_bounded

STRICT_GENERIC_RESULT_TYPES = {
    "city",
    "country",
    "state",
    "county",
    "postcode",
    "street",
}

SOFT_GENERIC_RESULT_TYPES = {
    "district",
    "suburb",
    "locality",
    "neighbourhood",
    "hamlet",
    "village",
}


def _maps_url(name: str, destination: str, address: str | None = None) -> str:
    query_text = address or f"{name}, {destination}"
    q = urllib.parse.quote(query_text)
    return f"https://www.google.com/maps/search/?api=1&query={q}"


def _valid_geo(geo: dict | None) -> bool:
    if not geo:
        return False

    lat = geo.get("lat")
    lon = geo.get("lon")
    if lat is None or lon is None:
        return False

    try:
        lat = float(lat)
        lon = float(lon)
    except (TypeError, ValueError):
        return False

    return -90 <= lat <= 90 and -180 <= lon <= 180


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    d1 = math.radians(lat2 - lat1)
    d2 = math.radians(lon2 - lon1)

    a = math.sin(d1 / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(d2 / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _radius_for_destination(result_type: str | None) -> float:
    result_type = (result_type or "").lower()
    if result_type in {"country", "state"}:
        return 350.0
    if result_type in {"city", "locality", "suburb", "district", "county"}:
        return 45.0
    return 60.0


def _is_place_like_result(result_type: str | None, item_type: str) -> bool:
    result_type = (result_type or "").lower()

    if result_type in STRICT_GENERIC_RESULT_TYPES:
        return False

    # restaurants should be stricter
    return not (item_type == "restaurant" and result_type in SOFT_GENERIC_RESULT_TYPES)


def _enrich_entity_list(items: list[dict], destination: str, destination_geo: dict | None, geo_client, item_type: str):
    enriched = []

    dest_lat = None
    dest_lon = None
    radius_km = 60.0

    if destination_geo is not None and _valid_geo(destination_geo):
        dest_lat = float(destination_geo["lat"])
        dest_lon = float(destination_geo["lon"])
        radius_km = _radius_for_destination(destination_geo.get("result_type"))

    # Geocode every item concurrently (bounded) instead of one-by-one.
    geos = map_bounded(lambda it: geo_client.geocode_place(it["name"], city_hint=destination), items)

    for item, geo in zip(items, geos, strict=True):
        name = item["name"]
        row = {
            "name": name,
            "summary": item.get("summary", ""),
            "google_maps_url": _maps_url(name, destination),
            "display_name": name,
            "address": None,
            "lat": None,
            "lon": None,
            "resolved": False,
        }

        if _valid_geo(geo) and _is_place_like_result(geo.get("result_type"), item_type):
            lat = float(geo["lat"])
            lon = float(geo["lon"])

            if dest_lat is None or dest_lon is None or _haversine_km(dest_lat, dest_lon, lat, lon) <= radius_km:
                row["lat"] = lat
                row["lon"] = lon
                row["resolved"] = True
                row["address"] = geo.get("formatted")
                row["google_maps_url"] = _maps_url(name, destination, geo.get("formatted"))

        enriched.append(row)

    enriched.sort(key=lambda x: (not x["resolved"], x["name"].lower()))
    return enriched


def geocode_and_cluster_node_factory(geo_client, ors_client):
    def node(state: AtlasState) -> AtlasState:
        destination = state.get("destination", "")
        structured = state.get("structured_places_raw", {})

        destination_geo = geo_client.geocode_place(destination)

        attractions = _enrich_entity_list(
            structured.get("attractions", []), destination, destination_geo, geo_client, "attraction"
        )
        restaurants = _enrich_entity_list(
            structured.get("restaurants", []), destination, destination_geo, geo_client, "restaurant"
        )
        activities = _enrich_entity_list(
            structured.get("activities", []), destination, destination_geo, geo_client, "activity"
        )

        for src, enriched in [(structured.get("restaurants", []), restaurants)]:
            by_name = {x["name"]: x for x in src}
            for row in enriched:
                row["meal"] = by_name.get(row["name"], {}).get("meal", "any")

        for src, enriched in [(structured.get("attractions", []), attractions)]:
            by_name = {x["name"]: x for x in src}
            for row in enriched:
                row["best_time"] = by_name.get(row["name"], {}).get("best_time", "any")

        for src, enriched in [(structured.get("activities", []), activities)]:
            by_name = {x["name"]: x for x in src}
            for row in enriched:
                row["best_time"] = by_name.get(row["name"], {}).get("best_time", "any")

        return {
            "structured_places": {
                "destination_geo": destination_geo,
                "attractions": attractions,
                "restaurants": restaurants,
                "activities": activities,
            }
        }

    return node
