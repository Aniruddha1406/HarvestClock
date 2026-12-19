"""Choose a grounded next step for a recorded batch."""
from ..models.waste import WasteEntry
from .providers import BedrockLLM, BedrockMantleLLM, configured_provider


def next_steps(entry: WasteEntry) -> list[str]:
    if entry.outcome in {"discarded", "reused", "sold_or_collected"}:
        return ["The outcome for this batch is recorded. Apply any new guidance to a separate batch you still have."]
    if entry.condition == "concern":
        return ["Keep this batch separate and ask your local agricultural extension office about safe handling."]
    if entry.condition == "unknown":
        return ["Check the condition and update this entry before considering sale or reuse."]
    if entry.category == "unsold_produce":
        return [
            "Check the dated market observations for this crop and contact a market to confirm acceptance and demand.",
            "Confirm that the batch remains suitable for sale and that you can deliver it before committing to a date.",
        ]
    if entry.category in {"leaves", "stems", "fruit_vegetable_scraps"}:
        return [
            "Review the compost lifecycle and confirm that your setup can handle this material and quantity.",
            "Keep checked compost ingredients separate from batches with signs of disease, pests or contamination.",
        ]
    return ["Ask your local agricultural extension office about suitable options for this material."]


def summarize_waste(entry: WasteEntry) -> dict[str, str]:
    steps = next_steps(entry)
    if len(steps) == 1:
        return {"summary": steps[0], "provider": "rules"}
    try:
        provider = configured_provider()
        evidence = {"category": entry.category, "condition": entry.condition, "outcome": entry.outcome}
        focus = provider.choose(evidence, steps)
        if type(focus) is not int or not 0 <= focus < len(steps):
            raise ValueError("Invalid suggestion index")
        source = "bedrock" if isinstance(provider, (BedrockLLM, BedrockMantleLLM)) else "rules"
        return {"summary": " ".join([steps[focus], *[s for i, s in enumerate(steps) if i != focus]]), "provider": source}
    except Exception:
        return {"summary": " ".join(steps), "provider": "rules"}
