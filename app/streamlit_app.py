from __future__ import annotations

import os

import requests
import streamlit as st

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")
REQUEST_TIMEOUT = 180

st.set_page_config(page_title="Trip Planner", page_icon="🌍", layout="wide")


def init_state() -> None:
    defaults = {
        "backend_url": BACKEND_URL,
        "duration_days": 3,
        "travel_style": "luxury",
        "group_type": "solo",
        "selected_day": 1,
        "selected_attraction": None,
        "plan": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def fetch_plan(query: str) -> dict:
    payload = {
        "question": query,
        "duration_days": st.session_state.duration_days,
        "travel_style": st.session_state.travel_style,
        "group_type": st.session_state.group_type,
        "include_budget": True,
        "include_weather": True,
    }
    response = requests.post(
        f"{st.session_state.backend_url}/query",
        json=payload,
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()


def render_sidebar() -> None:
    with st.sidebar:
        st.subheader("Travel Preferences")
        st.selectbox("Travel Style", ["balanced", "budget", "luxury"], key="travel_style")
        st.selectbox("Group Type", ["solo", "couple", "family", "friends"], key="group_type")
        st.slider("Days", 1, 10, key="duration_days")


def render_summary(plan: dict) -> None:
    st.header(plan.get("destination", "Trip").title())

    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        st.markdown("**Weather**")
        st.write(plan.get("weather") or "Not available.")
    with c2, st.container(border=True):
        st.markdown("**Budget**")
        st.write(plan.get("budget") or "Not available.")


def render_attraction_details() -> None:
    item = st.session_state.get("selected_attraction")
    if not item:
        return

    st.markdown("---")
    st.subheader(item.get("display_name") or item["name"])

    if item.get("thumbnail"):
        st.image(item["thumbnail"], width=520)

    st.write(item.get("about") or "No summary available yet.")

    c1, c2 = st.columns(2)
    with c1:
        if item.get("google_maps_url"):
            st.link_button("Open in Google Maps", item["google_maps_url"])
    with c2:
        if item.get("wikipedia_url"):
            st.link_button("Open article", item["wikipedia_url"])


def render_days(plan: dict) -> None:
    left, right = st.columns([1, 2], gap="large")

    with left:
        st.subheader("Days")
        for day in plan.get("days", []):
            if st.button(f"Day {day['day']}", key=f"day_{day['day']}", use_container_width=True):
                st.session_state.selected_day = day["day"]
                st.session_state.selected_attraction = None

    with right:
        selected = next(
            (d for d in plan.get("days", []) if d["day"] == st.session_state.selected_day),
            None,
        )
        if not selected:
            return

        st.subheader(selected.get("title", f"Day {selected['day']}"))

        for item in selected.get("items", []):
            with st.container(border=True):
                top_left, top_right = st.columns([3, 1])
                with top_left:
                    st.caption(item["type"].title())
                    st.write(item["name"])
                    if item.get("address"):
                        st.caption(item["address"])
                    elif item.get("summary"):
                        st.caption(item["summary"])

                with top_right:
                    if item["type"] == "attraction" and st.button(
                        "Details",
                        key=f"details_{selected['day']}_{item['name']}",
                        use_container_width=True,
                    ):
                        st.session_state.selected_attraction = item

                if item.get("google_maps_url"):
                    st.link_button("Open in Google Maps", item["google_maps_url"])

        if selected.get("route_segments"):
            with st.expander("Route", expanded=False):
                for seg in selected["route_segments"]:
                    st.write(
                        f"- {seg['from']} → {seg['to']}: "
                        f"{seg['duration_min']} min, {seg['distance_miles']} miles by {seg['mode']}"
                    )

        render_attraction_details()


def main() -> None:
    init_state()
    render_sidebar()

    query = st.chat_input("Plan my trip...")

    if query:
        try:
            with st.spinner("Building your trip..."):
                st.session_state.plan = fetch_plan(query)
                st.session_state.selected_day = 1
                st.session_state.selected_attraction = None
        except requests.HTTPError as exc:
            st.error(f"Backend returned an error: {exc}")
        except requests.RequestException as exc:
            st.error(f"Could not connect to backend: {exc}")
        except Exception as exc:
            st.error(f"Unexpected error: {exc}")

    plan = st.session_state.plan
    if plan:
        if plan.get("needs_clarification"):
            st.info(plan.get("clarification_question") or "Could you share more details about your trip?")
            for warning in plan.get("warnings", []):
                st.warning(warning)
        else:
            for warning in plan.get("warnings", []):
                st.warning(warning)
            render_summary(plan)
            render_days(plan)


if __name__ == "__main__":
    main()
