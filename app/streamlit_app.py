from __future__ import annotations

import os

import requests
import streamlit as st


def resolve_backend_url() -> str:
    """Backend URL from Streamlit Cloud secrets, then env, then localhost.

    On Streamlit Community Cloud set `BACKEND_URL` in the app's Secrets; locally
    it falls back to the BACKEND_URL env var or localhost.
    """
    try:
        if "BACKEND_URL" in st.secrets:
            return str(st.secrets["BACKEND_URL"]).rstrip("/")
    except Exception:
        pass  # no secrets.toml configured (e.g. local dev)
    return os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/")


BACKEND_URL = resolve_backend_url()
REQUEST_TIMEOUT = 180

st.set_page_config(page_title="Trip Planner", page_icon="🌍", layout="wide")

_TYPE_ICON = {"attraction": "📍", "restaurant": "🍽️", "activity": "🎭"}
_SLOT_ICON = {
    "Morning": "🌅",
    "Lunch": "🥗",
    "Afternoon": "☀️",
    "Late Afternoon": "🌇",
    "Dinner": "🍷",
    "Evening": "✨",
}


def inject_css() -> None:
    st.markdown(
        """
        <style>
          :root { --accent: #ff5a5f; --accent2: #ff8e53; }
          .block-container { padding-top: 2.2rem; max-width: 1200px; }
          /* Hero header */
          .trip-hero {
            background: linear-gradient(120deg, var(--accent) 0%, var(--accent2) 100%);
            border-radius: 18px; padding: 1.6rem 1.8rem; margin-bottom: 1.2rem;
            box-shadow: 0 8px 28px rgba(255,90,95,.25);
          }
          .trip-hero h1 { color: #fff; margin: 0; font-size: 2.1rem; font-weight: 800; letter-spacing:-.5px;}
          .trip-chips { margin-top: .7rem; }
          .chip {
            display:inline-block; background: rgba(255,255,255,.22); color:#fff;
            padding: .28rem .8rem; border-radius: 999px; font-size:.86rem;
            font-weight:600; margin-right:.5rem; backdrop-filter: blur(4px);
          }
          /* Itinerary cards */
          div[data-testid="stVerticalBlockBorderWrapper"] {
            border-radius: 14px !important; transition: transform .12s ease, box-shadow .12s ease;
          }
          div[data-testid="stVerticalBlockBorderWrapper"]:hover {
            transform: translateY(-2px); box-shadow: 0 6px 20px rgba(0,0,0,.18);
          }
          .slot-tag { color: var(--accent); font-weight:700; font-size:.78rem; text-transform:uppercase; letter-spacing:.5px;}
          .place-name { font-size:1.08rem; font-weight:700; margin:.1rem 0 .15rem; }
          /* Day buttons */
          section[data-testid="stSidebar"] { background: #0f1116; }
          .stButton>button { border-radius: 10px; font-weight:600; }
        </style>
        """,
        unsafe_allow_html=True,
    )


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


def _payload(query: str) -> dict:
    return {
        "question": query,
        "duration_days": st.session_state.duration_days,
        "travel_style": st.session_state.travel_style,
        "group_type": st.session_state.group_type,
        "include_budget": True,
        "include_weather": True,
    }


