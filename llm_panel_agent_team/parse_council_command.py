"""Parse /council GitHub Issue comments.

Syntax:
/council <moderator> <agent1> <agent2> <agent3> [agent4] [agent5]
Topic starts on the next line.

Each model spec uses provider:model.
"""
from __future__ import annotations

import os
import sys

SUPPORTED = {"tokenclub", "openrouter", "openai", "anthropic", "google"}


def parse_agent(spec: str):
    if ":" not in spec:
        raise ValueError(f"Model spec must be provider:model, got {spec!r}")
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
    if not parts or parts[0].lower() != "/council":
        raise ValueError("Comment must start with /council")

    specs = parts[1:]
    if not 3 <= len(specs) <= 6:
        raise ValueError(
            "/council requires 1 moderator + 2 to 5 participant model specs"
        )

    moderator_provider, moderator_model = parse_agent(specs[0])
    participant_specs = []
    for spec in specs[1:]:
        provider, model = parse_agent(spec)
        participant_specs.append(f"{provider}:{model}")

    topic = "\n".join(lines[1:]).strip()
    if not topic:
        raise ValueError("Council topic is empty")

    return {
        "mode": "council",
        "topic": topic,
        "moderator_provider": moderator_provider,
        "moderator_model": moderator_model,
        "agent_specs": ";".join(participant_specs),
        "agent_count": str(len(participant_specs)),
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
            delimiter = f"EOF_{key.upper()}_COUNCIL"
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
