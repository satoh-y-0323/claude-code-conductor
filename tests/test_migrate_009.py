"""tests/test_migrate_009.py

009_drop_agent_outcomes.sql（tier-routing 撤去に伴う agent_outcomes 削除）の適用テスト。

測る性質: 009 適用後に agent_outcomes テーブルと 004 が作ったインデックス 2 種が存在しない。
行ありの既存 DB（008 まで適用済み）と新規 DB の両方で適用が成功し、
schema_migrations に '009' が入る。

Red の理由: 009 が未実装（src/c3/migrations/009_drop_agent_outcomes.sql が無い）ため、
apply_pending_migrations が '009' を適用しない。
"""
from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

import c3.migrate as c3_migrate
from c3.migrate import apply_pending_migrations

_REAL_DIR = Path(c3_migrate.__file__).parent / "migrations"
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


def test_apply_to_existing_db_with_rows(tmp_path: Path) -> None:
    # 008 まで適用済みで agent_outcomes に行がある既存 DB を作る。
    upto8 = tmp_path / "upto8"
    upto8.mkdir()
    for p in sorted(_REAL_DIR.glob("00[1-8]_*.sql")):
        shutil.copy(p, upto8 / p.name)
    db = tmp_path / "c3.db"
    applied8 = apply_pending_migrations(db, upto8)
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
    assert applied == ["009"]
    _assert_dropped(db)


def test_apply_is_idempotent_after_009(tmp_path: Path) -> None:
    db = tmp_path / "c3.db"
    apply_pending_migrations(db)
    assert apply_pending_migrations(db) == []
    _assert_dropped(db)
