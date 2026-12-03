from __future__ import annotations

import logging

from agent.state import AtlasState

logger = logging.getLogger(__name__)

CITY_COST_INDEX = {
    "new york city": 2.0,
    "new york": 2.0,
    "san francisco": 1.9,
    "london": 1.8,
    "paris": 1.6,
    "tokyo": 1.6,
    "singapore": 1.8,
    "zurich": 2.1,
    "dubai": 1.6,
    "new delhi": 0.8,
    "delhi": 0.8,
    "mumbai": 1.0,
    "bangkok": 0.75,
    "bali": 0.7,
    "istanbul": 0.85,
    "dallas": 1.2,
}

COUNTRY_COST_INDEX = {
    "india": 0.8,
    "thailand": 0.75,
    "indonesia": 0.7,
    "vietnam": 0.65,
    "france": 1.45,
    "united states": 1.6,
    "usa": 1.6,
    "united kingdom": 1.75,
    "uk": 1.75,
    "japan": 1.45,
    "singapore": 1.8,
    "switzerland": 2.0,
    "uae": 1.5,
}


def _destination_cost_index(state: AtlasState) -> float:
    destination = (state.get("destination") or "").lower().strip()
    if destination in CITY_COST_INDEX:
        return CITY_COST_INDEX[destination]

    destination_geo = state.get("structured_places", {}).get("destination_geo", {})
    country = str(destination_geo.get("country", "")).lower().strip()
    if country in COUNTRY_COST_INDEX:
        return COUNTRY_COST_INDEX[country]

    return 1.0


def _style_hotel_base(style: str) -> float:
    if style == "budget":
        return 55.0
    if style == "luxury":
        return 260.0
    return 130.0


def _style_food_base(style: str) -> tuple[float, float]:
    if style == "budget":
        return 12.0, 18.0
    if style == "luxury":
        return 40.0, 75.0
    return 20.0, 35.0


def _style_activity_base(style: str) -> float:
    if style == "budget":
        return 10.0
    if style == "luxury":
        return 45.0
    return 20.0


def _style_transport_base(style: str) -> float:
    if style == "budget":
        return 8.0
    if style == "luxury":
        return 30.0
    return 15.0


# Assumed party size and hotel rooms per group type. Meals/activities/transport
# scale with headcount; hotel scales with rooms (two guests share a room).
_GROUP_SIZING = {
    "solo": (1, 1),
    "couple": (2, 1),
    "family": (4, 2),
    "friends": (3, 2),
    "business": (1, 1),
}


def _group_sizing(group: str) -> tuple[int, int]:
    return _GROUP_SIZING.get((group or "").lower().strip(), (1, 1))


def _is_lunch_item(item: dict) -> bool:
    if item.get("type") != "restaurant":
        return False
    slot = str(item.get("slot", "")).lower()
    return "lunch" in slot or slot == "12:00-13:30"


def _is_dinner_item(item: dict) -> bool:
    if item.get("type") != "restaurant":
        return False
    slot = str(item.get("slot", "")).lower()
    return "dinner" in slot or slot == "19:00-20:30"


