"""Select and render verified planning facts. Model output can only select a fact."""
import json
import os
from typing import Protocol

import httpx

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


class BedrockMantleLLM:
    def __init__(self, base_url: str | None = None, api_key: str | None = None, model_id: str | None = None):
        self.base_url = (base_url or os.getenv("OPENAI_BASE_URL") or "https://bedrock-mantle.ap-southeast-2.api.aws/v1").rstrip("/")
        self.api_key = api_key or os.getenv("OPENAI_API_KEY", "")
        self.model_id = model_id or os.getenv("BEDROCK_MODEL_ID") or "openai.gpt-oss-20b"

    def choose(self, evidence, facts):
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY is required for Bedrock Mantle")
        payload = json.dumps({"evidence": evidence, "statements": facts}, ensure_ascii=False, default=str)
        response = httpx.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model_id,
                "messages": [
                    {"role": "system", "content": "Choose the most relevant verified statement. Reply with only its zero-based integer index (e.g. 0 or 1)."},
                    {"role": "user", "content": payload},
                ],
                "temperature": 0,
                "reasoning_effort": "low",
                "max_tokens": 512,
            },
            timeout=float(os.getenv("BEDROCK_TIMEOUT_SECONDS", "15")),
        )
        response.raise_for_status()
        msg = response.json()["choices"][0]["message"]
        text = (msg.get("content") or "").strip()
        index = int(text)
        if not 0 <= index < len(facts):
            raise ValueError("Invalid statement")
        return index


def configured_provider():
    name = os.getenv("LLM_PROVIDER", "mock").strip().lower()
    if name == "mock":
        return MockLLM()
    if name == "mantle":
        return BedrockMantleLLM()
    if name == "bedrock":
        if os.getenv("OPENAI_API_KEY") and os.getenv("OPENAI_BASE_URL"):
            return BedrockMantleLLM()
        return BedrockLLM()
    raise ValueError("LLM_PROVIDER must be mock, bedrock, or mantle")
