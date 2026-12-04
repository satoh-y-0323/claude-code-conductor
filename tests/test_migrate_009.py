"""tests/test_migrate_009.py

009_drop_agent_outcomes.sql（tier-routing 撤去に伴う agent_outcomes 削除）の適用テスト。

測る性質: 009 適用後に agent_outcomes テーブルと 004 が作ったインデックス 2 種が存在しない。
行ありの既存 DB（008 まで適用済み）と新規 DB の両方で適用が成功し、
schema_migrations に '009' が入る。

既存 DB のケースは、008 までを適用した限定ディレクトリ（conftest の
``apply_migrations_through`` フィクスチャ）で行あり DB を作ってから 009 を当てる。
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from c3.migrate import apply_pending_migrations

_OLD_INDEXES = ("idx_agent_outcomes_cell", "idx_agent_outcomes_session")


def _names(db: Path, kind: str) -> set[str]:
    conn = sqlite3.connect(str(db))
    try:
        return {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type = ?", (kind,))
        }
    finally:
        conn.close()


def _versions(db: Path) -> set[str]:
    conn = sqlite3.connect(str(db))
    try:
        return {r[0] for r in conn.execute("SELECT version FROM schema_migrations")}
    finally:
        conn.close()


def _assert_dropped(db: Path) -> None:
    assert "agent_outcomes" not in _names(db, "table")
    indexes = _names(db, "index")
    for idx in _OLD_INDEXES:
        assert idx not in indexes, f"{idx} が残っている"
    assert "009" in _versions(db)


def test_apply_to_fresh_db_drops_agent_outcomes(tmp_path: Path) -> None:
    db = tmp_path / "c3.db"
    applied = apply_pending_migrations(db)
    assert "009" in applied
    _assert_dropped(db)


def test_apply_to_existing_db_with_rows(tmp_path: Path, apply_migrations_through) -> None:
    # 008 まで適用済みで agent_outcomes に行がある既存 DB を作る。
    db = tmp_path / "c3.db"
    applied8 = apply_migrations_through(db, tmp_path, "008")
    assert applied8[-1] == "008"

    conn = sqlite3.connect(str(db))
    try:
        conn.execute(
            "INSERT INTO agent_outcomes "
            "(role, task_complexity, tier, success, gate, note, session_id, ts) "
            "VALUES ('developer', 'medium', 'sonnet', 1, NULL, NULL, 's1', '2026-01-01T00:00:00')"
        )
        conn.commit()
        assert conn.execute("SELECT COUNT(*) FROM agent_outcomes").fetchone()[0] == 1
    finally:
        conn.close()

    applied = apply_pending_migrations(db)  # 既定の実 migrations ディレクトリ
    assert "009" in applied  # 009 以降に migration が増えても、009 の適用だけを測る
    _assert_dropped(db)


def test_apply_is_idempotent_after_009(tmp_path: Path) -> None:
    db = tmp_path / "c3.db"
    apply_pending_migrations(db)
    assert apply_pending_migrations(db) == []
    _assert_dropped(db)
