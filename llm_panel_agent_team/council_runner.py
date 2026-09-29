"""AI Council V2.0 runner.

One Action run performs:
R1 independent answers -> A0 semantic gate -> targeted repair if needed
-> R2 cross-review -> A0 semantic gate -> targeted repair if needed
-> R3 revised positions -> A0 meeting minutes.

A0 is a moderator, not a competing solution agent.
"""
from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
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

FALLBACK_ROLES = {
    "A0": "独立主持人：不参加方案竞争，只负责议程、缺答检查、门禁与会议收敛。",
    "A1": "独立架构师1：从整体架构出发给出完整独立方案。",
    "A2": "独立架构师2：独立形成另一套完整方案，不因其他模型而锚定。",
    "A3": "反方/漏洞审查员：重点寻找错误假设、风险、遗漏、反例和失败模式。",
    "A4": "工程实施与验收专家：重点判断如何落地、测试、验收和回归。",
    "A5": "证据与风险专家：重点检查证据充分性、边界条件和残余风险。",
}


@dataclass
class Agent:
    aid: str
    slot: int
    provider: str
    model: str
    key: str
    role: str
    base_url: Optional[str] = None


@dataclass
class CallResult:
    status: str
    text: str
    seconds: float
    tokens_in: int = 0
    tokens_out: int = 0
    cost: Optional[float] = None


@dataclass
class ParticipantState:
    agent: Agent
    r1: CallResult | None = None
    r1_gate: str = ""
    r2: CallResult | None = None
    r2_gate: str = ""
    r3: CallResult | None = None


@dataclass
class CouncilState:
    topic: str
    moderator: Agent
    participants: list[ParticipantState]
    status: str = "RUNNING"
    minutes: str = ""
    calls: list[tuple[str, str, CallResult]] = field(default_factory=list)


def _roles() -> dict[str, str]:
    path = Path(__file__).with_name("council_roles.json")
    if not path.exists():
        return FALLBACK_ROLES
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        merged = FALLBACK_ROLES.copy()
        for key, value in data.items():
            if isinstance(value, str) and value.strip():
                merged[key] = value.strip()
        return merged
    except Exception:
        return FALLBACK_ROLES


def _provider_key(slot: int, provider: str) -> str:
    override = os.getenv(f"PANEL_API_KEY_{slot}", "").strip()
    if override:
        return override
    name = PROVIDER_SECRET[provider]
    key = os.getenv(name, "").strip()
    if not key:
        raise SystemExit(
            f"Missing secret for slot {slot}: set PANEL_API_KEY_{slot} or {name}."
        )
    return key


def _provider_base(slot: int, provider: str) -> Optional[str]:
    override = os.getenv(f"PANEL_BASE_URL_{slot}", "").strip()
    if override:
        return override.rstrip("/")
    env_name = PROVIDER_BASE_URL.get(provider)
    if not env_name:
        return None
    return (os.getenv(env_name, "").strip() or PROVIDER_BASE_DEFAULT[provider]).rstrip("/")


def _usage(response):
    usage = getattr(response, "usage", None)
    if not usage:
        return 0, 0, None
    ti = int(getattr(usage, "prompt_tokens", 0) or getattr(usage, "input_tokens", 0) or 0)
    to = int(getattr(usage, "completion_tokens", 0) or getattr(usage, "output_tokens", 0) or 0)
    cost = getattr(usage, "cost", None)
    try:
        cost = float(cost) if cost is not None else None
    except (TypeError, ValueError):
        cost = None
    return ti, to, cost


