"""Persistent local planning workflow. Each thread represents one approval decision."""
import json
import sqlite3
from datetime import date
from pathlib import Path
from threading import RLock
from uuid import uuid4
from typing import Literal

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, StateGraph

from ..models.v1 import Farm, HarvestPlan, Markets, OptimizeRequest
from ..optimizer.crisis import Actuals, Disruption, replan
from ..optimizer.scheduler import solve
from .providers import configured_provider
from .market import MarketComparisonRequest
from .state import IntelligenceState


class PlanningState(IntelligenceState, total=False):
    thread_id: str
    user_request: str
    resources: dict
    inventory: dict
    optimization: dict
    financial: dict
    validation: list[str]
    missing: list[str]
    approval: Literal["pending", "approved", "rejected"]
    saved: bool
    route: str
    comparisons: list[dict]
    narrative: str
    provider: str


TEXT = {
    "en": ("Estimated net return", "Scheduled sales", "Review the plan before approval", "Planning conflict"),
    "hi": ("अनुमानित शुद्ध आय", "निर्धारित बिक्री", "मंजूरी से पहले योजना की समीक्षा करें", "योजना में बाधा"),
    "bn": ("আনুমানিক নিট আয়", "নির্ধারিত বিক্রি", "অনুমোদনের আগে পরিকল্পনা দেখুন", "পরিকল্পনায় বাধা"),
}


def schedule(rows):
    return [{"day": row.day.isoformat(), "harvest_kg": row.harvested_kg, "workers": row.workers,
             "storage_kg": row.stored_kg, "sales_kg": row.sales_kg, "trips": row.trips} for row in rows]


