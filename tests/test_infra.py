"""Infrastructure templates stay local and free of credentials."""
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def text(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_env_template_keeps_local_sqlite_and_has_no_secrets():
    sample = text(".env.example")
    assert "HARVESTCLOCK_REPOSITORY=sqlite" in sample
    assert "AWS_ACCESS_KEY_ID" not in sample
    assert "AWS_SECRET_ACCESS_KEY" not in sample
    assert "AKIA" not in sample
    for line in sample.splitlines():
        if line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        assert key.strip()
        assert "secret" not in key.lower()
        assert not value.startswith("AKIA")


def test_compose_defaults_to_sqlite_without_cloud_keys():
    compose = yaml.safe_load(text("docker-compose.yml"))
    api = compose["services"]["api"]["environment"]
    assert api["HARVESTCLOCK_REPOSITORY"] == "${HARVESTCLOCK_REPOSITORY:-sqlite}"
    assert "./contracts:/work/contracts:ro" in compose["services"]["api"]["volumes"]
    rendered = text("docker-compose.yml")
    assert "./contracts:/work/contracts:ro" in rendered
    assert "AWS_ACCESS_KEY_ID" not in rendered
    assert "web-build" in compose["services"]
    assert compose["services"]["web-build"]["profiles"] == ["build"]


def test_ci_covers_tests_lint_build_and_image():
    workflow = yaml.safe_load(text(".github/workflows/ci.yml"))
    backend = "\n".join(step["run"] for step in workflow["jobs"]["backend"]["steps"] if "run" in step)
    frontend = "\n".join(step["run"] for step in workflow["jobs"]["frontend"]["steps"] if "run" in step)
    image = "\n".join(step["run"] for step in workflow["jobs"]["backend-image"]["steps"] if "run" in step)
    assert "pytest" in backend
    assert "npm run lint" in frontend
    assert "npm run typecheck" in frontend
    assert "npm run build" in frontend
    assert "infra/backend.Dockerfile" in image
    assert "AWS_ACCESS_KEY_ID" not in text(".github/workflows/ci.yml")


def test_runtime_policy_is_limited_to_named_resources():
    policy = json.loads(text("infra/aws/iam/api-runtime.json"))
    actions = []
    for statement in policy["Statement"]:
        assert statement["Effect"] == "Allow"
        assert statement["Resource"] != "*"
        assert "*" not in statement["Action"]
        actions.extend(statement["Action"])
    assert "dynamodb:PutItem" in actions
    assert "bedrock:InvokeModel" in actions
    assert "s3:DeleteBucket" not in actions
    table = json.loads(text("infra/aws/dynamodb-table.json"))
    assert table["KeySchema"][0]["AttributeName"] == "pk"
    assert table["KeySchema"][1]["AttributeName"] == "sk"