def call_provider(agent: Agent, prompt: str, timeout: float) -> CallResult:
    t0 = time.time()
    try:
        if agent.provider in {"tokenclub", "openrouter", "openai"}:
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
            if agent.provider == "openrouter":
                create_kwargs["extra_body"] = {"usage": {"include": True}}
            response = client.chat.completions.create(**create_kwargs)
            text = (response.choices[0].message.content or "").strip()
            ti, to, cost = _usage(response)

        elif agent.provider == "anthropic":
            from anthropic import Anthropic

            client = Anthropic(api_key=agent.key, timeout=timeout)
            response = client.messages.create(
                model=agent.model,
                max_tokens=4096,
                messages=[{"role": "user", "content": prompt}],
            )
            text = "\n".join(
                block.text
                for block in response.content
                if getattr(block, "type", None) == "text"
            ).strip()
            usage = getattr(response, "usage", None)
            ti = int(getattr(usage, "input_tokens", 0) or 0)
            to = int(getattr(usage, "output_tokens", 0) or 0)
            cost = None

        elif agent.provider == "google":
            from google import genai

            client = genai.Client(api_key=agent.key)
            response = client.models.generate_content(model=agent.model, contents=prompt)
            text = (getattr(response, "text", None) or "").strip()
            usage = getattr(response, "usage_metadata", None)
            ti = int(getattr(usage, "prompt_token_count", 0) or 0)
            to = int(getattr(usage, "candidates_token_count", 0) or 0)
            cost = None
        else:
            raise ValueError(f"Unsupported provider: {agent.provider}")

        if not text:
            raise RuntimeError("Provider returned an empty answer")
        return CallResult("ok", text, time.time() - t0, ti, to, cost)
    except Exception as exc:
        return CallResult("error", f"{type(exc).__name__}: {exc}", time.time() - t0)


def parse_spec(spec: str):
    if ":" not in spec:
        raise SystemExit(f"Invalid model spec: {spec}")
    provider, model = spec.split(":", 1)
    provider, model = provider.strip().lower(), model.strip()
    if provider not in PROVIDER_SECRET or not model:
        raise SystemExit(f"Invalid model spec: {spec}")
    return provider, model


def load_state(topic: str) -> CouncilState:
    roles = _roles()
    mp = os.getenv("MODERATOR_PROVIDER", "").strip().lower()
    mm = os.getenv("MODERATOR_MODEL", "").strip()
    if mp not in PROVIDER_SECRET or not mm:
        raise SystemExit("MODERATOR_PROVIDER/MODERATOR_MODEL are required")

    moderator = Agent(
        "A0", 0, mp, mm, _provider_key(0, mp), roles["A0"], _provider_base(0, mp)
    )

    raw_specs = [s.strip() for s in os.getenv("COUNCIL_AGENT_SPECS", "").split(";") if s.strip()]
    if not 2 <= len(raw_specs) <= 5:
        raise SystemExit("Council requires 2 to 5 participant agents")

    participants = []
    for i, spec in enumerate(raw_specs, 1):
        provider, model = parse_spec(spec)
        aid = f"A{i}"
        agent = Agent(
            aid, i, provider, model, _provider_key(i, provider),
            roles.get(aid, f"独立专家 {i}"), _provider_base(i, provider)
        )
        participants.append(ParticipantState(agent))

    return CouncilState(topic, moderator, participants)


def record(state: CouncilState, phase: str, aid: str, result: CallResult):
    state.calls.append((phase, aid, result))
    print(
        f"{phase} | {aid}: {result.status}; {result.seconds:.1f}s; "
        f"tokens {result.tokens_in}/{result.tokens_out}",
        flush=True,
    )


def parallel_call(state: CouncilState, phase: str, prompts: dict[str, tuple[Agent, str]], timeout: float):
    results = {}
    with ThreadPoolExecutor(max_workers=len(prompts)) as pool:
        futures = {
            pool.submit(call_provider, agent, prompt, timeout): aid
            for aid, (agent, prompt) in prompts.items()
        }
        for future in as_completed(futures):
            aid = futures[future]
            result = future.result()
            results[aid] = result
            record(state, phase, aid, result)
    return results


