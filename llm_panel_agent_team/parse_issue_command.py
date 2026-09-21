"""Parse GitHub Issue comments for the LLM cloud runner.

Examples:
/ask tokenclub:gpt-5.6-sol
Your question...

/debate tokenclub:gpt-5.6-sol openrouter:anthropic/claude-sonnet-4.5
Your topic...
"""
from __future__ import annotations
import os
import sys

SUPPORTED = {"tokenclub", "openrouter", "openai", "anthropic", "google"}


def parse_agent(spec: str):
    if ":" not in spec:
        raise ValueError("Model spec must be provider:model")
    provider, model = spec.split(":", 1)
    provider, model = provider.strip().lower(), model.strip()
    if provider not in SUPPORTED:
        raise ValueError(f"Unsupported provider: {provider}")
    if not model:
        raise ValueError("Model ID is empty")
    return provider, model


def parse(body: str):
    lines = body.strip().splitlines()
    if not lines:
        raise ValueError("Empty comment")
    parts = lines[0].strip().split()
    command = parts[0].lower()
    if command not in {"/ask", "/debate"}:
        raise ValueError("Comment must start with /ask or /debate")
    mode = "ask" if command == "/ask" else "debate"
    needed = 2 if mode == "ask" else 3
    if len(parts) < needed:
        example = "/ask tokenclub:model" if mode == "ask" else "/debate tokenclub:modelA tokenclub:modelB"
        raise ValueError(f"Missing model spec. Example: {example}")
    provider1, model1 = parse_agent(parts[1])
    provider2 = model2 = ""
    if mode == "debate":
        provider2, model2 = parse_agent(parts[2])
    topic = "\n".join(lines[1:]).strip()
    if not topic:
        raise ValueError("Question/topic is empty")
    return {
        "mode": mode,
        "topic": topic,
        "provider_1": provider1,
        "model_1": model1,
        "provider_2": provider2,
        "model_2": model2,
        "output_format": "both",
    }


def emit(values):
    path = os.environ.get("GITHUB_OUTPUT")
    if not path:
        for key, value in values.items():
            print(f"{key}={value}")
        return
    with open(path, "a", encoding="utf-8") as f:
        for key, value in values.items():
            delimiter = f"EOF_{key.upper()}_PANEL"
            f.write(f"{key}<<{delimiter}\n{value}\n{delimiter}\n")


def main():
    try:
        emit(parse(os.environ.get("COMMENT_BODY", "")))
        return 0
    except Exception as exc:
        print(f"INPUT_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