def budget_node_factory(currency_tool):
    def budget_node(state: AtlasState) -> AtlasState:
        days = state.get("duration_days", 3)
        style = state.get("travel_style", "balanced")
        group_type = state.get("group_type", "solo")
        party, rooms = _group_sizing(group_type)
        index_value = _destination_cost_index(state)

        # Per-person-per-day rates (hotel is per room-night).
        hotel_per_night = _style_hotel_base(style) * index_value
        lunch_base, dinner_base = _style_food_base(style)
        lunch_cost = lunch_base * index_value
        dinner_cost = dinner_base * index_value
        activity_cost = _style_activity_base(style) * index_value
        transport_cost = _style_transport_base(style) * index_value

        # Per-day displayed figures scaled for the group (rooms / headcount).
        hotel_per_day = hotel_per_night * rooms
        meals_per_day = (lunch_cost + dinner_cost) * party
        activity_per_day = activity_cost * party
        transport_per_day = transport_cost * party

        day_plans = state.get("day_plans", [])
        hotel_total = hotel_per_night * days * rooms

        total_lunch = 0.0
        total_dinner = 0.0
        total_activity = 0.0
        total_transport = 0.0

        for day in day_plans:
            items = day.get("items", [])

            has_lunch = any(_is_lunch_item(i) for i in items)
            has_dinner = any(_is_dinner_item(i) for i in items)
            has_activity = any(i.get("type") == "activity" for i in items)

            if has_lunch:
                total_lunch += lunch_cost * party
            if has_dinner:
                total_dinner += dinner_cost * party
            if has_activity:
                total_activity += activity_cost * party

            total_transport += transport_cost * party

        total_cost = hotel_total + total_lunch + total_dinner + total_activity + total_transport
        food_total = total_lunch + total_dinner
        daily_budget = total_cost / max(days, 1)

        destination_geo = state.get("structured_places", {}).get("destination_geo", {})
        country = str(destination_geo.get("country", "")).lower().strip()
        warnings = list(state.get("warnings", []))

        # Show the whole budget in the destination's local currency when we know
        # it, so the breakdown and the total don't mix USD with a lone EUR line.
        # The model is in USD; we fetch the USD->local rate once and scale every
        # line by it (falling back to USD if the conversion is unavailable).
        currency_map = {
            "india": "INR",
            "france": "EUR",
            "germany": "EUR",
            "italy": "EUR",
            "spain": "EUR",
            "japan": "JPY",
        }
        ccy = "USD"
        rate = 1.0
        target_ccy = currency_map.get(country)
        if target_ccy:
            try:
                rate = float(
                    currency_tool.currency_converter_tool_list[0].invoke(
                        {"amount": 1.0, "from_currency": "USD", "to_currency": target_ccy}
                    )
                )
                ccy = target_ccy
            except Exception as exc:
                logger.warning("currency conversion failed: %s", exc)
                warnings.append("budget: currency conversion unavailable; showing USD only")

        # These are modelled figures (style base rate x local cost index), not live
        # prices, so we present each line as a range rather than a false-precision
        # single number. LOW/HIGH bracket the point estimate by about -15%/+20%.
        def rng(point: float) -> str:
            return f"{point * 0.85 * rate:,.0f}-{point * 1.2 * rate:,.0f}"

        style_label = style if style in {"budget", "luxury"} else "balanced"
        total_low = total_cost * 0.85
        total_high = total_cost * 1.2

        party_label = f"{party} person" if party == 1 else f"{party} people"
        lines = [
            f"Estimated cost (planning estimate, {style_label} style, {group_type} / {party_label} - not live prices)",
            "",
            f"Per day ({ccy}):",
            f"  Hotel:      {rng(hotel_per_day)}",
            f"  Meals:      {rng(meals_per_day)}",
            f"  Activities: {rng(activity_per_day)}",
            f"  Transport:  {rng(transport_per_day)}",
            "",
            f"Trip total ({days} day{'s' if days != 1 else ''}): "
            f"{total_low * rate:,.0f}-{total_high * rate:,.0f} {ccy}",
            f"  - Hotel:      {rng(hotel_total)}",
            f"  - Food:       {rng(food_total)}",
            f"  - Activities: {rng(total_activity)}",
            f"  - Transport:  {rng(total_transport)}",
            f"  - Daily avg:  {rng(daily_budget)}",
        ]
        if ccy != "USD":
            lines.append(f"  (USD basis: {total_low:,.0f}-{total_high:,.0f} USD)")

        lines += [
            "",
            f"Assumptions: {party_label} in {rooms} room{'s' if rooms != 1 else ''}, ~2 meals/day,",
            "local transport with short taxis. Actual prices vary by season and bookings.",
        ]

        return {"budget": "\n".join(lines), "warnings": warnings}

    return budget_node