def gate_one(state: CouncilState, phase: str, subject: ParticipantState, answer: str,
             requirement: str, timeout: float) -> tuple[bool, str]:
    prompt = f"""You are A0, the independent meeting moderator.
You do NOT compete on the solution. Judge only whether {subject.agent.aid}'s {phase} response
directly and completely satisfies the required task.

USER TOPIC:
{state.topic}

AGENT ROLE:
{subject.agent.role}

REQUIRED TASK:
{requirement}

AGENT RESPONSE:
{answer}

Return exactly:
GATE: PASS
MISSING: none
NOTES: <brief reason>

or:
GATE: BLOCK
MISSING: <specific unanswered or skipped items>
NOTES: <brief reason>

Do not solve the topic yourself. Do not lower the bar because the answer is long."""
    result = call_provider(state.moderator, prompt, timeout)
    record(state, f"{phase}_GATE", subject.agent.aid, result)
    text = result.text.strip()
    passed = result.status == "ok" and text.upper().startswith("GATE: PASS")
    return passed, text


def repair_once(state: CouncilState, phase: str, subject: ParticipantState, prior: str,
                gate_feedback: str, base_prompt: str, requirement: str, timeout: float):
    prompt = f"""{base_prompt}

Your previous response did not pass the moderator gate.

PREVIOUS RESPONSE:
{prior}

A0 MODERATOR FEEDBACK:
{gate_feedback}

Provide a corrected complete response. Answer every missing item explicitly.
Do not change the topic and do not skip a requested peer."""
    result = call_provider(subject.agent, prompt, timeout)
    record(state, f"{phase}_REPAIR", subject.agent.aid, result)
    if result.status != "ok":
        return result, False, f"GATE: BLOCK\nMISSING: repair call failed\nNOTES: {result.text}"
    passed, feedback = gate_one(state, phase, subject, result.text, requirement, timeout)
    return result, passed, feedback


def run_r1(state: CouncilState, timeout: float) -> bool:
    prompts = {}
    for p in state.participants:
        prompts[p.agent.aid] = (p.agent, f"""You are {p.agent.aid} in AI Council.
ROLE: {p.agent.role}

This is R1: independent blind analysis.
You cannot see other agents' answers. Think independently.

USER TOPIC:
{state.topic}

Requirements:
- Directly answer the user's actual question.
- Cover every explicit sub-question or constraint.
- State assumptions and important uncertainty.
- Give your own recommendation/reasoning from your assigned role.
- Do not discuss what other agents might say.
- Finish with a section named COVERAGE_CHECK listing the user requirements you answered.
""")
    results = parallel_call(state, "R1", prompts, timeout)
    all_pass = True
    requirement = (
        "Independently answer the user topic directly; cover every explicit sub-question/constraint; "
        "state material assumptions/uncertainty; provide reasoning; include COVERAGE_CHECK."
    )
    for p in state.participants:
        p.r1 = results[p.agent.aid]
        if p.r1.status != "ok":
            p.r1_gate = "GATE: BLOCK\nMISSING: model call failed"
            all_pass = False
            continue
        passed, feedback = gate_one(state, "R1", p, p.r1.text, requirement, timeout)
        p.r1_gate = feedback
        if not passed:
            repaired, passed, feedback = repair_once(
                state, "R1", p, p.r1.text, feedback, prompts[p.agent.aid][1], requirement, timeout
            )
            p.r1 = repaired
            p.r1_gate = feedback
        all_pass = all_pass and passed
    return all_pass


def r1_packet(state: CouncilState, exclude: str) -> str:
    chunks = []
    for p in state.participants:
        if p.agent.aid == exclude:
            continue
        chunks.append(
            f"--- {p.agent.aid} | {p.agent.role} ---\n{p.r1.text if p.r1 else ''}"
        )
    return "\n\n".join(chunks)


