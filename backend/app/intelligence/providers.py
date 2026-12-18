"""Select and render verified planning facts. Model output can only select a fact."""
import json
import os
from typing import Protocol

from .advisor import BedrockConfig, BedrockExplanationClient


class ExplanationProvider(Protocol):
    def choose(self, evidence: dict, facts: list[str]) -> int: ...


class MockLLM:
    def choose(self, evidence, facts):
        return 1 if evidence.get("disruption") and len(facts) > 1 else 0


class BedrockLLM:
    def __init__(self, client=None):
        self.client = client

    def choose(self, evidence, facts):
        config = BedrockConfig(enabled=True, region_name=os.environ["AWS_REGION"],
                               model_id=os.environ["BEDROCK_MODEL_ID"], max_retries=0)
        runtime = self.client or BedrockExplanationClient(config)._get_runtime_client()
        response = runtime.converse(modelId=config.model_id,
            system=[{"text": "Choose the most relevant verified statement. Return only its zero-based index."}],
            messages=[{"role": "user", "content": [{"text": json.dumps({"evidence": evidence, "statements": facts},
                                                                      ensure_ascii=False)}]}],
            inferenceConfig={"temperature": 0, "maxTokens": 8})
        index = int(response["output"]["message"]["content"][0]["text"])
        if not 0 <= index < len(facts):
            raise ValueError("Invalid statement")
        return index


def configured_provider():
    name = os.getenv("LLM_PROVIDER", "mock").strip().lower()
    if name == "mock":
        return MockLLM()
    if name == "bedrock":
        return BedrockLLM()
    raise ValueError("LLM_PROVIDER must be mock or bedrock")