def fetch_plan(query: str) -> dict:
    response = requests.post(
        f"{st.session_state.backend_url}/query",
        json=_payload(query),
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()


_NODE_LABELS = {
    "intake": "Understanding your request",
    "discovery": "Searching attractions, food & activities",
    "structurer": "Structuring places",
    "geocode_and_cluster": "Geocoding & clustering",
    "day_planner": "Planning your days",
    "attraction_details": "Fetching attraction details",
    "weather": "Checking the weather",
    "budget": "Estimating budget",
    "critic": "Reviewing the plan",
    "finalizer": "Finalizing",
    "clarify": "Need a clarification",
}


def fetch_plan_streaming(query: str, status) -> dict:
    """Consume the SSE /query/stream endpoint, updating a status widget per node."""
    import json

    final: dict = {}
    with requests.post(
        f"{st.session_state.backend_url}/query/stream",
        json=_payload(query),
        timeout=REQUEST_TIMEOUT,
        stream=True,
    ) as resp:
        resp.raise_for_status()
        event = None
        for raw in resp.iter_lines(decode_unicode=True):
            if not raw:
                continue
            if raw.startswith("event:"):
                event = raw.split(":", 1)[1].strip()
            elif raw.startswith("data:"):
                data = json.loads(raw.split(":", 1)[1].strip())
                if event == "node":
                    status.update(label=_NODE_LABELS.get(data.get("node"), data.get("node")))
                elif event == "result":
                    final = data
    return final


def render_sidebar() -> None:
    with st.sidebar:
        st.markdown("## 🧭 Trip Planner")
        st.caption("Set your preferences, then describe your trip below.")
        st.subheader("Travel Preferences")
        st.selectbox("Travel Style", ["balanced", "budget", "luxury"], key="travel_style")
        st.selectbox("Group Type", ["solo", "couple", "family", "friends"], key="group_type")
        st.slider("Days", 1, 10, key="duration_days")


def send_feedback(trace_id: str, rating: int, issue_type: str = "") -> None:
    try:
        requests.post(
            f"{st.session_state.backend_url}/feedback",
            json={"trace_id": trace_id, "rating": rating, "issue_type": issue_type},
            timeout=10,
        )
        st.toast("Thanks for the feedback!")
    except requests.RequestException:
        st.toast("Could not send feedback.")


def render_feedback(plan: dict) -> None:
    trace_id = plan.get("trace_id")
    if not trace_id:
        return
    st.markdown("---")
    cols = st.columns([1, 1, 6])
    with cols[0]:
        if st.button("👍", key=f"up_{trace_id}"):
            send_feedback(trace_id, 1)
    with cols[1]:
        if st.button("👎", key=f"down_{trace_id}"):
            send_feedback(trace_id, -1, issue_type="thumbs_down")


def render_summary(plan: dict) -> None:
    dest = plan.get("destination", "Trip").title()
    days = plan.get("duration_days") or st.session_state.duration_days
    style = st.session_state.travel_style
    group = st.session_state.group_type
    st.markdown(
        f"""
        <div class="trip-hero">
          <h1>🌍 {dest}</h1>
          <div class="trip-chips">
            <span class="chip">🗓️ {days} days</span>
            <span class="chip">✨ {style.title()}</span>
            <span class="chip">👥 {group.title()}</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        st.markdown("**🌤️ Weather**")
        st.write(plan.get("weather") or "Not available.")
    with c2, st.container(border=True):
        st.markdown("**💰 Budget**")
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

        # Map of the day's geocoded places.
        coords = [
            {"lat": float(i["lat"]), "lon": float(i["lon"])}
            for i in selected.get("items", [])
            if i.get("lat") is not None and i.get("lon") is not None
        ]
        if coords:
            import pandas as pd

            st.map(pd.DataFrame(coords), size=60)

        for item in selected.get("items", []):
            with st.container(border=True):
                top_left, top_right = st.columns([3, 1])
                with top_left:
                    slot = item.get("slot", "")
                    icon = _TYPE_ICON.get(item["type"], "📍")
                    slot_icon = _SLOT_ICON.get(slot, "")
                    st.markdown(
                        f"<span class='slot-tag'>{slot_icon} {slot} · {item['type'].title()}</span>"
                        f"<div class='place-name'>{icon} {item['name']}</div>",
                        unsafe_allow_html=True,
                    )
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
    inject_css()
    render_sidebar()

    query = st.chat_input("Plan my trip...")

    if query:
        try:
            with st.status("Building your trip...", expanded=False) as status:
                try:
                    st.session_state.plan = fetch_plan_streaming(query, status)
                except requests.RequestException:
                    # Fall back to the non-streaming endpoint.
                    st.session_state.plan = fetch_plan(query)
                status.update(label="Done", state="complete")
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
            render_feedback(plan)


if __name__ == "__main__":
    main()