class PlanningWorkflow:
    def __init__(self, path, intelligence=None, provider=None):
        if intelligence is None:
            from ..api.runtime import IntegratedIntelligence
            intelligence = IntegratedIntelligence()
        self.intelligence = intelligence
        self.provider = provider or configured_provider()
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.lock = RLock()
        self.db.execute("CREATE TABLE IF NOT EXISTS approved_workflow_plans(thread TEXT PRIMARY KEY, plan TEXT)")
        graph = StateGraph(PlanningState)
        nodes = {"coordinator": lambda s: {"approval": "pending"}, "weather": self.weather,
                 "market": self.market, "resource": lambda s: {"resources": s["farm"]["resources"]},
                 "combine": self.combine, "normal": lambda s: {"route": "normal"},
                 "crisis": lambda s: {"route": "crisis"}, "optimizer": self.optimize,
                 "finance": self.finance, "validate": self.validate, "advisor": self.advise,
                 "conflict": self.conflict, "human": lambda s: {"approval": s["approval"]}, "save": self.save}
        for name, node in nodes.items():
            graph.add_node(name, node)
        graph.set_entry_point("coordinator")
        for name in ("weather", "market", "resource"):
            graph.add_edge("coordinator", name)
        graph.add_edge(["weather", "market", "resource"], "combine")
        graph.add_conditional_edges("combine", lambda s: "crisis" if s.get("crisis_event") else "normal",
                                    {n:n for n in ("normal","crisis")})
        for name in ("normal", "crisis"):
            graph.add_edge(name, "optimizer")
        graph.add_edge("optimizer", "finance")
        graph.add_edge("finance", "validate")
        graph.add_conditional_edges("validate", lambda s: "conflict" if s["validation"] else "advisor",
                                    {n:n for n in ("conflict","advisor")})
        graph.add_edge("conflict", END)
        graph.add_edge("advisor", "human")
        graph.add_conditional_edges("human", lambda s: "save" if s["approval"] == "approved" else END,
                                    {"save":"save", END:END})
        graph.add_edge("save", END)
        self.graph = graph.compile(checkpointer=SqliteSaver(self.db), interrupt_before=["human"])

    def collect(self, s, method):
        farm = Farm.model_validate(s["farm"])
        return method(farm, as_of=date.fromisoformat(s["as_of"]))

    def weather(self, s):
        try:
            report = self.collect(s, self.intelligence.get_weather_report)
            return {"weather_report": report.model_dump(mode="json"), "weather_forecast": report.forecast.model_dump(mode="json")}
        except (ValueError, RuntimeError, OSError):
            return {"weather_report": None}

    def market(self, s):
        if s.get("markets"):
            return {"markets": s["markets"]}
        try:
            report = self.collect(s, self.intelligence.get_market_report)
            comparisons = [report.compare(MarketComparisonRequest(crop_id=crop["id"],
                quantity_kg=crop["quantity_kg"], remaining_truck_kg=s["farm"]["resources"]["truck_kg_per_day"]
            )).model_dump(mode="json") for crop in s["farm"]["crops"]]
            return {"market_report": report.model_dump(mode="json"), "markets": report.markets.model_dump(mode="json"),
                    "comparisons": comparisons}
        except (ValueError, RuntimeError, OSError):
            return {"markets": None}

    def combine(self, s):
        return {"missing": [key for key in ("weather_report", "markets") if not s.get(key)]}

    def optimize(self, s):
        if s["missing"]:
            return {"optimization": {}, "errors": s["missing"]}
        farm = Farm.model_validate(s["farm"])
        markets = Markets.model_validate(s["markets"])
        req = OptimizeRequest(farm_id=farm.id, as_of=s["as_of"], through=s["through"])
        try:
            if s["route"] == "crisis":
                inv = s["inventory"]
                actual = Actuals(opening_batches={(c,date.fromisoformat(d)): kg for c,d,kg in inv.get("batches", [])},
                                 remaining_standing_kg=inv.get("standing", {}), committed_cost_paise=inv.get("cost", 0),
                                 realized_revenue_paise=inv.get("revenue", 0))
                comp = replan(HarvestPlan.model_validate(s["prior_plan"]), farm, markets, req, actual,
                              Disruption.model_validate(s["crisis_event"]))
                out = {"status": comp.revised.status, "days": schedule(comp.revised.future),
                       "net": comp.revised.net_paise, "baseline_net": comp.baseline.net_paise,
                       "loss_avoided": comp.loss_avoided_paise}
            else:
                from ..api.allocations import build_allocations
                from ..optimizer.profit import Tariff
                forecast = s.get("weather_forecast") or {}
                penalties = {(c.id, date.fromisoformat(day["day"])): 100 for day in forecast.get("days", [])
                             if day["frost_risk_pct"] >= 40 for c in farm.crops}
                result = solve(farm, markets, req, tariff=Tariff(weather_paise_per_harvested_kg=penalties))
                out = {"status": result.status, "days": schedule(result.schedule), **(result.amounts_paise or {})}
                if result.amounts_paise is not None:
                    out["allocations"] = [a.model_dump(mode="json") for a in build_allocations(result, markets)]
            return {"optimization": out, "errors": []}
        except (ValueError, KeyError) as exc:
            return {"optimization": {}, "errors": [str(exc)]}

    def finance(self, s):
        out = s["optimization"]
        financial = {key: out[key] for key in ("net", "cost", "revenue", "baseline_net") if key in out}
        if "revenue" in financial:
            financial["net"] = financial["revenue"] - financial["cost"]
        if financial.get("baseline_net") is not None and financial.get("net") is not None:
            financial["loss_avoided"] = financial["net"] - financial["baseline_net"]
        return {"financial": financial}

    def validate(self, s):
        out = s["optimization"]
        errors = list(s["errors"])
        if out.get("status") not in ("optimal","feasible"):
            errors.append("No feasible allocation")
        elif not any(sum(sum(load.values()) for load in d["sales_kg"].values()) for d in out["days"]):
            errors.append("No saleable allocation under available resources and quotes")
        elif "cost" in out and out["net"] != out["revenue"] - out["cost"]:
            errors.append("Financial reconciliation failed")
        return {"validation": errors}

    def advise(self, s):
        net, sales, review, _ = TEXT[s["language"]]
        value = s["financial"]["net"]
        amount = f"{'-' if value < 0 else ''}₹{abs(value)//100}.{abs(value)%100:02d}"
        kg = sum(sum(load.values()) for row in s["optimization"]["days"] for load in row["sales_kg"].values())
        facts = [f"{net} {amount}.", f"{sales} {kg} kg."]
        evidence = {k:s.get(k) for k in ("financial","optimization","weather_report","market_report","resources",
                                           "crisis_event","comparisons","language","user_request","validation")}
        try:
            index = self.provider.choose(evidence, facts)
            source = type(self.provider).__name__
        except Exception as exc:
            index, source = 0, "template"
            evidence["provider_error"] = type(exc).__name__
        return {"evidence": evidence, "provider": source, "narrative": " ".join([facts[index],facts[1-index],review])}

    def conflict(self, s):
        return {"narrative": TEXT[s["language"]][3] + " — " + ", ".join(s["validation"])}

    def save(self, s):
        if s["approval"] != "approved" or s["validation"]:
            raise ValueError("Valid plan and explicit approval required")
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO approved_workflow_plans VALUES (?,?)",
                            (s["thread_id"], json.dumps(s["optimization"])))
        return {"saved": True}

    def start(self, farm, request, message, *, language="en", prior_plan=None, disruption=None, inventory=None, markets=None, market_report=None):
        if request.farm_id != farm.id or language not in TEXT:
            raise ValueError("Invalid farm or language")
        if inventory and not disruption:
            raise ValueError("Opening inventory requires a crisis snapshot")
        thread = str(uuid4())
        state = dict(thread_id=thread, user_request=message, farm=farm.model_dump(mode="json"),
                     language=language, as_of=request.as_of.isoformat(), through=request.through.isoformat(),
                     prior_plan=prior_plan.model_dump(mode="json") if prior_plan else None,
                     crisis_event=disruption.model_dump(mode="json") if disruption else None,
                     markets=markets.model_dump(mode="json") if markets else None,
                     market_report=market_report.model_dump(mode="json") if market_report else None,
                     inventory=inventory or {}, saved=False)
        with self.lock:
            return self.graph.invoke(state, {"configurable":{"thread_id":thread}})

    def resume(self, thread, approve):
        config = {"configurable":{"thread_id":thread}}
        with self.lock:
            snapshot = self.graph.get_state(config)
            if snapshot.next != ("human",) or type(approve) is not bool:
                raise ValueError("Expected a pending approval and explicit boolean")
            self.graph.update_state(config, {"approval":"approved" if approve else "rejected"}, as_node="advisor")
            return self.graph.invoke(None, config)