def run_r2(state: CouncilState, timeout: float) -> bool:
    prompts = {}
    for p in state.participants:
        peer_ids = [x.agent.aid for x in state.participants if x.agent.aid != p.agent.aid]
        required_sections = ", ".join(f"[REVIEW:{x}]" for x in peer_ids)
        prompts[p.agent.aid] = (p.agent, f"""You are {p.agent.aid} in AI Council.
ROLE: {p.agent.role}

This is R2: cross-review. The R1 answers below are now visible.
Review EACH peer separately. Do not skip anyone and do not agree merely to be polite.

USER TOPIC:
{state.topic}

YOUR R1:
{p.r1.text}

PEER R1 ANSWERS:
{r1_packet(state, p.agent.aid)}

Required:
- Use one section for every peer: {required_sections}
- In each section state what is sound, what is wrong/weak, what was missed, and any direct question.
- Respond to concrete claims; do not only summarize.
- Finish with [R2_SELF_CHECK] listing every peer you reviewed.
""")
    results = parallel_call(state, "R2", prompts, timeout)
    all_pass = True
    for p in state.participants:
        p.r2 = results[p.agent.aid]
        peer_ids = [x.agent.aid for x in state.participants if x.agent.aid != p.agent.aid]
        structure_ok = p.r2.status == "ok" and all(
            f"[REVIEW:{aid}]" in p.r2.text for aid in peer_ids
        )
        requirement = (
            "Review every peer separately and substantively. Required peer sections: "
            + ", ".join(f"[REVIEW:{aid}]" for aid in peer_ids)
            + ". Finish with [R2_SELF_CHECK]."
        )
        if p.r2.status != "ok":
            p.r2_gate = "GATE: BLOCK\nMISSING: model call failed"
            all_pass = False
            continue

        passed, feedback = gate_one(state, "R2", p, p.r2.text, requirement, timeout)
        passed = passed and structure_ok
        if not structure_ok:
            feedback = (
                "GATE: BLOCK\nMISSING: one or more required [REVIEW:Ax] sections are absent\n"
                "NOTES: every peer must receive a separate review"
            )
        p.r2_gate = feedback
        if not passed:
            repaired, passed, feedback = repair_once(
                state, "R2", p, p.r2.text, feedback, prompts[p.agent.aid][1], requirement, timeout
            )
            p.r2 = repaired
            structure_ok = p.r2.status == "ok" and all(
                f"[REVIEW:{aid}]" in p.r2.text for aid in peer_ids
            )
            passed = passed and structure_ok
            if not structure_ok:
                feedback = (
                    "GATE: BLOCK\nMISSING: required peer review sections still absent after repair\n"
                    "NOTES: R2 gate remains blocked"
                )
            p.r2_gate = feedback
        all_pass = all_pass and passed
    return all_pass


def all_r2_packet(state: CouncilState) -> str:
    chunks = []
    for p in state.participants:
        chunks.append(f"--- {p.agent.aid} R2 ---\n{p.r2.text if p.r2 else ''}")
    return "\n\n".join(chunks)


def run_r3(state: CouncilState, timeout: float):
    all_reviews = all_r2_packet(state)
    prompts = {}
    for p in state.participants:
        prompts[p.agent.aid] = (p.agent, f"""You are {p.agent.aid} in AI Council.
ROLE: {p.agent.role}

This is R3: revise your own position after cross-review.

USER TOPIC:
{state.topic}

YOUR R1:
{p.r1.text}

YOUR R2:
{p.r2.text}

ALL R2 REVIEWS:
{all_reviews}

Return exactly these substantive sections:
[CHANGED] What you changed after criticism and why.
[KEPT] What you still maintain and why.
[UNRESOLVED] Remaining disagreements/evidence gaps.
[FINAL_POSITION] Your revised final answer to the user's topic.

Do not pretend consensus where disagreement remains."""
        )
    results = parallel_call(state, "R3", prompts, timeout)
    for p in state.participants:
        p.r3 = results[p.agent.aid]


FINAL_MINUTE_HEADINGS = ("共识", "分歧", "缺证据", "待我裁决")


