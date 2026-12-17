"""Unit tests for typed LangGraph state, Bedrock client interface, and grounded fallbacks."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from backend.app.intelligence.advisor import (
    BedrockConfig,
    BedrockExplanationClient,
    IntelligenceAdvisor,
)
from backend.app.intelligence.state import IntelligenceState, create_initial_state
from backend.app.models import v1

FIXTURES = Path(__file__).resolve().parents[4] / "contracts" / "fixtures"


def _load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


class _StubBedrockRuntime:
    def __init__(self, *, text: str | None = None, exc: Exception | None = None, raw: dict | None = None) -> None:
        self._text = text
        self._exc = exc
        self._raw = raw
        self.calls = 0

    def converse(self, *, modelId: str, messages: list, system: list, inferenceConfig: dict) -> dict:
        self.calls += 1
        if self._exc is not None:
            raise self._exc
        if self._raw is not None:
            return self._raw
        return {
            "output": {
                "message": {
                    "role": "assistant",
                    "content": [{"text": self._text or ""}],
                }
            }
        }


class TestStateAndAdvisorExplanation(unittest.TestCase):
    def test_state_typing_compatible_with_langgraph(self) -> None:
        farm = _load_fixture("get_farm.response")
        plan = _load_fixture("optimize.response")["plan"]
        state = create_initial_state(
            request_kind="optimize",
            farm=farm,
            as_of="2026-12-19",
            through="2026-12-30",
            plan=plan,
        )
        self.assertEqual(state["farm_id"], "wb-01")
        self.assertEqual(state["request_kind"], "optimize")

        try:
            from langgraph.graph import StateGraph

            graph = StateGraph(IntelligenceState)
            graph.add_node("noop", lambda s: s)
            graph.set_entry_point("noop")
            graph.set_finish_point("noop")
            compiled = graph.compile()
            out = compiled.invoke(state)
            self.assertEqual(out["farm_id"], "wb-01")
        except ImportError:
            pass

    def test_explanation_bedrock_valid_grounded_response(self) -> None:
        farm = _load_fixture("get_farm.response")
        plan = _load_fixture("optimize.response")["plan"]
        state = create_initial_state(
            request_kind="optimize",
            farm=farm,
            as_of="2026-12-19",
            through="2026-12-30",
            plan=plan,
        )

        bedrock_json = json.dumps(
            {
                "summary": "Harvest 4900 kg across the window for estimated net ₹1,51,800.",
                "reasons": [
                    "Tomato (700 kg) is picked first on 2026-12-19.",
                    "Strawberry (300 kg) finishes inside its window ending 2026-12-23.",
                ],
                "assumptions": ["Verified solver totals used."],
            }
        )
        runtime = _StubBedrockRuntime(text=bedrock_json)
        advisor = IntelligenceAdvisor(
            BedrockExplanationClient(BedrockConfig(enabled=True), runtime_client=runtime)
        )
        result = advisor.explain(state)

        self.assertEqual(runtime.calls, 1)
        self.assertFalse(result.used_fallback)
        self.assertTrue(result.bedrock_attempted)
        self.assertEqual(result.explanation.generator, "bedrock")
        # Demo disclosure automatically preserved in assumptions
        self.assertTrue(any("synthetic" in a.lower() or "demo" in a.lower() for a in result.explanation.assumptions))
        v1.AIExplanation.model_validate(result.explanation.model_dump())

    def test_explanation_bedrock_failure_triggers_deterministic_fallback(self) -> None:
        farm = _load_fixture("get_farm.response")
        plan = _load_fixture("optimize.response")["plan"]
        state = create_initial_state(
            request_kind="optimize",
            farm=farm,
            as_of="2026-12-19",
            through="2026-12-30",
            plan=plan,
        )

        runtime = _StubBedrockRuntime(exc=TimeoutError("Bedrock read timeout"))
        advisor = IntelligenceAdvisor(
            BedrockExplanationClient(BedrockConfig(enabled=True), runtime_client=runtime)
        )
        result = advisor.explain(state)

        self.assertTrue(result.used_fallback)
        self.assertTrue(result.bedrock_attempted)
        self.assertEqual(result.explanation.generator, "rules")
        self.assertIn("₹1,51,800", result.explanation.summary)
        self.assertIn("timeout", (result.error or "").lower())
        v1.AIExplanation.model_validate(result.explanation.model_dump())

    def test_explanation_bedrock_invalid_and_ungrounded_outputs_fallback(self) -> None:
        farm = _load_fixture("get_farm.response")
        plan = _load_fixture("optimize.response")["plan"]
        state = create_initial_state(
            request_kind="optimize",
            farm=farm,
            as_of="2026-12-19",
            through="2026-12-30",
            plan=plan,
        )

        bad_cases = [
            _StubBedrockRuntime(raw={"unexpected": {}}),
            _StubBedrockRuntime(text="not json at all"),
            _StubBedrockRuntime(text=json.dumps({"summary": "Missing reasons", "reasons": [], "assumptions": []})),
            _StubBedrockRuntime(
                text=json.dumps(
                    {
                        "summary": "Expected net profit is ₹9,99,999 for 4900 kg.",
                        "reasons": ["Fabricated bonus price."],
                        "assumptions": [],
                    }
                )
            ),
        ]

        for runtime in bad_cases:
            advisor = IntelligenceAdvisor(
                BedrockExplanationClient(BedrockConfig(enabled=True), runtime_client=runtime)
            )
            result = advisor.explain(state)
            self.assertTrue(result.used_fallback)
            self.assertEqual(result.explanation.generator, "rules")
            v1.AIExplanation.model_validate(result.explanation.model_dump())

    def test_explanation_deterministic_rules_for_replan_and_simulate(self) -> None:
        farm = _load_fixture("get_farm.response")
        orig_plan = _load_fixture("optimize.response")["plan"]
        replan_req = _load_fixture("replan.request")
        replan_resp = _load_fixture("replan.response")
        sim_resp = _load_fixture("simulate.response")

        replan_state = create_initial_state(
            request_kind="replan",
            farm=farm,
            as_of="2026-12-19",
            through="2026-12-30",
            plan=replan_resp["plan"],
            prior_plan=orig_plan,
            crisis_event=replan_req["event"],
        )
        sim_state = create_initial_state(
            request_kind="simulate",
            farm=farm,
            as_of="2026-12-19",
            simulation=sim_resp,
        )

        advisor = IntelligenceAdvisor(BedrockExplanationClient(BedrockConfig(enabled=False)))

        replan_res = advisor.explain(replan_state)
        self.assertFalse(replan_res.bedrock_attempted)
        self.assertEqual(replan_res.explanation.generator, "rules")
        self.assertIn("worker_shortage", replan_res.explanation.summary)
        self.assertIn("₹1,53,700", replan_res.explanation.summary)

        sim_res = advisor.explain(sim_state)
        self.assertEqual(sim_res.explanation.generator, "rules")
        self.assertIn("wait", sim_res.explanation.summary.lower())
        self.assertIn("₹17,850", sim_res.explanation.summary)


if __name__ == "__main__":
    unittest.main()
