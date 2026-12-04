"""`c3 metrics` 人間向け出力の 1 行表示（改行・C1・双方向制御・ゼロ幅文字を出さない）と、
`--since` で 0 行のときの文言（期間内にデータが無いことが分かる）。
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from pathlib import Path

from c3 import cli_metrics
from c3 import db as c3_db

_EVIL_AGENT = "dev\r\nFAKE-ROW\x9b31m‮evil​"
_EVIL_TEXT = "fnd\r\nFAKE-ROW2\x9b31m‮evil​"
_BAD_CHARS_RE = re.compile(
    "[\x00-\x08\x0b-\x1f\x7f-\x9f​-‏  ‪-‮⁦-⁩﻿\r]"
)


def _create_db(path: Path) -> None:
    from c3.migrate import apply_pending_migrations  # noqa: PLC0415

    apply_pending_migrations(path)


def _insert_cost(db: Path, agent_type: str, recorded_at: str = "2026-01-10T00:00:00") -> None:
    conn = sqlite3.connect(str(db))
    try:
        conn.execute(
            "INSERT INTO agent_cost_runs "
            "(session_id, agent_id, agent_type, description, model, attribution_skill, "
            " input_tokens, output_tokens, cache_read_tokens, cache_create_tokens, "
            " total_cost_usd, recorded_at) "
            "VALUES ('s', 'a', ?, NULL, 'm', NULL, 1, 1, 0, 0, 0.5, ?)",
            (agent_type, recorded_at),
        )
        conn.commit()
    finally:
        conn.close()


def _insert_decision(
    db: Path, *, reviewer: str, checklist_id: str, finding: str,
    decided_at: str = "2026-01-10T00:00:00",
) -> None:
    conn = sqlite3.connect(str(db))
    try:
        conn.execute(
            "INSERT INTO review_decisions "
            "(checklist_id, finding_text, decision, reason, context_summary, "
            " decided_at, reviewer, severity) "
            "VALUES (?, ?, 'fixed', NULL, NULL, ?, ?, 'high')",
            (checklist_id, finding, decided_at, reviewer),
        )
        conn.commit()
    finally:
        conn.close()


def _run(db: Path, monkeypatch, capsys, **kw) -> str:
    monkeypatch.setattr(c3_db, "locate_c3_db", lambda start=None: db)
    args = argparse.Namespace(as_json=kw.get("as_json", False), since=kw.get("since"), examples=5)
    rc = cli_metrics.handle_metrics(args)
    assert rc == 0
    return capsys.readouterr().out


def _section_body(out: str, heading_prefix: str) -> str:
    lines = out.splitlines()
    for i, line in enumerate(lines):
        if line.startswith(heading_prefix):
            return lines[i + 1]
    raise AssertionError(f"見出し {heading_prefix!r} が出力に無い")


def test_human_output_has_no_raw_controls_and_no_fake_row(tmp_path, monkeypatch, capsys):
    db = tmp_path / "c3.db"
    _create_db(db)
    _insert_cost(db, _EVIL_AGENT)
    _insert_decision(
        db, reviewer="code-reviewer\r\nFAKE-ROW3", checklist_id="CR-1\r\nFAKE-ROW4",
        finding=_EVIL_TEXT,
    )
    out = _run(db, monkeypatch, capsys)
    bad = _BAD_CHARS_RE.findall(out)
    assert not bad, f"生の制御・不可視文字が出ている: {[hex(ord(c)) for c in bad]}"
    fake = [ln for ln in out.splitlines() if ln.lstrip().startswith("FAKE-ROW")]
    assert not fake, f"偽の行が現れている: {fake}"


def test_since_with_zero_cost_rows_says_period_has_no_data(tmp_path, monkeypatch, capsys):
    db = tmp_path / "c3.db"
    _create_db(db)
    _insert_cost(db, "developer", "2026-01-10T00:00:00")
    out = _run(db, monkeypatch, capsys, since="2030-01-01")
    body = _section_body(out, "Agent 別コスト")
    assert "2030-01-01" in body, f"指定期間が文言に出ていない: {body!r}"
    assert "収集中" not in body, f"期間外を「収集中」と表示している: {body!r}"


def test_since_with_zero_prevented_rows_says_period_has_no_data(tmp_path, monkeypatch, capsys):
    db = tmp_path / "c3.db"
    _create_db(db)
    _insert_decision(db, reviewer="code-reviewer", checklist_id="CR-1", finding="x")
    out = _run(db, monkeypatch, capsys, since="2030-01-01")
    body = _section_body(out, "[1] ")
    assert "2030-01-01" in body, f"指定期間が文言に出ていない: {body!r}"
    assert "収集中" not in body, f"期間外を「収集中」と表示している: {body!r}"


def test_control_without_since_empty_db_still_collecting(tmp_path, monkeypatch, capsys):
    """対照（Red 時点で緑）: --since 無しで 0 行なら従来どおり「収集中」。"""
    db = tmp_path / "c3.db"
    _create_db(db)
    out = _run(db, monkeypatch, capsys)
    assert "収集中" in _section_body(out, "Agent 別コスト")
    assert "収集中" in _section_body(out, "[1] ")


def test_control_json_keys_unchanged(tmp_path, monkeypatch, capsys):
    """対照（Red 時点で緑）: --json のキー構成は変わらない。"""
    db = tmp_path / "c3.db"
    _create_db(db)
    out = _run(db, monkeypatch, capsys, as_json=True, since="2030-01-01")
    data = json.loads(out)
    assert set(data) == {"generated_at", "since", "examples", "prevented_detection", "agent_cost"}
    assert set(data["agent_cost"]) == {"data_available", "rows"}
    assert set(data["prevented_detection"]) == {"data_available", "headline", "matrix", "examples"}
