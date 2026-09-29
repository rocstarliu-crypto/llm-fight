"""Deterministic acceptance checks for AI Council V2.0.

These checks do not call any external model. They verify that the orchestration
really enforces the control rules before a live Council run.
"""
from __future__ import annotations

import os
from types import SimpleNamespace

import council_runner as cr


def make_state():
    moderator = cr.Agent("A0", 0, "openai", "dummy", "x", "主持人")
    a1 = cr.Agent("A1", 1, "openai", "dummy", "x", "专家1")
    a2 = cr.Agent("A2", 2, "openai", "dummy", "x", "专家2")
    return cr.CouncilState(
        topic="环评报告里现状监测数据不达标，该怎么处理？",
        moderator=moderator,
        participants=[cr.ParticipantState(a1), cr.ParticipantState(a2)],
    )


def check_r1_blind():
    state = make_state()
    captured = {}
    old_parallel, old_gate = cr.parallel_call, cr.gate_one

    def fake_parallel(state, phase, prompts, timeout):
        captured.update({aid: prompt for aid, (_, prompt) in prompts.items()})
        return {
            aid: cr.CallResult("ok", "独立回答\nCOVERAGE_CHECK\n- 已回答", 0.0)
            for aid in prompts
        }

    cr.parallel_call = fake_parallel
    cr.gate_one = lambda *args, **kwargs: (True, "GATE: PASS\nMISSING: none")
    try:
        assert cr.run_r1(state, 1.0) is True
    finally:
        cr.parallel_call, cr.gate_one = old_parallel, old_gate

    assert "A2" not in captured["A1"], "A1 R1 prompt leaked A2 identity/content"
    assert "A1" not in captured["A2"], "A2 R1 prompt leaked A1 identity/content"
    assert "PEER R1 ANSWERS" not in captured["A1"] + captured["A2"]
    print("PASS | R1盲答：A1/A2 的第一轮提示中没有对方答案。")


def check_r1_gate_stops_next_round():
    state = make_state()
    old = {
        "load_state": cr.load_state,
        "run_r1": cr.run_r1,
        "run_r2": cr.run_r2,
        "write_outputs": cr.write_outputs,
    }
    called_r2 = {"value": False}

    cr.load_state = lambda topic: state
    cr.run_r1 = lambda state, timeout: False

    def forbidden_r2(state, timeout):
        called_r2["value"] = True
        return True

    cr.run_r2 = forbidden_r2
    cr.write_outputs = lambda *args, **kwargs: None
    old_env = {k: os.environ.get(k) for k in ("COUNCIL_TOPIC", "OUTPUT_FORMAT", "PANEL_TIMEOUT")}
    os.environ["COUNCIL_TOPIC"] = state.topic
    os.environ["OUTPUT_FORMAT"] = "md"
    os.environ["PANEL_TIMEOUT"] = "1"
    try:
        code = cr.main()
    finally:
        for name, fn in old.items():
            setattr(cr, name, fn)
        for key, value in old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    assert code == 3, f"Expected BLOCKED_R1 exit code 3, got {code}"
    assert called_r2["value"] is False, "R2 ran even though R1 gate failed"
    print("PASS | 缺答门禁：R1失败时返回 BLOCKED_R1，R2没有被调用。")


def check_r2_peer_review_is_hard_gate():
    state = make_state()
    for p in state.participants:
        p.r1 = cr.CallResult("ok", "R1 answer", 0.0)

    old_parallel, old_gate, old_repair = cr.parallel_call, cr.gate_one, cr.repair_once

    def fake_parallel(state, phase, prompts, timeout):
        return {
            aid: cr.CallResult("ok", "泛泛评论，没有 REVIEW 区块\n[R2_SELF_CHECK]", 0.0)
            for aid in prompts
        }

    cr.parallel_call = fake_parallel
    cr.gate_one = lambda *args, **kwargs: (True, "GATE: PASS\nMISSING: none")
    cr.repair_once = lambda *args, **kwargs: (
        cr.CallResult("ok", "补答后仍没有 REVIEW 区块\n[R2_SELF_CHECK]", 0.0),
        True,
        "GATE: PASS\nMISSING: none",
    )
    try:
        passed = cr.run_r2(state, 1.0)
    finally:
        cr.parallel_call, cr.gate_one, cr.repair_once = old_parallel, old_gate, old_repair

    assert passed is False, "R2 incorrectly passed without required [REVIEW:Ax] sections"
    print("PASS | R2逐条质疑：缺少任一 [REVIEW:Ax] 时，即使A0误判PASS，程序仍拦截。")


def check_final_four_buckets():
    raw = """开场白
## 已形成共识
共同点A
## 多余标题
这段必须被丢弃
## 仍存在分歧
分歧B
## 尚缺证据
证据C
## 需要老板裁决
裁决D
结尾"""
    normalized = cr.normalize_final_minutes(raw)
    headings = [line[3:] for line in normalized.splitlines() if line.startswith("## ")]
    assert headings == ["共识", "分歧", "缺证据", "待我裁决"], headings
    assert "多余标题" not in normalized and "开场白" not in normalized
    print("PASS | 最终收口：只能保留 共识/分歧/缺证据/待我裁决 四类。")


def main():
    check_r1_blind()
    check_r1_gate_stops_next_round()
    check_r2_peer_review_is_hard_gate()
    check_final_four_buckets()
    print("PASS | Council 结构性验收全部通过。")


if __name__ == "__main__":
    main()
