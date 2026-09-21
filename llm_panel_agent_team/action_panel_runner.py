"""Cloud runner for LLM Panel.

Modes:
- ask: one model, one-shot consultation.
- debate: two models, round 1 independent answers + round 2 anonymous cross-review.

Providers:
- tokenclub: OpenAI-compatible endpoint, default https://api.tokenclub.hk/v1
- openrouter: OpenAI-compatible OpenRouter endpoint
- openai: official OpenAI SDK endpoint
- anthropic: official Anthropic SDK
- google: Google GenAI SDK

Secrets are read only from environment variables and are never printed or written to output.
Slot-specific PANEL_API_KEY_1 / PANEL_API_KEY_2 override provider-level keys when present.
"""

from __future__ import annotations

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

PROVIDER_SECRET = {
    "tokenclub": "TOKENCLUB_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "google": "GOOGLE_API_KEY",
}

PROVIDER_BASE_URL = {
    "tokenclub": "TOKENCLUB_BASE_URL",
    "openrouter": "OPENROUTER_BASE_URL",
}

PROVIDER_BASE_DEFAULT = {
    "tokenclub": "https://api.tokenclub.hk/v1",
    "openrouter": "https://openrouter.ai/api/v1",
}

ROUND1_PROMPT = """You are an independent expert.
Answer the user's request directly and carefully. Distinguish facts, assumptions, uncertainty,
and recommendations. Look for missing constraints or failure modes when relevant.

USER REQUEST:
{topic}
"""

ROUND2_PROMPT = """This is round 2 of a two-model review.
Re-read the original request, your own round-1 answer, and the OTHER reviewer's anonymous
round-1 answer. Critically compare them. Do not agree merely to be polite.

Use these labels when useful:
- AGREE: the other answer is supported and materially consistent.
- DISAGREE: identify a specific claim you reject and explain why.
- REFINE: both contain part of the truth; state the more precise formulation.
- MISSED: the other reviewer caught something important that you missed.

Finish with a section named FINAL_POSITION that gives your revised final answer after review.

ORIGINAL REQUEST:
{topic}

YOUR ROUND-1 ANSWER:
{own}

OTHER REVIEWER:
{other}
"""


@dataclass
class Agent:
    slot: int
    provider: str
    model: str
    key: str
    base_url: Optional[str] = None

    @property
    def name(self) -> str:
        return f"Agent {self.slot} — {self.provider}/{self.model}"


@dataclass
class Answer:
    agent: Agent
    status: str
    text: str
    seconds: float
    tokens_in: int = 0
    tokens_out: int = 0
    cost: Optional[float] = None
    round2_status: str = "not_run"
    round2_text: str = ""
    round2_seconds: float = 0.0
    round2_tokens_in: int = 0
    round2_tokens_out: int = 0
    round2_cost: Optional[float] = None


def _provider_key(slot: int, provider: str) -> str:
    override = os.getenv(f"PANEL_API_KEY_{slot}", "").strip()
    if override:
        return override
    secret_name = PROVIDER_SECRET[provider]
    key = os.getenv(secret_name, "").strip()
    if not key:
        raise SystemExit(
            f"Missing secret for Agent {slot}: set PANEL_API_KEY_{slot} or {secret_name}."
        )
    return key


def _provider_base(slot: int, provider: str) -> Optional[str]:
    slot_override = os.getenv(f"PANEL_BASE_URL_{slot}", "").strip()
    if slot_override:
        return slot_override.rstrip("/")
    env_name = PROVIDER_BASE_URL.get(provider)
    if not env_name:
        return None
    value = os.getenv(env_name, "").strip() or PROVIDER_BASE_DEFAULT[provider]
    return value.rstrip("/")


def _extract_openai_usage(response):
    usage = getattr(response, "usage", None)
    if not usage:
        return 0, 0, None
    ti = int(getattr(usage, "prompt_tokens", 0) or 0)
    to = int(getattr(usage, "completion_tokens", 0) or 0)
    cost = getattr(usage, "cost", None)
    try:
        cost = float(cost) if cost is not None else None
    except (TypeError, ValueError):
        cost = None
    return ti, to, cost