def normalize_final_minutes(text: str) -> str:
    """Keep the moderator's final output strictly inside four boss-facing buckets."""
    aliases = {
        "已形成共识": "共识",
        "仍存在分歧": "分歧",
        "尚缺证据": "缺证据",
        "需要老板裁决": "待我裁决",
        "需要老板裁决项": "待我裁决",
    }
    sections = {name: [] for name in FINAL_MINUTE_HEADINGS}
    current = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            raw = stripped[3:].strip()
            key = aliases.get(raw, raw)
            current = key if key in sections else None
            continue
        if current:
            sections[current].append(line)

    return "\n\n".join(
        f"## {name}\n" + ("\n".join(sections[name]).strip() or "无")
        for name in FINAL_MINUTE_HEADINGS
    )


def final_minutes(state: CouncilState, timeout: float) -> str:
    finals = []
    for p in state.participants:
        finals.append(
            f"--- {p.agent.aid} | {p.agent.role} ---\n"
            f"{p.r3.text if p.r3 and p.r3.status == 'ok' else '[R3 unavailable]'}"
        )
    prompt = f"""You are A0, the independent moderator of AI Council.
You are NOT a competing expert and must not select a winner.

USER TOPIC:
{state.topic}

FINAL POSITIONS:
{chr(10).join(finals)}

Return ONLY these four headings, in this order, with no preface, epilogue or extra heading:
## 共识
Only points genuinely shared.

## 分歧
State the conflicting positions neutrally and identify which agents hold them.

## 缺证据
List claims that need evidence, verification or testing.

## 待我裁决
List decisions that cannot be settled by evidence or remain value/priority choices.
If none, write“无”。

Do not decide for the boss. Do not invent consensus."""
    result = call_provider(state.moderator, prompt, timeout)
    record(state, "FINAL_MODERATOR", "A0", result)
    if result.status != "ok":
        return normalize_final_minutes("")
    return normalize_final_minutes(result.text)


def fmt_cost(value):
    return "n/a" if value is None else f"USD {value:.6f}"


def report_markdown(state: CouncilState, run_id: str) -> str:
    lines = [
        "# AI Council V2.0 会议记录",
        "",
        f"- GitHub Actions run: `{run_id}`",
        f"- Status: **{state.status}**",
        f"- Participants: **{len(state.participants)} + A0 moderator**",
        "- Boss remains the final decision-maker.",
        "",
        "## 议题",
        "",
        state.topic,
        "",
        "## 席位",
        "",
        f"- A0：{state.moderator.role} ({state.moderator.provider}/{state.moderator.model})",
    ]
    for p in state.participants:
        lines.append(
            f"- {p.agent.aid}：{p.agent.role} ({p.agent.provider}/{p.agent.model})"
        )

    lines += ["", "## R1 — 隔离式独立回答", ""]
    for p in state.participants:
        lines += [
            f"### {p.agent.aid}",
            "",
            p.r1.text if p.r1 else "_No response_",
            "",
            "**A0 门禁：**",
            "",
            p.r1_gate or "_Not evaluated_",
            "",
        ]

    if any(p.r2 for p in state.participants):
        lines += ["## R2 — 交叉质疑", ""]
        for p in state.participants:
            lines += [
                f"### {p.agent.aid}",
                "",
                p.r2.text if p.r2 else "_No response_",
                "",
                "**A0 门禁：**",
                "",
                p.r2_gate or "_Not evaluated_",
                "",
            ]

    if any(p.r3 for p in state.participants):
        lines += ["## R3 — 修正后的最终立场", ""]
        for p in state.participants:
            lines += [
                f"### {p.agent.aid}",
                "",
                p.r3.text if p.r3 else "_No response_",
                "",
            ]

    lines += ["## A0 主持人会议纪要", "", state.minutes or "_No minutes_", ""]

    total_in = sum(r.tokens_in for _, _, r in state.calls)
    total_out = sum(r.tokens_out for _, _, r in state.calls)
    costs = [r.cost for _, _, r in state.calls if r.cost is not None]
    total_cost = sum(costs) if costs else None
    lines += [
        "## 调用统计",
        "",
        f"- Calls: {len(state.calls)}",
        f"- Tokens in/out: {total_in:,}/{total_out:,}",
        f"- Reported cost: {fmt_cost(total_cost)}",
        "",
    ]
    return "\n".join(lines)


