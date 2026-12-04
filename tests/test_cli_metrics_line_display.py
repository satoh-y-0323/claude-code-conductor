"""`c3 metrics` 人間向け出力の 1 行表示（改行・C1・双方向制御・ゼロ幅文字を出さない）と、
`--since` で 0 行のときの文言（期間内にデータが無いことが分かる）と、期間内に行が
あるときは行が表示され無データ文言が出ないこと。
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from pathlib import Path

from c3 import cli_metrics
from c3 import db as c3_db

# タブを含める（1 行向けの無害化はタブも除く。検査の集合もタブを含める）。
_EVIL_AGENT = "dev\t\r\nFAKE-ROW\x9b31m\u202eevil\u200b"
_EVIL_TEXT = "fnd\t\r\nFAKE-ROW2\x9b31m\u202eevil\u200b"
# LF 以外の制御・不可視文字（LF は JSON の構造の改行・人間向けの行区切りとして許す）。
_BAD_CHARS_RE = re.compile(
    "[\x00-\x09\x0b-\x1f\x7f-\x9f\u200b-\u200f\u2028\u2029\u202a-\u202e\u2066-\u2069\ufeff]"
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
    # 測定が空振りでないこと: 細工した値の通常部分は出力に現れる（無害化は文字を除くだけ）。
    for normal_part in ("dev", "fnd", "evil", "code-reviewer", "CR-1"):
        assert normal_part in out, f"細工した値の通常部分 {normal_part!r} が出力に無い: {out!r}"
    bad = _BAD_CHARS_RE.findall(out)
    assert not bad, f"生の制御・不可視文字が出ている: {[hex(ord(c)) for c in bad]}"
    fake = [ln for ln in out.splitlines() if ln.lstrip().startswith("FAKE-ROW")]
    assert not fake, f"偽の行が現れている: {fake}"


def test_human_output_sanitizes_before_truncating_finding_text(tmp_path, monkeypatch, capsys):
    """無害化は 60 文字の切り詰めより前に行う: 制御文字が切り詰めの幅を食わない。"""
    db = tmp_path / "c3.db"
    _create_db(db)
    _insert_decision(
        db, reviewer="code-reviewer", checklist_id="CR-1",
        finding="A" * 30 + "\x1b[31m\x9b\u202e\u200b" + "B" * 40,
    )
    out = _run(db, monkeypatch, capsys)
    assert "A" * 30 + "[31m" + "B" * 26 in out, f"無害化後の 60 文字が出ていない: {out!r}"


def test_json_values_match_db_and_emit_no_raw_controls(tmp_path, monkeypatch, capsys):
    """--json: snapshot の値は DB の値と一致し（書き換えられない）、端末に出る文字列に
    生の制御文字が無い。"""
    db = tmp_path / "c3.db"
    _create_db(db)
    _insert_cost(db, _EVIL_AGENT)
    _insert_decision(
        db, reviewer="code-reviewer\r\nFAKE-ROW3", checklist_id="CR-1\r\nFAKE-ROW4",
        finding=_EVIL_TEXT,
    )
    out = _run(db, monkeypatch, capsys, as_json=True)
    bad = _BAD_CHARS_RE.findall(out)
    assert not bad, f"生の制御・不可視文字が出ている: {[hex(ord(c)) for c in bad]}"
    data = json.loads(out)
    (cost_row,) = data["agent_cost"]["rows"]
    assert cost_row["agent_type"] == _EVIL_AGENT
    (example,) = data["prevented_detection"]["examples"]
    assert example["finding_text"] == _EVIL_TEXT
    assert example["reviewer"] == "code-reviewer\r\nFAKE-ROW3"
    assert example["checklist_id"] == "CR-1\r\nFAKE-ROW4"
    (matrix_row,) = data["prevented_detection"]["matrix"]
    assert matrix_row["reviewer"] == "code-reviewer\r\nFAKE-ROW3"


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
    """対照: --since 無しで 0 行なら「収集中」と表示する（期間の文言は出さない）。"""
    db = tmp_path / "c3.db"
    _create_db(db)
    out = _run(db, monkeypatch, capsys)
    assert "収集中" in _section_body(out, "Agent 別コスト")
    assert "収集中" in _section_body(out, "[1] ")


def test_control_json_keys_unchanged(tmp_path, monkeypatch, capsys):
    """対照: --json のキー構成（since 指定・0 行でも変わらない）。"""
    db = tmp_path / "c3.db"
    _create_db(db)
    out = _run(db, monkeypatch, capsys, as_json=True, since="2030-01-01")
    data = json.loads(out)
    assert set(data) == {"generated_at", "since", "examples", "prevented_detection", "agent_cost"}
    assert set(data["agent_cost"]) == {"data_available", "rows"}
    assert set(data["prevented_detection"]) == {"data_available", "headline", "matrix", "examples"}


def test_since_with_rows_in_period_shows_rows_not_no_data_message(tmp_path, monkeypatch, capsys):
    """--since の期間内に行があるとき、人間向け出力に行が表示され、
    「記録はありません」の文言は出ない（期間外の 0 行側との区別）。"""
    db = tmp_path / "c3.db"
    _create_db(db)
    _insert_cost(db, "developer", "2026-01-10T00:00:00")
    _insert_decision(
        db, reviewer="code-reviewer", checklist_id="CR-1", finding="in-period-finding",
        decided_at="2026-01-10T00:00:00",
    )
    out = _run(db, monkeypatch, capsys, since="2026-01-01")
    assert "記録はありません" not in out, f"期間内に行があるのに無データ文言が出ている: {out!r}"
    assert "developer" in _section_body(out, "Agent 別コスト"), f"コストの行が出ていない: {out!r}"
    assert "code-reviewer" in out, f"判断記録の行が出ていない: {out!r}"