def call_provider(agent: Agent, prompt: str, timeout: float):
    provider = agent.provider

    if provider in {"tokenclub", "openrouter", "openai"}:
        from openai import OpenAI
        kwargs = {"api_key": agent.key}
        if agent.base_url:
            kwargs["base_url"] = agent.base_url
        client = OpenAI(**kwargs)
        create_kwargs = {
            "model": agent.model,
            "messages": [{"role": "user", "content": prompt}],
            "timeout": timeout,
        }
        if provider == "openrouter":
            create_kwargs["extra_body"] = {"usage": {"include": True}}
        response = client.chat.completions.create(**create_kwargs)
        text = (response.choices[0].message.content or "").strip()
        ti, to, cost = _extract_openai_usage(response)
        return text, ti, to, cost

    if provider == "anthropic":
        from anthropic import Anthropic
        client = Anthropic(api_key=agent.key, timeout=timeout)
        response = client.messages.create(
            model=agent.model,
            max_tokens=4096,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "\n".join(
            block.text for block in response.content if getattr(block, "type", None) == "text"
        ).strip()
        usage = getattr(response, "usage", None)
        ti = int(getattr(usage, "input_tokens", 0) or 0)
        to = int(getattr(usage, "output_tokens", 0) or 0)
        return text, ti, to, None

    if provider == "google":
        from google import genai
        client = genai.Client(api_key=agent.key)
        response = client.models.generate_content(model=agent.model, contents=prompt)
        text = (getattr(response, "text", None) or "").strip()
        usage = getattr(response, "usage_metadata", None)
        ti = int(getattr(usage, "prompt_token_count", 0) or 0)
        to = int(getattr(usage, "candidates_token_count", 0) or 0)
        return text, ti, to, None

    raise ValueError(f"Unsupported provider: {provider}")


def ask(agent: Agent, prompt: str, timeout: float) -> Answer:
    t0 = time.time()
    try:
        text, ti, to, cost = call_provider(agent, prompt, timeout)
        if not text:
            raise RuntimeError("Provider returned an empty answer.")
        return Answer(agent, "ok", text, time.time() - t0, ti, to, cost)
    except Exception as exc:
        return Answer(agent, "error", f"{type(exc).__name__}: {exc}", time.time() - t0)


def ask_round2(answer: Answer, prompt: str, timeout: float) -> None:
    t0 = time.time()
    try:
        text, ti, to, cost = call_provider(answer.agent, prompt, timeout)
        if not text:
            raise RuntimeError("Provider returned an empty answer.")
        answer.round2_status = "ok"
        answer.round2_text = text
        answer.round2_tokens_in = ti
        answer.round2_tokens_out = to
        answer.round2_cost = cost
    except Exception as exc:
        answer.round2_status = "error"
        answer.round2_text = f"{type(exc).__name__}: {exc}"
    answer.round2_seconds = time.time() - t0


def load_agents(mode: str):
    required_slots = (1,) if mode == "ask" else (1, 2)
    agents = []
    for slot in required_slots:
        provider = os.getenv(f"PROVIDER_{slot}", "").strip().lower()
        model = os.getenv(f"MODEL_{slot}", "").strip()
        if not provider:
            raise SystemExit(f"PROVIDER_{slot} is required in {mode} mode.")
        if provider not in PROVIDER_SECRET:
            raise SystemExit(
                f"PROVIDER_{slot}={provider!r} is unsupported. "
                f"Use one of: {', '.join(PROVIDER_SECRET)}"
            )
        if not model:
            raise SystemExit(f"MODEL_{slot} is required.")
        agents.append(
            Agent(
                slot=slot,
                provider=provider,
                model=model,
                key=_provider_key(slot, provider),
                base_url=_provider_base(slot, provider),
            )
        )
    return agents


def fmt_cost(value):
    return "n/a" if value is None else f"USD {value:.6f}"


def report_markdown(mode: str, topic: str, answers, run_id: str) -> str:
    title = "LLM Consultation" if mode == "ask" else "LLM Panel — Two-Round Debate"
    lines = [
        f"# {title}", "",
        f"- GitHub Actions run: `{run_id}`",
        f"- Mode: **{mode}**",
        f"- Model count: **{len(answers)}**",
        "- API keys: **never stored in this report**", "",
        "## Request", "", topic, "",
        "## Run summary", "",
        "| agent | round 1 | round 2 | tokens in/out | reported cost |",
        "|---|---|---|---:|---:|",
    ]
    for a in answers:
        ti = a.tokens_in + a.round2_tokens_in
        to = a.tokens_out + a.round2_tokens_out
        costs = [x for x in (a.cost, a.round2_cost) if x is not None]
        total_cost = sum(costs) if costs else None
        lines.append(
            f"| {a.agent.name} | {a.status} ({a.seconds:.1f}s) | "
            f"{a.round2_status} ({a.round2_seconds:.1f}s) | {ti:,}/{to:,} | {fmt_cost(total_cost)} |"
        )

    if mode == "ask":
        lines += ["", "## Answer", "", answers[0].text, ""]
    else:
        lines += ["", "## Round 1 — Independent answers", ""]
        for a in answers:
            lines += [f"### {a.agent.name}", "", a.text, ""]
        lines += ["", "## Round 2 — Anonymous cross-review", ""]
        for a in answers:
            lines += [f"### {a.agent.name}", "", a.round2_text or "_Round 2 not run._", ""]
        lines += [
            "## Reading note", "",
            "The report preserves both independent answers and both revised positions. "
            "Agreement is not treated as proof; the human reader remains the final decision-maker.", "",
        ]
    return "\n".join(lines)


def write_docx(path: Path, mode: str, topic: str, answers, run_id: str) -> None:
    from docx import Document
    title = "LLM Consultation" if mode == "ask" else "LLM Panel — Two-Round Debate"
    doc = Document()
    doc.add_heading(title, level=0)
    doc.add_paragraph(f"GitHub Actions run: {run_id}")
    doc.add_paragraph(f"Mode: {mode}")
    doc.add_paragraph("API keys are not stored in this document.")
    doc.add_heading("Request", level=1)
    doc.add_paragraph(topic)

    doc.add_heading("Run summary", level=1)
    table = doc.add_table(rows=1, cols=5)
    for idx, text in enumerate(["Agent", "Round 1", "Round 2", "Tokens in/out", "Reported cost"]):
        table.rows[0].cells[idx].text = text
    for a in answers:
        row = table.add_row().cells
        ti = a.tokens_in + a.round2_tokens_in
        to = a.tokens_out + a.round2_tokens_out
        costs = [x for x in (a.cost, a.round2_cost) if x is not None]
        total_cost = sum(costs) if costs else None
        values = [
            a.agent.name,
            f"{a.status} ({a.seconds:.1f}s)",
            f"{a.round2_status} ({a.round2_seconds:.1f}s)",
            f"{ti:,}/{to:,}",
            fmt_cost(total_cost),
        ]
        for idx, value in enumerate(values):
            row[idx].text = value

    if mode == "ask":
        doc.add_heading("Answer", level=1)
        doc.add_paragraph(answers[0].text)
    else:
        doc.add_heading("Round 1 — Independent answers", level=1)
        for a in answers:
            doc.add_heading(a.agent.name, level=2)
            doc.add_paragraph(a.text)
        doc.add_heading("Round 2 — Anonymous cross-review", level=1)
        for a in answers:
            doc.add_heading(a.agent.name, level=2)
            doc.add_paragraph(a.round2_text or "Round 2 not run.")
    doc.save(path)


def main() -> int:
    mode = os.getenv("PANEL_MODE", "debate").strip().lower()
    if mode not in {"ask", "debate"}:
        raise SystemExit("PANEL_MODE must be ask or debate.")
    topic = os.getenv("PANEL_TOPIC", "").strip()
    if not topic:
        raise SystemExit("PANEL_TOPIC is empty.")
    output_format = os.getenv("OUTPUT_FORMAT", "both").strip().lower()
    if output_format not in {"md", "docx", "both"}:
        raise SystemExit("OUTPUT_FORMAT must be md, docx, or both.")

    timeout = float(os.getenv("PANEL_TIMEOUT", "300"))
    output_dir = Path(os.getenv("OUTPUT_DIR", "output")).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    run_id = os.getenv("GITHUB_RUN_ID", "local")

    agents = load_agents(mode)
    print(f"Mode={mode}; starting {len(agents)} agent(s).", flush=True)
    prompt = ROUND1_PROMPT.format(topic=topic)

    by_slot = {}
    with ThreadPoolExecutor(max_workers=len(agents)) as pool:
        futures = {pool.submit(ask, agent, prompt, timeout): agent for agent in agents}
        for future in as_completed(futures):
            answer = future.result()
            by_slot[answer.agent.slot] = answer
            print(
                f"Round 1 | {answer.agent.name}: {answer.status}; "
                f"{answer.seconds:.1f}s; tokens {answer.tokens_in}/{answer.tokens_out}",
                flush=True,
            )
    answers = [by_slot[a.slot] for a in agents]

    if mode == "ask":
        answers[0].round2_status = "not_applicable"
    else:
        ok = [a for a in answers if a.status == "ok"]
        if len(ok) != 2:
            print("Round 2 skipped because both round-1 answers are required.", file=sys.stderr)
            for a in answers:
                a.round2_status = "skipped"
        else:
            print("Round 2: anonymous cross-review.", flush=True)
            prompts = {
                ok[0].agent.slot: ROUND2_PROMPT.format(topic=topic, own=ok[0].text, other=ok[1].text),
                ok[1].agent.slot: ROUND2_PROMPT.format(topic=topic, own=ok[1].text, other=ok[0].text),
            }
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [
                    pool.submit(ask_round2, a, prompts[a.agent.slot], timeout)
                    for a in ok
                ]
                for future in as_completed(futures):
                    future.result()

    stem = "answer" if mode == "ask" else "panel"
    markdown = report_markdown(mode, topic, answers, run_id)
    if output_format in {"md", "both"}:
        (output_dir / f"{stem}.md").write_text(markdown, encoding="utf-8")
    if output_format in {"docx", "both"}:
        write_docx(output_dir / f"{stem}.docx", mode, topic, answers, run_id)

    (output_dir / "RUN_SUMMARY.txt").write_text(
        "\n".join([
            f"run_id={run_id}",
            f"mode={mode}",
            f"model_count={len(answers)}",
            f"output_format={output_format}",
            *[
                f"agent_{a.agent.slot}={a.agent.provider}/{a.agent.model};round1={a.status};round2={a.round2_status}"
                for a in answers
            ],
        ]) + "\n",
        encoding="utf-8",
    )

    print(f"Output written to: {output_dir}", flush=True)
    failed_r1 = [a for a in answers if a.status != "ok"]
    failed_r2 = [a for a in answers if mode == "debate" and a.round2_status != "ok"]
    return 2 if (failed_r1 or failed_r2) else 0


if __name__ == "__main__":
    raise SystemExit(main())
