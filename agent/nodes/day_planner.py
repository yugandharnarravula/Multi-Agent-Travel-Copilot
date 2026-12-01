from __future__ import annotations

from agent.state import AtlasState


def _prefer_resolved(items: list[dict]) -> list[dict]:
    return sorted(items, key=lambda x: (not x.get("resolved", False), x["name"].lower()))


def _unique_only(items: list[dict]) -> list[dict]:
    result = []
    seen = set()
    for item in items:
        key = item["name"].lower()
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


def _pick_global(pool: list[dict], used_global: set[str], banned_today: set[str]) -> dict | None:
    for item in pool:
        key = item["name"].lower()
        if key not in used_global and key not in banned_today:
            used_global.add(key)
            banned_today.add(key)
            return item

    for item in pool:
        key = item["name"].lower()
        if key not in banned_today:
            banned_today.add(key)
            return item

    return None


def _day_title(a1: dict | None, a2: dict | None, a3: dict | None, destination: str) -> str:
    picks = [x["name"] for x in [a1, a2, a3] if x]
    if len(picks) >= 2:
        return f"{picks[0]} and {picks[1]}"
    if len(picks) == 1:
        return picks[0]
    return f"Explore {destination.title()}"


def _choose_route_profile(distance_miles: float) -> str:
    return "foot-walking" if distance_miles <= 2.5 else "driving-car"


def _routable_points(items: list[dict]) -> list[dict]:
    return [item for item in items if item.get("lat") is not None and item.get("lon") is not None]


def day_planner_node_factory(ors_client):
    def node(state: AtlasState) -> AtlasState:
        destination = state.get("destination", "")
        days = state.get("duration_days", 3)

        structured = state.get("structured_places", {})
        attractions = _unique_only(_prefer_resolved(structured.get("attractions", [])))
        restaurants = _unique_only(_prefer_resolved(structured.get("restaurants", [])))
        activities = _unique_only(_prefer_resolved(structured.get("activities", [])))

        morning_pool = [a for a in attractions if a.get("best_time") in {"morning", "any"}] or attractions
        afternoon_pool = [a for a in attractions if a.get("best_time") in {"afternoon", "any"}] or attractions

        lunch_pool = [r for r in restaurants if r.get("meal") in {"lunch", "any"}] or restaurants
        dinner_pool = [r for r in restaurants if r.get("meal") in {"dinner", "any"}] or restaurants

        activity_pool = [a for a in activities if a.get("best_time") in {"evening", "afternoon", "any"}]

        used_attractions_global: set[str] = set()
        used_restaurants_global: set[str] = set()
        used_activities_global: set[str] = set()

        day_plans = []

        for day in range(days):
            used_today: set[str] = set()

            a1 = _pick_global(morning_pool, used_attractions_global, used_today)
            a2 = _pick_global(afternoon_pool, used_attractions_global, used_today)
            a3 = _pick_global(attractions, used_attractions_global, used_today)

            lunch = _pick_global(lunch_pool, used_restaurants_global, used_today)
            dinner = _pick_global(dinner_pool, used_restaurants_global, used_today)

            activity = None
            if activity_pool:
                activity = _pick_global(activity_pool, used_activities_global, used_today)

            items = []
            for item_type, slot, item in [
                ("attraction", "Morning", a1),
                ("restaurant", "Lunch", lunch),
                ("attraction", "Afternoon", a2),
                ("attraction", "Late Afternoon", a3),
                ("restaurant", "Dinner", dinner),
                ("activity", "Evening", activity),
            ]:
                if item:
                    items.append(
                        {
                            "type": item_type,
                            "slot": slot,
                            **item,
                        }
                    )

            route_segments = []
            route_points = _routable_points(items)

            for i in range(len(route_points) - 1):
                start = route_points[i]
                end = route_points[i + 1]

                approx_distance_miles = 999.0
                if (
                    start.get("lat") is not None
                    and start.get("lon") is not None
                    and end.get("lat") is not None
                    and end.get("lon") is not None
                ):
                    lat_diff = abs(float(start["lat"]) - float(end["lat"]))
                    lon_diff = abs(float(start["lon"]) - float(end["lon"]))
                    approx_distance_miles = ((lat_diff**2 + lon_diff**2) ** 0.5) * 69

                profile = _choose_route_profile(approx_distance_miles)

                route = ors_client.get_route(
                    start["lon"],
                    start["lat"],
                    end["lon"],
                    end["lat"],
                    profile=profile,
                )

                if route:
                    summary = ors_client.extract_summary(route)
                    if summary["duration_min"] is not None and summary["distance_km"] is not None:
                        mode_label = "walking" if profile == "foot-walking" else "car"
                        distance_miles = round(summary["distance_km"] * 0.621371, 2)

                        route_segments.append(
                            {
                                "from": start["name"],
                                "to": end["name"],
                                "duration_min": summary["duration_min"],
                                "distance_miles": distance_miles,
                                "mode": mode_label,
                            }
                        )

            day_plans.append(
                {
                    "day": day + 1,
                    "title": _day_title(a1, a2, a3, destination),
                    "items": items,
                    "route_segments": route_segments,
                }
            )

        return {"day_plans": day_plans}

    return node
