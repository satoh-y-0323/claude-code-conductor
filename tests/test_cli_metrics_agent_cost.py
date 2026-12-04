"""tests/test_cli_metrics_agent_cost.py

tier-routing 撤去後の ``c3 metrics`` / ``c3.db.read_agent_cost_summary`` の振る舞い。

Red の理由（いずれも未実装）:
- 出力が旧のまま（[2] 差し戻し・[3] 手戻りコストを出し、Agent 別コストが無い）
- JSON に agent_cost が無く rework / rework_cost / months が残る
- --months が受理される
- read_agent_cost_summary が想定外の DB 例外まで握って空を返す
- Agent 別コストの読み取り失敗が metrics の exit 1 に届かない
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from c3 import cli
from c3 import db as c3_db
from c3.migrate import apply_pending_migrations


def _make_db(tmp_path: Path) -> Path:
    db = tmp_path / "c3.db"
    apply_pending_migrations(db)
    return db


def _seed_cost(db: Path, *, agent_type: str, recorded_at: str, cost: float = 1.5,
               session: str = "s1", agent_id: str | None = None) -> None:
    conn = sqlite3.connect(str(db))
    try:
        conn.execute(
            "INSERT INTO agent_cost_runs "
            "(session_id, agent_id, agent_type, description, model, attribution_skill, "
            " input_tokens, output_tokens, cache_read_tokens, cache_create_tokens, "
            " total_cost_usd, recorded_at) "
            "VALUES (?, ?, ?, NULL, 'm', NULL, 10, 20, 30, 40, ?, ?)",
            (session, agent_id or f"agent-{agent_type}", agent_type, cost, recorded_at),
        )
        conn.commit()
    finally:
        conn.close()


def _seed_review(db: Path) -> None:
    conn = sqlite3.connect(str(db))
    try:
        conn.execute(
            "INSERT INTO review_decisions "
            "(checklist_id, finding_text, decision, reason, context_summary, "
            " decided_at, reviewer, severity) "
            "VALUES ('CR-1', 'f', 'fixed', NULL, NULL, '2026-01-01T00:00:00', "
            "'code-reviewer', 'high')"
        )
        conn.commit()
    finally:
        conn.close()


def _main(argv: list[str], db: Path, monkeypatch: pytest.MonkeyPatch) -> int:
    monkeypatch.setattr(c3_db, "locate_c3_db", lambda start=None: db)
    return cli.main(argv)


def _json(argv: list[str], db: Path, monkeypatch, capsys) -> dict:
    assert _main(["metrics", "--json", *argv], db, monkeypatch) == 0
    return json.loads(capsys.readouterr().out)


# --- 人間向け出力 -----------------------------------------------------------

def test_human_output_has_two_sections_only(tmp_path, monkeypatch, capsys) -> None:
    db = _make_db(tmp_path)
    _seed_review(db)
    _seed_cost(db, agent_type="developer", recorded_at="2026-01-02T00:00:00")
    assert _main(["metrics"], db, monkeypatch) == 0
    out = capsys.readouterr().out
    assert "[1] 事前検出実績" in out
    assert "Agent 別コスト" in out
    assert "差し戻し" not in out
    assert "手戻り" not in out
    assert "[2]" not in out
    assert "[3]" not in out


# --- JSON の形 --------------------------------------------------------------

def test_json_has_agent_cost_and_drops_old_keys(tmp_path, monkeypatch, capsys) -> None:
    db = _make_db(tmp_path)
    _seed_cost(db, agent_type="developer", recorded_at="2026-01-02T00:00:00")
    data = _json([], db, monkeypatch, capsys)
    for gone in ("rework", "rework_cost", "months"):
        assert gone not in data
    ac = data["agent_cost"]
    assert ac["data_available"] is True
    assert len(ac["rows"]) == 1
    row = ac["rows"][0]
    # キー名は db.read_agent_cost_summary の戻り値（src/c3/db.py:1413-1415）に合わせる
    assert row["agent_type"] == "developer"
    assert row["runs"] == 1
    assert row["total_cost_usd"] == pytest.approx(1.5)
    assert row["input_tokens"] == 10
    assert row["output_tokens"] == 20
    assert row["cache_read_tokens"] == 30
    assert row["cache_create_tokens"] == 40


def test_since_filters_agent_cost_by_recorded_at(tmp_path, monkeypatch, capsys) -> None:
    db = _make_db(tmp_path)
    _seed_cost(db, agent_type="old-agent", recorded_at="2025-12-31T23:59:59")
    _seed_cost(db, agent_type="new-agent", recorded_at="2026-01-01T00:00:00")
    data = _json(["--since", "2026-01-01"], db, monkeypatch, capsys)
    types = {r["agent_type"] for r in data["agent_cost"]["rows"]}
    assert types == {"new-agent"}


def test_no_cost_rows_is_unavailable_exit0(tmp_path, monkeypatch, capsys) -> None:
    db = _make_db(tmp_path)
    data = _json([], db, monkeypatch, capsys)
    assert data["agent_cost"]["data_available"] is False
    assert data["agent_cost"]["rows"] == []


def test_missing_cost_table_is_unavailable_exit0(tmp_path, monkeypatch, capsys) -> None:
    db = _make_db(tmp_path)
    conn = sqlite3.connect(str(db))
    try:
        conn.execute("DROP TABLE agent_cost_runs")
        conn.commit()
    finally:
        conn.close()
    data = _json([], db, monkeypatch, capsys)
    assert data["agent_cost"]["data_available"] is False
    assert data["agent_cost"]["rows"] == []


def test_agent_types_are_not_capped(tmp_path, monkeypatch, capsys) -> None:
    db = _make_db(tmp_path)
    for i in range(60):
        _seed_cost(db, agent_type=f"agent-type-{i:02d}", recorded_at="2026-01-02T00:00:00")
    data = _json([], db, monkeypatch, capsys)
    assert len(data["agent_cost"]["rows"]) == 60


# --- 想定外の DB 例外は握らない --------------------------------------------

def _break_cost_table(db: Path) -> None:
    """agent_cost_runs を total_cost_usd 列の無いテーブルに置き換える（[1] の読み取りは無傷）。"""
    conn = sqlite3.connect(str(db))
    try:
        conn.execute("DROP TABLE agent_cost_runs")
        conn.execute(
            "CREATE TABLE agent_cost_runs (session_id TEXT, agent_id TEXT, "
            "agent_type TEXT, recorded_at TEXT)"
        )
        conn.execute(
            "INSERT INTO agent_cost_runs VALUES ('s', 'a', 'developer', '2026-01-02T00:00:00')"
        )
        conn.commit()
    finally:
        conn.close()


def test_db_layer_returns_empty_only_when_table_missing(tmp_path) -> None:
    db = tmp_path / "bare.db"
    sqlite3.connect(str(db)).close()  # テーブルが 1 つも無い DB
    assert c3_db.read_agent_cost_summary(db_path=db) == []


def test_db_layer_propagates_unexpected_db_error(tmp_path) -> None:
    db = _make_db(tmp_path)
    _break_cost_table(db)
    with pytest.raises(sqlite3.Error):
        c3_db.read_agent_cost_summary(db_path=db)


def test_db_layer_propagates_corrupt_db(tmp_path) -> None:
    db = tmp_path / "corrupt.db"
    db.write_bytes(b"this is not a sqlite database" * 100)
    with pytest.raises(sqlite3.Error):
        c3_db.read_agent_cost_summary(db_path=db)


def test_cli_exit1_with_type_name_only_when_cost_read_fails(
    tmp_path, monkeypatch, capsys
) -> None:
    db = _make_db(tmp_path)
    _seed_review(db)  # [1] は読める
    _break_cost_table(db)
    assert _main(["metrics"], db, monkeypatch) == 1
    err = capsys.readouterr().err
    assert "OperationalError" in err
    assert "total_cost_usd" not in err  # 例外本文（内部スキーマ名）は出さない


# --- 受け付けなくなる引数 ----------------------------------------------------

def test_months_option_is_rejected(tmp_path, monkeypatch) -> None:
    db = _make_db(tmp_path)
    with pytest.raises(SystemExit) as ei:
        _main(["metrics", "--months", "3"], db, monkeypatch)
    assert ei.value.code == 2
