import pytest
from backend.app.intelligence.workflow import PlanningWorkflow
from backend.app.intelligence.providers import BedrockLLM
from backend.app.optimizer.test_optimizer import example
from backend.app.optimizer.crisis import Disruption
from backend.app.models.v1 import HarvestPlan
from unittest.mock import Mock


def test_normal_restart_and_threads(tmp_path):
    farm, _, req = example()
    path = tmp_path / "threads.db"
    workflow = PlanningWorkflow(path)
    a = workflow.start(farm, req, "Plan my harvest", language="hi")
    b = workflow.start(farm, req, "Plan my harvest", language="bn")
    assert a["provider"] == "MockLLM" and "आय" in a["narrative"]
    assert "আয়" in b["narrative"] and a["thread_id"] != b["thread_id"]
    assert workflow.db.execute("select count(*) from approved_workflow_plans").fetchone() == (0,)
    workflow.db.close()
    workflow = PlanningWorkflow(path)
    assert workflow.resume(a["thread_id"], True)["saved"]
    assert not workflow.resume(b["thread_id"], False)["saved"]
    with pytest.raises(ValueError):
        workflow.resume(a["thread_id"], True)


def test_crisis_and_conflicts(tmp_path):
    from backend.app.optimizer.test_optimizer import FIXTURES
    import json
    farm, _, req = example()
    prior = HarvestPlan.model_validate(json.loads((FIXTURES/"optimize.response.json").read_text())["plan"])
    prior.status = "approved"
    w = PlanningWorkflow(tmp_path/"wf")
    s = w.start(farm, req, "Frost", prior_plan=prior, disruption=Disruption(kind="frost", day=req.as_of, severity_pct=30))
    assert s["route"] == "crisis" and s["financial"]["net"] - s["financial"]["baseline_net"] == s["financial"]["loss_avoided"]
    farm.resources.workers = 0
    assert w.start(farm, req, "Plan")["validation"]
    w.intelligence.get_market_report = Mock(side_effect=RuntimeError("Unavailable"))
    assert "markets" in w.start(farm, req, "Plan")["missing"]


def test_bedrock_interface_and_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("AWS_REGION","ap-south-1")
    monkeypatch.setenv("BEDROCK_MODEL_ID","test")
    client = Mock()
    client.converse.return_value = {"output":{"message":{"content":[{"text":"1"}]}}}
    farm, _, req = example()
    w = PlanningWorkflow(tmp_path/"wf", provider=BedrockLLM(client))
    assert w.start(farm, req, "Plan")["provider"] == "BedrockLLM"
    client.converse.assert_called_once()
    client.converse.side_effect = RuntimeError("Unavailable")
    assert w.start(farm, req, "Plan")["provider"] == "template"