def write_docx(path: Path, state: CouncilState, run_id: str):
    from docx import Document

    doc = Document()
    doc.add_heading("AI Council V2.0 会议记录", 0)
    doc.add_paragraph(f"GitHub Actions run: {run_id}")
    doc.add_paragraph(f"Status: {state.status}")
    doc.add_heading("议题", 1)
    doc.add_paragraph(state.topic)
    doc.add_heading("席位", 1)
    doc.add_paragraph(f"A0：{state.moderator.role}")
    for p in state.participants:
        doc.add_paragraph(f"{p.agent.aid}：{p.agent.role}")

    for heading, attr, gate_attr in [
        ("R1 — 隔离式独立回答", "r1", "r1_gate"),
        ("R2 — 交叉质疑", "r2", "r2_gate"),
        ("R3 — 修正后的最终立场", "r3", None),
    ]:
        if not any(getattr(p, attr) for p in state.participants):
            continue
        doc.add_heading(heading, 1)
        for p in state.participants:
            value = getattr(p, attr)
            doc.add_heading(p.agent.aid, 2)
            doc.add_paragraph(value.text if value else "No response")
            if gate_attr:
                doc.add_paragraph("A0 门禁：")
                doc.add_paragraph(getattr(p, gate_attr) or "Not evaluated")

    doc.add_heading("A0 主持人会议纪要", 1)
    doc.add_paragraph(state.minutes or "No minutes")
    doc.save(path)


def write_outputs(state: CouncilState, output_dir: Path, run_id: str, output_format: str):
    output_dir.mkdir(parents=True, exist_ok=True)
    md = report_markdown(state, run_id)
    if output_format in {"md", "both"}:
        (output_dir / "council.md").write_text(md, encoding="utf-8")
    if output_format in {"docx", "both"}:
        write_docx(output_dir / "council.docx", state, run_id)


def main() -> int:
    topic = os.getenv("COUNCIL_TOPIC", "").strip()
    if not topic:
        raise SystemExit("COUNCIL_TOPIC is empty")

    timeout = float(os.getenv("PANEL_TIMEOUT", "300"))
    output_format = os.getenv("OUTPUT_FORMAT", "both").strip().lower()
    if output_format not in {"md", "docx", "both"}:
        raise SystemExit("OUTPUT_FORMAT must be md, docx or both")

    output_dir = Path(os.getenv("OUTPUT_DIR", "output")).resolve()
    run_id = os.getenv("GITHUB_RUN_ID", "local")
    state = load_state(topic)

    print(
        f"Council start: A0 + {len(state.participants)} participant(s).",
        flush=True,
    )

    if not run_r1(state, timeout):
        state.status = "BLOCKED_R1"
        state.minutes = (
            "R1 主持门禁未通过。至少一个 Agent 在一次定向补答后仍存在缺答，"
            "因此按规则停止，未进入 R2。"
        )
        write_outputs(state, output_dir, run_id, output_format)
        return 3

    if not run_r2(state, timeout):
        state.status = "BLOCKED_R2"
        state.minutes = (
            "R2 主持门禁未通过。至少一个 Agent 在一次定向补答后仍未完成指定交叉质疑，"
            "因此按规则停止，未进入 R3。"
        )
        write_outputs(state, output_dir, run_id, output_format)
        return 4

    run_r3(state, timeout)
    if not all(p.r3 and p.r3.status == "ok" for p in state.participants):
        state.status = "PARTIAL_R3"
    else:
        state.status = "COMPLETED"

    state.minutes = final_minutes(state, timeout)
    write_outputs(state, output_dir, run_id, output_format)
    print(f"Council finished with status={state.status}", flush=True)
    return 0 if state.status == "COMPLETED" else 5


if __name__ == "__main__":
    raise SystemExit(main())
