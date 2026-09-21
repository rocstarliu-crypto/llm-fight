"""GitHub Actions runner for llm_panel_agent_team.

Runs one or two panel agents through OpenRouter or direct provider APIs,
performs an independent first round and a cross-review second round, then
writes Markdown and/or Word output under a run-specific output directory.

API keys are read only from environment variables. They are never written
into output files or printed to stdout.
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
    "openrouter": "OPENROUTER_API_KEY",
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "google": "GOOGLE_API_KEY",
}

ROUND1_PROMPT = """You are an independent expert on a multi-model review panel.
Analyze the user's topic independently. Do not assume that another model agrees with you.
Give a useful, concrete answer with: key conclusions, reasoning, important uncertainties,
risks or failure modes, and any alternative interpretation that deserves attention.

USER TOPIC:
{topic}
"""

ROUND2_PROMPT = """This is round 2 of a multi-model panel.
Re-read the original topic, your own round-1 answer, and the anonymized answer(s) from the
other reviewer(s). Critically compare them. Do not agree just to be polite.

For each important disagreement or omission, use one of these labels:
- AGREE: the other answer is supported and materially consistent with your view.
- DISAGREE: identify the specific claim you reject and explain why.
- REFINE: both answers contain part of the truth; state the more precise formulation.
- MISSED: the other reviewer caught something important that you missed.

Finish with a section named FINAL_POSITION that states your revised final view after the
cross-review.

ORIGINAL TOPIC:
{topic}

YOUR ROUND-1 ANSWER:
{own}

OTHER REVIEWER ANSWERS (ANONYMIZED):
{others}
"""

SELF_REVIEW_PROMPT = """This is round 2 of a one-model panel run.
No second model was configured, so perform an adversarial self-review instead of a
cross-review. Re-read the original topic and your round-1 answer. Look specifically for
unsupported assumptions, missing alternatives, factual uncertainty, and overconfident
claims. Correct anything that should change.

Finish with a section named FINAL_POSITION that states the revised final view.

ORIGINAL TOPIC:
{topic}

