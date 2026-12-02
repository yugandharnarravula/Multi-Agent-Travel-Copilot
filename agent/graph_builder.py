from __future__ import annotations

import logging
import os
from typing import Any

from langgraph.graph import END, START, StateGraph

from agent.nodes.attraction_details import attraction_details_node_factory
from agent.nodes.budget import budget_node_factory
from agent.nodes.clarify import clarify_node
from agent.nodes.critic import critic_node_factory
from agent.nodes.day_planner import day_planner_node_factory
from agent.nodes.discovery import discovery_node_factory
from agent.nodes.finalizer import finalizer_node
from agent.nodes.geocode_and_cluster import geocode_and_cluster_node_factory
from agent.nodes.intake import intake_node_factory
from agent.nodes.structurer import structurer_node_factory
from agent.nodes.weather import weather_node_factory
from agent.state import AtlasState
from tools.budget_tools import CalculatorTool
from tools.currency_tools import CurrencyConverterTool
from tools.place_tools import PlaceSearchTool
from tools.weather_tools import WeatherInfoTool
from utils.geoapify_client import GeoapifyClient
from utils.llm import get_role_model
from utils.ors_client import ORSClient
from utils.wikimedia_client import WikimediaClient

logger = logging.getLogger(__name__)


class GraphBuilder:
    def __init__(self, model_provider: str = "groq") -> None:
        self.model_provider = model_provider
        # Model per role (INTAKE_MODEL / STRUCTURE_MODEL / ... via env).
        self.intake_llm = get_role_model("intake")
        self.structure_llm = get_role_model("structure")
        self.critic_llm = get_role_model("critic")

        self.place_tools = PlaceSearchTool()
        self.weather_tools = WeatherInfoTool()
        self.calculator_tools = CalculatorTool()
        self.currency_tools = CurrencyConverterTool()

        self.geo_client = GeoapifyClient(os.getenv("GEOAPIFY_API_KEY", ""))
        self.ors_client = ORSClient(os.getenv("OPENROUTESERVICE_API_KEY", ""))
        self.wiki_client = WikimediaClient()

        self.intake = intake_node_factory(self.intake_llm)
        self.clarify = clarify_node
        self.discovery = discovery_node_factory(self.place_tools)
        self.structurer = structurer_node_factory(self.structure_llm)
        self.geocode_and_cluster = geocode_and_cluster_node_factory(self.geo_client, self.ors_client)
        self.day_planner = day_planner_node_factory(self.ors_client)
        self.attraction_details = attraction_details_node_factory(self.wiki_client)
        self.weather = weather_node_factory(self.weather_tools)
        self.budget = budget_node_factory(self.calculator_tools, self.currency_tools)
        self.critic = critic_node_factory(self.critic_llm)
        self.finalizer = finalizer_node

        self.graph: Any = None

    def _route_after_intake(self, state: AtlasState) -> str:
        if state.get("needs_clarification", False):
            return "clarify"
        return "discovery"

    def _route_after_discovery(self, state: AtlasState) -> str:
        return "structurer"

    def _route_after_structurer(self, state: AtlasState) -> str:
        return "geocode_and_cluster"

    def _route_after_geocode(self, state: AtlasState) -> str:
        return "day_planner"

    def _route_after_day_planner(self, state: AtlasState) -> str:
        return "attraction_details"

    def _route_after_details(self, state: AtlasState) -> str:
        route_plan = state.get("route_plan", {})
        if route_plan.get("needs_weather", False):
            return "weather"
        if route_plan.get("needs_budget", False):
            return "budget"
        return "critic"

    def _route_after_weather(self, state: AtlasState) -> str:
        route_plan = state.get("route_plan", {})
        if route_plan.get("needs_budget", False):
            return "budget"
        return "critic"

    def _route_after_critic(self, state: AtlasState) -> str:
        # Loop back to the day planner with feedback, bounded by MAX_REVISIONS
        # (the critic only sets needs_revision while revisions remain).
        if state.get("needs_revision", False):
            return "day_planner"
        return "finalizer"

    def build_graph(self):
        if self.graph is not None:
            return self.graph

        graph_builder = StateGraph(AtlasState)
        graph_builder.add_node("intake", self.intake)
        graph_builder.add_node("clarify", self.clarify)
        graph_builder.add_node("discovery", self.discovery)
        graph_builder.add_node("structurer", self.structurer)
        graph_builder.add_node("geocode_and_cluster", self.geocode_and_cluster)
        graph_builder.add_node("day_planner", self.day_planner)
        graph_builder.add_node("attraction_details", self.attraction_details)
        graph_builder.add_node("weather", self.weather)
        graph_builder.add_node("budget", self.budget)
        graph_builder.add_node("critic", self.critic)
        graph_builder.add_node("finalizer", self.finalizer)

        graph_builder.add_edge(START, "intake")
        graph_builder.add_conditional_edges(
            "intake", self._route_after_intake, {"clarify": "clarify", "discovery": "discovery"}
        )
        graph_builder.add_edge("clarify", END)
        graph_builder.add_conditional_edges("discovery", self._route_after_discovery)
        graph_builder.add_conditional_edges("structurer", self._route_after_structurer)
        graph_builder.add_conditional_edges("geocode_and_cluster", self._route_after_geocode)
        graph_builder.add_conditional_edges("day_planner", self._route_after_day_planner)
        graph_builder.add_conditional_edges("attraction_details", self._route_after_details)
        graph_builder.add_conditional_edges("weather", self._route_after_weather)
        graph_builder.add_edge("budget", "critic")
        graph_builder.add_conditional_edges(
            "critic", self._route_after_critic, {"day_planner": "day_planner", "finalizer": "finalizer"}
        )
        graph_builder.add_edge("finalizer", END)

        self.graph = graph_builder.compile()
        logger.info("Multi-agent graph compiled successfully.")
        return self.graph

    def __call__(self):
        return self.build_graph()