ROUND-1 ANSWER:
{own}
"""


@dataclass
class Agent:
    slot: int
    provider: str
    model: str
    key: str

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


def _env_bool(name: str, default: bool = True) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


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

    if provider in {"openrouter", "openai"}:
        from openai import OpenAI

        kwargs = {"api_key": agent.key}
        if provider == "openrouter":
            kwargs["base_url"] = "https://openrouter.ai/api/v1"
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

    raise ValueError(f"unsupported provider: {provider}")


def ask(agent: Agent, prompt: str, timeout: float) -> Answer:
    t0 = time.time()
    try:
        text, ti, to, cost = call_provider(agent, prompt, timeout)
        if not text:
            raise RuntimeError("provider returned an empty answer")
        return Answer(agent, "ok", text, time.time() - t0, ti, to, cost)
    except Exception as exc:
        return Answer(agent, "error", f"{type(exc).__name__}: {exc}", time.time() - t0)


def ask_round2(answer: Answer, prompt: str, timeout: float) -> None:
    t0 = time.time()
    try:
        text, ti, to, cost = call_provider(answer.agent, prompt, timeout)
        if not text:
            raise RuntimeError("provider returned an empty answer")
        answer.round2_status = "ok"
        answer.round2_text = text
        answer.round2_tokens_in = ti
        answer.round2_tokens_out = to
        answer.round2_cost = cost
    except Exception as exc:
        answer.round2_status = "error"
        answer.round2_text = f"{type(exc).__name__}: {exc}"
    answer.round2_seconds = time.time() - t0


def load_agents():
    agents = []
    for slot in (1, 2):
        provider = os.getenv(f"PROVIDER_{slot}", "none").strip().lower()
        model = os.getenv(f"MODEL_{slot}", "").strip()
        if provider in {"", "none"}:
            continue
        if provider not in PROVIDER_SECRET:
            raise SystemExit(f"PROVIDER_{slot}={provider!r} is not supported")
        if not model:
            raise SystemExit(f"MODEL_{slot} is required when PROVIDER_{slot}={provider}")
        secret_name = PROVIDER_SECRET[provider]
        key = os.getenv(secret_name, "").strip()
        if not key:
            raise SystemExit(
                f"Missing GitHub Secret {secret_name} for Agent {slot} ({provider}/{model})."
            )
        agents.append(Agent(slot, provider, model, key))

    if not agents:
        raise SystemExit("No agent configured. Configure PROVIDER_1/MODEL_1 at minimum.")
    return agents


def fmt_cost(value):
    return "n/a" if value is None else f"${value:.6f}"


def report_markdown(topic: str, answers, run_id: str) -> str:
    lines = [
        "# LLM Panel — Two-Round Review",
        "",
        f"- GitHub Actions run: `{run_id}`",
        f"- Panel size: **{len(answers)}**",
        "- API keys: **not stored in this report**",
        "",
        "## Topic",
        "",
        topic,
        "",
        "## Run summary",
        "",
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

    lines += ["", "## Round 1 — Independent answers", ""]
    for a in answers:
        lines += [f"### {a.agent.name}", "", a.text, ""]

    lines += ["", "## Round 2 — Cross-review / adversarial review", ""]
    for a in answers:
        lines += [f"### {a.agent.name}", "", a.round2_text or "_Round 2 not run._", ""]

    lines += [
        "",
        "## Reading note",
        "",
        "This report preserves each model's independent answer and its revised second-round position. "
        "It does not treat majority agreement as proof; the human reader remains the final decision-maker.",
        "",
    ]
    return "\n".join(lines)


def write_docx(path: Path, topic: str, answers, run_id: str) -> None:
    from docx import Document

    doc = Document()
    doc.add_heading("LLM Panel — Two-Round Review", level=0)
    doc.add_paragraph(f"GitHub Actions run: {run_id}")
    doc.add_paragraph(f"Panel size: {len(answers)}")
    doc.add_paragraph("API keys are not stored in this document.")

    doc.add_heading("Topic", level=1)
    doc.add_paragraph(topic)

    doc.add_heading("Run summary", level=1)
    table = doc.add_table(rows=1, cols=5)
    headers = ["Agent", "Round 1", "Round 2", "Tokens in/out", "Reported cost"]
    for idx, text in enumerate(headers):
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
        for idx, text in enumerate(values):
            row[idx].text = text

    doc.add_heading("Round 1 — Independent answers", level=1)
    for a in answers:
        doc.add_heading(a.agent.name, level=2)
        doc.add_paragraph(a.text)

    doc.add_heading("Round 2 — Cross-review / adversarial review", level=1)
    for a in answers:
        doc.add_heading(a.agent.name, level=2)
        doc.add_paragraph(a.round2_text or "Round 2 not run.")

    doc.add_heading("Reading note", level=1)
    doc.add_paragraph(
        "This report preserves each model's independent answer and its revised second-round position. "
        "Majority agreement is not treated as proof; the human reader remains the final decision-maker."
    )
    doc.save(path)


def main() -> int:
    topic = os.getenv("PANEL_TOPIC", "").strip()
    if not topic:
        raise SystemExit("PANEL_TOPIC is empty")

    rebut = _env_bool("PANEL_REBUT", True)
    output_format = os.getenv("OUTPUT_FORMAT", "both").strip().lower()
    if output_format not in {"md", "docx", "both"}:
        raise SystemExit("OUTPUT_FORMAT must be md, docx, or both")

    timeout = float(os.getenv("PANEL_TIMEOUT", "300"))
    output_dir = Path(os.getenv("OUTPUT_DIR", "output")).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    run_id = os.getenv("GITHUB_RUN_ID", "local")

    agents = load_agents()
    print(f"Round 1: asking {len(agents)} agent(s) independently", flush=True)
    prompt = ROUND1_PROMPT.format(topic=topic)

    by_slot = {}
    with ThreadPoolExecutor(max_workers=len(agents)) as pool:
        futures = {pool.submit(ask, agent, prompt, timeout): agent for agent in agents}
        for future in as_completed(futures):
            answer = future.result()
            by_slot[answer.agent.slot] = answer
            print(
                f"  {answer.agent.name}: {answer.status}, {answer.seconds:.1f}s, "
                f"tokens {answer.tokens_in}/{answer.tokens_out}",
                flush=True,
            )

    answers = [by_slot[a.slot] for a in agents]

    if rebut:
        ok = [a for a in answers if a.status == "ok"]
        print(f"Round 2: reviewing {len(ok)} successful round-1 answer(s)", flush=True)
        with ThreadPoolExecutor(max_workers=max(1, len(ok))) as pool:
            futures = []
            for me in ok:
                others = [x for x in ok if x is not me]
                if others:
                    blocks = []
                    for idx, other in enumerate(others, start=1):
                        blocks.append(f"### Reviewer {idx}\n{other.text}")
                    round2_prompt = ROUND2_PROMPT.format(
                        topic=topic,
                        own=me.text,
                        others="\n\n".join(blocks),
                    )
                else:
                    round2_prompt = SELF_REVIEW_PROMPT.format(topic=topic, own=me.text)
                futures.append(pool.submit(ask_round2, me, round2_prompt, timeout))
            for future in as_completed(futures):
                future.result()
    else:
        for a in answers:
            a.round2_status = "disabled"

    markdown = report_markdown(topic, answers, run_id)
    if output_format in {"md", "both"}:
        (output_dir / "panel.md").write_text(markdown, encoding="utf-8")
    if output_format in {"docx", "both"}:
        write_docx(output_dir / "panel.docx", topic, answers, run_id)

    (output_dir / "RUN_SUMMARY.txt").write_text(
        f"run_id={run_id}\npanel_size={len(answers)}\noutput_format={output_format}\n",
        encoding="utf-8",
    )

    print(f"Output written to: {output_dir}", flush=True)
    failed = [a.agent.name for a in answers if a.status != "ok"]
    if failed:
        print("Round-1 failures: " + ", ".join(failed), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
