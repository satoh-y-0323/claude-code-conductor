"""Tests for src/c3/db.py:locate_c3_db() + v2.21.0 usage-ingester ヘルパー

`locate_c3_db()` の 3 経路を契約として固定する回帰テスト:
  1. C3_DB_PATH env (worktree 内子プロセス用、v2.0.0+)
  2. C3_PO_DB_PATH env (legacy, v1.x 互換)
  3. CWD からの親遡り fallback

G 群 (6 件): insert_agent_cost_run / read_agent_cost_summary /
             get_ingest_offset / set_ingest_offset のヘルパーテスト
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import pytest

from c3.db import (
    get_ingest_offset,
    insert_agent_cost_run,
    locate_c3_db,
    read_agent_cost_summary,
    set_ingest_offset,
)

def _make_fake_db(base: Path) -> Path:
    """`base/.claude/state/c3.db` を作って返す。

    locate_c3_db は is_file() 判定のみ行い中身を読まないため、
    空ファイルで十分。
    """
    db_path = base / ".claude" / "state" / "c3.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db_path.touch()
    return db_path


def _assert_fallback_warning(caplog: pytest.LogCaptureFixture) -> None:
    """env が無効値・ディレクトリ等で fallback した時の警告内容を契約として固定する。

    NOTE: src/c3/db.py の現在の警告フォーマット
      "%s set but file not found: %s (falling back to traversal)"
    を現状スナップショットとして検証する。将来ログメッセージを精緻化する場合は
    本ヘルパーを意図的に更新すること（caplog の片側 OR では検出できないため）。
    """
    assert "C3_DB_PATH" in caplog.text, "Warning must mention env var name C3_DB_PATH."
    assert "file not found" in caplog.text, (
        "Warning must mention 'file not found' (current db.py message). "
        "If db.py message is intentionally refined, update this assertion."
    )
    assert "falling back to traversal" in caplog.text, (
        "Warning must mention 'falling back to traversal' (current db.py message). "
        "If db.py message is intentionally refined, update this assertion."
    )


def _iso_days_ago(days: float) -> str:
    """UTC 秒精度 ISO 文字列で `days` 日前の時刻を返す（時間窓テスト用）。"""
    from datetime import datetime, timedelta, timezone  # noqa: PLC0415
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")


def _now_iso() -> str:
    return _iso_days_ago(0)


def test_locate_c3_db_env_priority(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """C3_DB_PATH が設定されていれば、CWD 親遡りより優先される."""
    env_db = _make_fake_db(tmp_path / "env_root")
    cwd_db = _make_fake_db(tmp_path / "cwd_root")
    cwd_subdir = tmp_path / "cwd_root" / "sub" / "deeper"
    cwd_subdir.mkdir(parents=True)

    monkeypatch.setenv("C3_DB_PATH", str(env_db))
    monkeypatch.delenv("C3_PO_DB_PATH", raising=False)

    result = locate_c3_db(start=cwd_subdir)

    assert result == env_db.resolve(), (
        f"C3_DB_PATH should win over parent traversal. "
        f"Expected {env_db.resolve()}, got {result}"
    )
    assert result != cwd_db.resolve(), (
        "Parent traversal should NOT have been triggered while C3_DB_PATH is valid."
    )


def test_locate_c3_db_legacy_env_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    """C3_DB_PATH 未設定で C3_PO_DB_PATH が設定されていれば legacy 経路で解決。
    またこのとき deprecation 警告が WARNING で発火する。"""
    legacy_db = _make_fake_db(tmp_path / "legacy_root")

    monkeypatch.delenv("C3_DB_PATH", raising=False)
    monkeypatch.setenv("C3_PO_DB_PATH", str(legacy_db))

    with caplog.at_level(logging.WARNING, logger="c3.db"):
        result = locate_c3_db(start=tmp_path)

    assert result == legacy_db.resolve(), (
        f"C3_PO_DB_PATH should resolve when C3_DB_PATH is unset. "
        f"Expected {legacy_db.resolve()}, got {result}"
    )
    assert "C3_PO_DB_PATH is deprecated" in caplog.text, (
        "Legacy env path should emit a deprecation warning."
    )


def test_locate_c3_db_parent_traversal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """env 未設定なら start から親遡りで .claude/state/c3.db を見つける."""
    root_db = _make_fake_db(tmp_path)
    deep = tmp_path / "a" / "b" / "c"
    deep.mkdir(parents=True)

    monkeypatch.delenv("C3_DB_PATH", raising=False)
    monkeypatch.delenv("C3_PO_DB_PATH", raising=False)

    result = locate_c3_db(start=deep)

    assert result == root_db.resolve(), (
        f"Parent traversal should find .claude/state/c3.db. "
        f"Expected {root_db.resolve()}, got {result}"
    )


def test_locate_c3_db_invalid_env_falls_back_to_traversal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    """env が設定されていても指すパスが無効ならば親遡り fallback に進む."""
    valid_db = _make_fake_db(tmp_path)

    monkeypatch.setenv("C3_DB_PATH", str(tmp_path / "nonexistent.db"))
    monkeypatch.delenv("C3_PO_DB_PATH", raising=False)

    with caplog.at_level(logging.WARNING, logger="c3.db"):
        result = locate_c3_db(start=tmp_path)

    assert result == valid_db.resolve(), (
        "Invalid env path should fall through to parent traversal."
    )
    _assert_fallback_warning(caplog)


def test_locate_c3_db_env_pointing_to_directory_falls_back_to_traversal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    """ディレクトリ指定のテスト（SR L-3 追加）。

    `test_locate_c3_db_invalid_env_falls_back_to_traversal` は env が「存在しない
    ファイルパス」を指すケースをカバーするが、本テストは env が「実在するディレクトリ」
    を指すケースをカバーする（is_file() False の別経路）。setup は env に
    `tmp_path/some_dir` (mkdir 済) を設定し、親遡り fallback 用に
    `_make_fake_db(tmp_path)` で `tmp_path/.claude/state/c3.db` を別途用意する。

    SR L-3 指摘: ディレクトリ指定でも "file not found" のログが出る（診断メッセージの
    誤解可能性）。この挙動をテストとして固定し、将来の修正時に意図的な変更として検出する。
    """
    some_dir = tmp_path / "some_dir"
    some_dir.mkdir()
    valid_db = _make_fake_db(tmp_path)

    monkeypatch.setenv("C3_DB_PATH", str(some_dir))
    monkeypatch.delenv("C3_PO_DB_PATH", raising=False)

    with caplog.at_level(logging.WARNING, logger="c3.db"):
        result = locate_c3_db(start=tmp_path)

    assert result == valid_db.resolve(), (
        "Directory env path should fall through to parent traversal."
    )
    _assert_fallback_warning(caplog)


# ---------------------------------------------------------------------------
# G 群: insert_agent_cost_run / read_agent_cost_summary / offset ヘルパー (6 件)
# ---------------------------------------------------------------------------


def _make_c3_db(tmp_path: Path) -> Path:
    """tmp_path に c3.db を作成して 001+002 migration を適用する。"""
    from c3.migrate import apply_pending_migrations  # noqa: PLC0415
    db_path = tmp_path / "c3.db"
    apply_pending_migrations(db_path)
    return db_path


class TestAgentCostHelpers:
    """G 群: v2.21.0 で追加した 4 ヘルパーのテスト。"""

    def test_insert_and_summary(self, tmp_path: Path):
        """G1: insert_agent_cost_run → read_agent_cost_summary で集計が返る。"""
        db = _make_c3_db(tmp_path)

        ok = insert_agent_cost_run(
            session_id="aaaabbbb-cccc-dddd-eeee-000000000001",
            agent_id="agent-abc",
            agent_type="developer",
            description="Test agent",
            model="claude-sonnet-4-6-20260101",
            attribution_skill=None,
            input_tokens=1000,
            output_tokens=500,
            cache_read_tokens=200,
            cache_create_tokens=100,
            total_cost_usd=0.005,
            db_path=db,
        )
        assert ok is True

        summary = read_agent_cost_summary(db_path=db)
        assert len(summary) == 1
        row = summary[0]
        assert row["agent_type"] == "developer"
        assert row["runs"] == 1
        assert abs(row["total_cost_usd"] - 0.005) < 1e-9
        assert row["input_tokens"] == 1000
        assert row["output_tokens"] == 500

    def test_upsert_overwrites_not_appends(self, tmp_path: Path):
        """G2: 同一 PK で upsert すると上書きされ行が増えない。"""
        db = _make_c3_db(tmp_path)

        kwargs = dict(
            session_id="aaaabbbb-cccc-dddd-eeee-000000000002",
            agent_id="agent-abc",
            agent_type="developer",
            description=None,
            model="claude-sonnet-4-6-20260101",
            attribution_skill=None,
            db_path=db,
        )
        insert_agent_cost_run(
            **kwargs,
            input_tokens=100, output_tokens=50,
            cache_read_tokens=0, cache_create_tokens=0,
            total_cost_usd=0.001,
        )
        insert_agent_cost_run(
            **kwargs,
            input_tokens=200, output_tokens=100,
            cache_read_tokens=0, cache_create_tokens=0,
            total_cost_usd=0.002,
        )

        summary = read_agent_cost_summary(db_path=db)
        assert len(summary) == 1
        assert summary[0]["runs"] == 1, "upsert で行が増えてはいけない"
        assert summary[0]["input_tokens"] == 200, "最新値に上書きされるはず"

    def test_different_model_creates_separate_row(self, tmp_path: Path):
        """G3: 別 model は別行になる（PK に model が含まれる）。"""
        db = _make_c3_db(tmp_path)

        base = dict(
            session_id="aaaabbbb-cccc-dddd-eeee-000000000003",
            agent_id="agent-abc",
            agent_type="developer",
            description=None,
            attribution_skill=None,
            input_tokens=100, output_tokens=50,
            cache_read_tokens=0, cache_create_tokens=0,
            total_cost_usd=0.001,
            db_path=db,
        )
        insert_agent_cost_run(**base, model="claude-sonnet-4-6-20260101")
        insert_agent_cost_run(**base, model="claude-haiku-4-5-20260101")

        summary = read_agent_cost_summary(db_path=db)
        total_runs = sum(r["runs"] for r in summary)
        assert total_runs == 2, f"別 model が別行にならなかった: {summary}"

    def test_get_ingest_offset_unset_returns_zero(self, tmp_path: Path):
        """G4: get_ingest_offset — 未設定キーは 0 を返す。"""
        db = _make_c3_db(tmp_path)
        offset = get_ingest_offset("nonexistent-key", db_path=db)
        assert offset == 0

    def test_set_get_ingest_offset_round_trip(self, tmp_path: Path):
        """G5: set_ingest_offset → get_ingest_offset round-trip。"""
        db = _make_c3_db(tmp_path)

        ok = set_ingest_offset("session-abc:mainline", 42, db_path=db)
        assert ok is True

        offset = get_ingest_offset("session-abc:mainline", db_path=db)
        assert offset == 42

        # 更新も確認
        set_ingest_offset("session-abc:mainline", 99, db_path=db)
        assert get_ingest_offset("session-abc:mainline", db_path=db) == 99

    def test_db_absent_returns_silent_failures(self, tmp_path: Path):
        """G6: DB 不在パスで insert/summary/get/set が False/[]/0/False（静かに失敗）。"""
        absent_db = tmp_path / "nonexistent.db"

        insert_ok = insert_agent_cost_run(
            session_id="aaaabbbb-cccc-dddd-eeee-000000000006",
            agent_id="mainline",
            agent_type="mainline",
            description=None,
            model="claude-opus-4-7-20260101",
            attribution_skill=None,
            input_tokens=10,
            output_tokens=5,
            cache_read_tokens=0,
            cache_create_tokens=0,
            total_cost_usd=0.0,
            db_path=absent_db,
        )
        assert insert_ok is False

        summary = read_agent_cost_summary(db_path=absent_db)
        assert summary == []

        offset = get_ingest_offset("some-key", db_path=absent_db)
        assert offset == 0

        set_ok = set_ingest_offset("some-key", 10, db_path=absent_db)
        assert set_ok is False


# ---------------------------------------------------------------------------
# migration 003 適用済み DB ヘルパー
# ---------------------------------------------------------------------------


def _make_c3_db_v003(tmp_path: Path) -> Path:
    """tmp_path に c3.db を作成して 003 migration まで適用する。"""
    from c3.migrate import apply_pending_migrations  # noqa: PLC0415
    db_path = tmp_path / "c3.db"
    apply_pending_migrations(db_path)
    return db_path


# ---------------------------------------------------------------------------
# SR-R-001 統一: 例外ログが type(exc).__name__ を出力することを検証
# ---------------------------------------------------------------------------


class TestExceptionLogTypeName:
    """C-(1): 例外発生時にログ本文へ型名が出て生 exc message が出ないことを検証。

    fetch_prevented_findings を代表例として使用する（tier-routing 撤去で
    read_agent_tier_params が消えたため、DB 例外を握ってログする残存関数に差し替え。
    ログ規約は同一）。
    corrupt なバイナリを DB として渡すことで sqlite3.DatabaseError
    （not an SQLite3 database）を発生させ、caplog でログ本文に型名が含まれ
    生 message が含まれないことを確認する。
    """

    def test_fetch_prevented_findings_logs_exception_type_not_message(
        self,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """SR-R-001: fetch_prevented_findings は例外発生時に type(exc).__name__ をログに出す。

        corrupt DB を渡すと sqlite3.DatabaseError が上がる。
        - ログ本文に "DatabaseError" が含まれる
        - ログ本文に生 exc message（"not an SQLite3 database" 等）が含まれない
        - 戻り値は空リスト（型名のみのログで例外を握る）
        """
        from c3.db import fetch_prevented_findings  # noqa: PLC0415

        # corrupt なバイナリファイルを作成して DB として渡す
        corrupt_db = tmp_path / "corrupt.db"
        corrupt_db.write_bytes(b"this is not a valid sqlite3 database file")

        with caplog.at_level(logging.WARNING, logger="c3.db"):
            result = fetch_prevented_findings(db_path=corrupt_db)

        # 戻り値は空リスト（エラー時も例外を投げない）
        assert result == []

        # ログ本文に型名が含まれる
        assert "DatabaseError" in caplog.text, (
            f"Log must contain exception type name 'DatabaseError'. caplog.text={caplog.text!r}"
        )
        # 生 exc message が含まれない（SR-R-001: 情報漏洩防止）
        assert "not an SQLite3 database" not in caplog.text, (
            "Log must NOT contain raw exception message. caplog.text={caplog.text!r}"
        )


class TestMissingTableLogsDebugNotWarning:
    """N7 群: 想定内の missing-table（sqlite3.OperationalError）は debug でログし
    WARNING を出さない（bare except 整理＝OperationalError/Exception 分類の一貫化）。

    対となる TestExceptionLogTypeName は corrupt-DB（DatabaseError）が WARNING で
    出ることを固定している。本群は「テーブル未作成は静かに（debug）」を固定する。
    """

    def test_fetch_prevented_findings_missing_table_is_debug_not_warning(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """代表例は fetch_prevented_findings（tier-routing 撤去で read_agent_tier_params が
        消えたため、同じログ規約を持つ残存関数に差し替え）。"""
        import sqlite3  # noqa: PLC0415

        from c3.db import fetch_prevented_findings  # noqa: PLC0415

        # マイグレーション未適用＝review_decisions テーブルが無い有効な空 DB
        empty_db = tmp_path / "empty.db"
        sqlite3.connect(str(empty_db)).close()

        with caplog.at_level(logging.DEBUG, logger="c3.db"):
            result = fetch_prevented_findings(db_path=empty_db)

        # 戻り値は空リスト（graceful degradation 維持）
        assert result == []
        # 想定内の missing-table は WARNING を出さない
        warnings = [r for r in caplog.records if r.levelno >= logging.WARNING]
        assert not warnings, (
            f"missing-table は WARNING を出すべきでない: {[r.getMessage() for r in warnings]}"
        )
        # debug に table 関連メッセージが出る
        assert "table not found or inaccessible" in caplog.text

    def test_insert_review_decision_missing_table_is_debug_not_warning(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """書き込み系（bool 返却）でも missing-table は debug・False 返却・WARNING なし。"""
        import sqlite3  # noqa: PLC0415

        from c3.db import insert_review_decision  # noqa: PLC0415

        empty_db = tmp_path / "empty.db"
        sqlite3.connect(str(empty_db)).close()

        with caplog.at_level(logging.DEBUG, logger="c3.db"):
            ok = insert_review_decision(
                checklist_id="CR-X-001",
                finding_text="t",
                decision="fixed",
                reviewer="code-reviewer",
                db_path=empty_db,
            )

        # 書き込み失敗（テーブル無し）→ False（graceful degradation）
        assert ok is False
        warnings = [r for r in caplog.records if r.levelno >= logging.WARNING]
        assert not warnings, (
            f"missing-table は WARNING を出すべきでない: {[r.getMessage() for r in warnings]}"
        )
        assert "table not found or inaccessible" in caplog.text


# ---------------------------------------------------------------------------
# T2 test-record: insert_review_decision の severity 拡張 + レガシーフォールバック
# plan-report-20260706-221212.md T2 / architecture-report-20260706-213701.md §2-3(1)
# ---------------------------------------------------------------------------


def _make_legacy_review_decisions_db(tmp_path: Path) -> Path:
    """severity 列を持たない旧スキーマ（migration 006 適用前相当）の
    review_decisions テーブルのみを持つ DB を作った（レガシーフォールバック検証専用）。
    """
    import sqlite3  # noqa: PLC0415

    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            "CREATE TABLE review_decisions ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "checklist_id TEXT NOT NULL,"
            "finding_text TEXT NOT NULL,"
            "decision TEXT NOT NULL,"
            "reason TEXT,"
            "context_summary TEXT,"
            "decided_at TEXT NOT NULL,"
            "reviewer TEXT NOT NULL"
            ")"
        )
        conn.commit()
    finally:
        conn.close()
    return db_path


class TestInsertReviewDecisionSeverity:
    """insert_review_decision の severity 列往復・省略時 NULL・レガシーフォールバックを
    固定した（T2 test-record・architecture-report §2-3(1)）。"""

    def test_insert_with_severity_roundtrip(self, tmp_path: Path) -> None:
        """severity 付きで INSERT した値が SELECT で往復して取得できた。"""
        import sqlite3  # noqa: PLC0415

        from c3.db import insert_review_decision  # noqa: PLC0415

        db_path = _make_c3_db(tmp_path)
        ok = insert_review_decision(
            checklist_id="CR-X-001",
            finding_text="f",
            decision="fixed",
            reviewer="code-reviewer",
            severity="high",
            db_path=db_path,
        )
        assert ok is True

        conn = sqlite3.connect(str(db_path))
        try:
            row = conn.execute(
                "SELECT severity FROM review_decisions WHERE checklist_id = ?",
                ("CR-X-001",),
            ).fetchone()
        finally:
            conn.close()
        assert row is not None
        assert row[0] == "high"

    def test_insert_without_severity_is_null(self, tmp_path: Path) -> None:
        """severity 省略時は NULL で記録された。"""
        import sqlite3  # noqa: PLC0415

        from c3.db import insert_review_decision  # noqa: PLC0415

        db_path = _make_c3_db(tmp_path)
        ok = insert_review_decision(
            checklist_id="CR-X-002",
            finding_text="f",
            decision="fixed",
            reviewer="code-reviewer",
            db_path=db_path,
        )
        assert ok is True

        conn = sqlite3.connect(str(db_path))
        try:
            row = conn.execute(
                "SELECT severity FROM review_decisions WHERE checklist_id = ?",
                ("CR-X-002",),
            ).fetchone()
        finally:
            conn.close()
        assert row is not None
        assert row[0] is None

    def test_insert_legacy_schema_falls_back_to_seven_columns(self, tmp_path: Path) -> None:
        """severity 列不在のレガシー DB では旧 7 列 INSERT に 1 回だけリトライして
        True を返し、行が記録された。"""
        import sqlite3  # noqa: PLC0415

        from c3.db import insert_review_decision  # noqa: PLC0415

        db_path = _make_legacy_review_decisions_db(tmp_path)
        ok = insert_review_decision(
            checklist_id="CR-X-003",
            finding_text="f",
            decision="fixed",
            reviewer="code-reviewer",
            severity="high",
            db_path=db_path,
        )
        assert ok is True

        conn = sqlite3.connect(str(db_path))
        try:
            row = conn.execute(
                "SELECT checklist_id, decision FROM review_decisions WHERE checklist_id = ?",
                ("CR-X-003",),
            ).fetchone()
        finally:
            conn.close()
        assert row is not None
        assert row[1] == "fixed"


# ---------------------------------------------------------------------------
# [item4 SR-V-001] insert_review_decision 自体の軽量検証（多層防御）
# security-review-report-20260707-015605.md 指摘4・plan-report-20260707-020503.md
# fc1-tester。record_review_decision.py（アプリ層）の検証は維持される前提で、
# db 層にも二層目の検証を設けフェイルセーフ（例外を投げず False 返却/NULL
# 化/切り詰め）で防御することを固定する。impl 前は Red だった（当時 insert_review_decision
# は checklist_id 形式・severity 語彙・文字列長のいずれも検証しなかった）。
# ---------------------------------------------------------------------------


class TestInsertReviewDecisionInputValidation:
    """insert_review_decision 自体の軽量検証（SR-V-001 item4）を固定した。"""

    def test_invalid_checklist_id_format_returns_false_without_exception(
        self, tmp_path: Path,
    ) -> None:
        """形式不正な checklist_id（CR-/SR-/DC- 接頭辞ですらない）は
        例外を投げず False を返す。"""
        from c3.db import insert_review_decision  # noqa: PLC0415

        db_path = _make_c3_db(tmp_path)
        ok = insert_review_decision(
            checklist_id="bogus",
            finding_text="f",
            decision="fixed",
            reviewer="code-reviewer",
            db_path=db_path,
        )
        assert ok is False

    def test_severity_outside_vocabulary_is_nulled_and_insert_succeeds(
        self, tmp_path: Path,
    ) -> None:
        """語彙外 severity（例: 大文字 "Med"）は NULL 化されて INSERT が成功する
        （例外を投げない・フェイルセーフ規律維持）。"""
        import sqlite3  # noqa: PLC0415

        from c3.db import insert_review_decision  # noqa: PLC0415

        db_path = _make_c3_db(tmp_path)
        ok = insert_review_decision(
            checklist_id="CR-V-001",
            finding_text="f",
            decision="fixed",
            reviewer="code-reviewer",
            severity="Med",
            db_path=db_path,
        )
        assert ok is True

        conn = sqlite3.connect(str(db_path))
        try:
            row = conn.execute(
                "SELECT severity FROM review_decisions WHERE checklist_id = ?",
                ("CR-V-001",),
            ).fetchone()
        finally:
            conn.close()
        assert row is not None
        assert row[0] is None, "語彙外 severity は NULL 化されるべき"

    def test_overlong_finding_text_reason_context_summary_are_truncated(
        self, tmp_path: Path,
    ) -> None:
        """過長な finding_text/reason/context_summary は上限で切り詰められて
        INSERT が成功する（例外を投げない）。"""
        import sqlite3  # noqa: PLC0415

        from c3.db import insert_review_decision  # noqa: PLC0415

        db_path = _make_c3_db(tmp_path)
        overlong = "x" * 10_000

        ok = insert_review_decision(
            checklist_id="CR-V-002",
            finding_text=overlong,
            decision="fixed",
            reason=overlong,
            context_summary=overlong,
            reviewer="code-reviewer",
            db_path=db_path,
        )
        assert ok is True

        conn = sqlite3.connect(str(db_path))
        try:
            row = conn.execute(
                "SELECT finding_text, reason, context_summary FROM review_decisions "
                "WHERE checklist_id = ?",
                ("CR-V-002",),
            ).fetchone()
        finally:
            conn.close()
        assert row is not None
        assert len(row[0]) < len(overlong), "finding_text が上限で切り詰められるべき"
        assert len(row[1]) < len(overlong), "reason が上限で切り詰められるべき"
        assert len(row[2]) < len(overlong), "context_summary が上限で切り詰められるべき"


# ---------------------------------------------------------------------------
# [SR新規1 SR-V-001] insert_review_decision の非 str 型入力に対するフェイルセーフ
# security-review-report-20260707-022656.md 新規1・plan-report-20260707-023441.md
# fd1-tester。item4 の検証コード（A: checklist_id prefix / B: severity 正規化 /
# C: _truncate_review_text）が DB アクセスを保護する try/except の外にあり、
# 非 str 型（None/int 等）を渡すと TypeError/AttributeError が呼び出し元へ
# 未捕捉のまま伝播していた。本 Red は impl 前時点で、非 str 型入力に対しても
# 例外が伝播せずフェイルセーフ（False 返却/NULL 化/素通し）になることを固定する。
# ---------------------------------------------------------------------------


class TestInsertReviewDecisionNonStrTypeFailSafe:
    """insert_review_decision に非 str 型を渡しても例外が伝播しないことを固定した
    （SR-V-001 新規1）。"""

    def test_non_str_checklist_id_returns_false_without_exception(
        self, tmp_path: Path,
    ) -> None:
        """checklist_id が None/int（非 str）でも例外を送出せず False を返す。"""
        from c3.db import insert_review_decision  # noqa: PLC0415

        db_path = _make_c3_db(tmp_path)
        for bad_checklist_id in (None, 123):
            ok = insert_review_decision(
                checklist_id=bad_checklist_id,
                finding_text="f",
                decision="fixed",
                reviewer="code-reviewer",
                db_path=db_path,
            )
            assert ok is False

    def test_non_str_severity_is_nulled_without_exception(
        self, tmp_path: Path,
    ) -> None:
        """severity が int（非 str）でも例外を送出せず NULL 化されて
        INSERT が成功する。"""
        import sqlite3  # noqa: PLC0415

        from c3.db import insert_review_decision  # noqa: PLC0415

        db_path = _make_c3_db(tmp_path)
        ok = insert_review_decision(
            checklist_id="CR-X-010",
            finding_text="f",
            decision="fixed",
            reviewer="code-reviewer",
            severity=123,
            db_path=db_path,
        )
        assert ok is True

        conn = sqlite3.connect(str(db_path))
        try:
            row = conn.execute(
                "SELECT severity FROM review_decisions WHERE checklist_id = ?",
                ("CR-X-010",),
            ).fetchone()
        finally:
            conn.close()
        assert row is not None
        assert row[0] is None, "非 str severity は NULL 化されるべき"

    def test_non_str_finding_text_does_not_raise(self, tmp_path: Path) -> None:
        """非 str truthy 値の finding_text（int）を渡しても例外を送出せず
        INSERT が成功する。"""
        from c3.db import insert_review_decision  # noqa: PLC0415

        db_path = _make_c3_db(tmp_path)
        ok = insert_review_decision(
            checklist_id="CR-X-011",
            finding_text=123,
            decision="fixed",
            reviewer="code-reviewer",
            db_path=db_path,
        )
        assert ok is True


def _seed_review_decision(
    db: Path,
    *,
    checklist_id: str,
    decision: str,
    reviewer: str,
    severity: str | None,
    decided_at_iso: str,
    finding_text: str = "finding text",
) -> None:
    """review_decisions に任意の decided_at（ISO8601 文字列）で 1 行 INSERT した。

    insert_review_decision(decided_at=...) は datetime を受け取り
    isoformat(timespec="seconds") で保存するため、本ヘルパーは ISO 文字列を
    datetime.fromisoformat() で変換して渡す（since 境界を厳密に制御するため）。
    """
    from datetime import datetime as _datetime  # noqa: PLC0415

    from c3.db import insert_review_decision  # noqa: PLC0415

    insert_review_decision(
        checklist_id=checklist_id,
        finding_text=finding_text,
        decision=decision,
        reviewer=reviewer,
        severity=severity,
        decided_at=_datetime.fromisoformat(decided_at_iso),
        db_path=db,
    )


class TestReadReviewDecisionMatrix:
    """Q1 群: read_review_decision_matrix(db_path=None, since=None) -> list[dict]。"""

    def test_reviewer_severity_decision_counts(self, tmp_path: Path):
        """Q1-1: reviewer×severity×decision の件数が正しく集計される。"""
        from c3.db import read_review_decision_matrix  # noqa: PLC0415
        db = _make_c3_db(tmp_path)
        _seed_review_decision(db, checklist_id="CR-Q-001", decision="fixed",
                               reviewer="code-reviewer", severity="high",
                               decided_at_iso=_now_iso())
        _seed_review_decision(db, checklist_id="CR-Q-002", decision="fixed",
                               reviewer="code-reviewer", severity="high",
                               decided_at_iso=_now_iso())
        _seed_review_decision(db, checklist_id="SR-A-001", decision="accepted",
                               reviewer="security-reviewer", severity="medium",
                               decided_at_iso=_now_iso())

        result = read_review_decision_matrix(db_path=db)

        buckets = {(r["reviewer"], r["severity"], r["decision"]): r["count"] for r in result}
        assert buckets[("code-reviewer", "high", "fixed")] == 2
        assert buckets[("security-reviewer", "medium", "accepted")] == 1

    def test_severity_null_becomes_unknown_bucket(self, tmp_path: Path):
        """Q1-2: severity=NULL は "unknown" バケットに集計される。"""
        from c3.db import read_review_decision_matrix  # noqa: PLC0415
        db = _make_c3_db(tmp_path)
        _seed_review_decision(db, checklist_id="CR-NEW", decision="fixed",
                               reviewer="code-reviewer", severity=None,
                               decided_at_iso=_now_iso())

        result = read_review_decision_matrix(db_path=db)
        buckets = {(r["reviewer"], r["severity"], r["decision"]): r["count"] for r in result}
        assert buckets[("code-reviewer", "unknown", "fixed")] == 1

    def test_since_filter_excludes_older_rows(self, tmp_path: Path):
        """Q1-3: since 指定時、decided_at < since の行は除外される。"""
        from c3.db import read_review_decision_matrix  # noqa: PLC0415
        db = _make_c3_db(tmp_path)
        _seed_review_decision(db, checklist_id="CR-OLD", decision="fixed",
                               reviewer="code-reviewer", severity="high",
                               decided_at_iso="2020-01-01T00:00:00+00:00")
        _seed_review_decision(db, checklist_id="CR-NEW2", decision="fixed",
                               reviewer="code-reviewer", severity="high",
                               decided_at_iso=_now_iso())

        result = read_review_decision_matrix(db_path=db, since="2025-01-01")
        buckets = {(r["reviewer"], r["severity"], r["decision"]): r["count"] for r in result}
        assert buckets[("code-reviewer", "high", "fixed")] == 1, (
            "since 指定時は 2020 年の古い行が除外され新しい行のみ 1 件になるはず"
        )

    def test_fixed_unknown_bucket_matches_expected_count(self, tmp_path: Path):
        """Q1-4（DC-AM-001）: fixed×unknown バケットの合算が CLI 層 fixed_unknown
        導出の単一算出源として正しい件数を返す（severity 未記録の fixed 行が
        2 件なら count=2、severity 記録済み行は混ざらない）。"""
        from c3.db import read_review_decision_matrix  # noqa: PLC0415
        db = _make_c3_db(tmp_path)
        _seed_review_decision(db, checklist_id="CR-U1", decision="fixed",
                               reviewer="code-reviewer", severity=None,
                               decided_at_iso=_now_iso())
        _seed_review_decision(db, checklist_id="CR-U2", decision="fixed",
                               reviewer="security-reviewer", severity=None,
                               decided_at_iso=_now_iso())
        _seed_review_decision(db, checklist_id="CR-K1", decision="fixed",
                               reviewer="code-reviewer", severity="high",
                               decided_at_iso=_now_iso())

        result = read_review_decision_matrix(db_path=db)
        fixed_unknown_total = sum(
            r["count"] for r in result if r["decision"] == "fixed" and r["severity"] == "unknown"
        )
        assert fixed_unknown_total == 2

    def test_fixed_medium_plus_breakdown_derivable_from_matrix(self, tmp_path: Path):
        """Q1-5（DC-AM-001 round 3）: fixed×critical/high/medium 各バケットから
        headline の内訳・fixed_medium_plus 合計が導出可能な件数で返る
        （low は含まない）。"""
        from c3.db import read_review_decision_matrix  # noqa: PLC0415
        db = _make_c3_db(tmp_path)
        for i, sev in enumerate(["critical", "high", "high", "medium", "low"]):
            _seed_review_decision(
                db, checklist_id=f"SR-X-{i:03d}", decision="fixed",
                reviewer="security-reviewer", severity=sev, decided_at_iso=_now_iso(),
            )

        result = read_review_decision_matrix(db_path=db)
        fixed_by_severity = {
            r["severity"]: r["count"] for r in result if r["decision"] == "fixed"
        }
        assert fixed_by_severity.get("critical", 0) == 1
        assert fixed_by_severity.get("high", 0) == 2
        assert fixed_by_severity.get("medium", 0) == 1
        fixed_medium_plus = (
            fixed_by_severity.get("critical", 0)
            + fixed_by_severity.get("high", 0)
            + fixed_by_severity.get("medium", 0)
        )
        assert fixed_medium_plus == 4, "critical+high+medium の fixed 件数（low は含まない）"

    def test_empty_db_returns_empty_list(self, tmp_path: Path):
        """Q1-6: 空 DB（review_decisions 行なし）で [] を返し例外を出さない。"""
        from c3.db import read_review_decision_matrix  # noqa: PLC0415
        db = _make_c3_db(tmp_path)
        assert read_review_decision_matrix(db_path=db) == []

    def test_db_absent_returns_empty_list(self, tmp_path: Path):
        """Q1-7: DB 不在で [] を返し例外を出さない。"""
        from c3.db import read_review_decision_matrix  # noqa: PLC0415
        absent_db = tmp_path / "nonexistent.db"
        assert read_review_decision_matrix(db_path=absent_db) == []


class TestFetchPreventedFindings:
    """Q2 群: fetch_prevented_findings(db_path=None, limit=5, since=None) -> list[dict]。"""

    def test_only_fixed_critical_high_medium_included(self, tmp_path: Path):
        """Q2-1: decision='fixed' AND severity IN (critical,high,medium) のみ
        対象。accepted / low / unknown(NULL) は含まれない。"""
        from c3.db import fetch_prevented_findings  # noqa: PLC0415
        db = _make_c3_db(tmp_path)
        _seed_review_decision(db, checklist_id="CR-IN-1", decision="fixed",
                               reviewer="code-reviewer", severity="high",
                               decided_at_iso=_now_iso())
        _seed_review_decision(db, checklist_id="CR-OUT-1", decision="accepted",
                               reviewer="code-reviewer", severity="high",
                               decided_at_iso=_now_iso())
        _seed_review_decision(db, checklist_id="CR-OUT-2", decision="fixed",
                               reviewer="code-reviewer", severity="low",
                               decided_at_iso=_now_iso())
        _seed_review_decision(db, checklist_id="CR-OUT-3", decision="fixed",
                               reviewer="code-reviewer", severity=None,
                               decided_at_iso=_now_iso())

        result = fetch_prevented_findings(db_path=db)
        ids = {r["checklist_id"] for r in result}
        assert ids == {"CR-IN-1"}

    def test_ordered_by_decided_at_desc(self, tmp_path: Path):
        """Q2-2: decided_at DESC で返る（新しい判断が先頭）。"""
        from c3.db import fetch_prevented_findings  # noqa: PLC0415
        db = _make_c3_db(tmp_path)
        _seed_review_decision(db, checklist_id="CR-OLD-1", decision="fixed",
                               reviewer="code-reviewer", severity="high",
                               decided_at_iso="2026-01-01T00:00:00+00:00")
        _seed_review_decision(db, checklist_id="CR-NEW-1", decision="fixed",
                               reviewer="code-reviewer", severity="high",
                               decided_at_iso="2026-06-01T00:00:00+00:00")

        result = fetch_prevented_findings(db_path=db)
        assert [r["checklist_id"] for r in result] == ["CR-NEW-1", "CR-OLD-1"]

    def test_limit_truncates_but_matrix_keeps_full_count(self, tmp_path: Path):
        """Q2-3（DC-AM-001）: limit で examples は打ち切られるが、matrix の
        fixed×medium バケット件数は limit に張り付かず全件を保持する
        （fetch_prevented_findings は実例表示専用で件数集計には使わない）。"""
        from c3.db import fetch_prevented_findings, read_review_decision_matrix  # noqa: PLC0415
        db = _make_c3_db(tmp_path)
        for i in range(7):
            _seed_review_decision(
                db, checklist_id=f"CR-LIM-{i:03d}", decision="fixed",
                reviewer="code-reviewer", severity="medium",
                decided_at_iso=_iso_days_ago(i),
            )

        limited = fetch_prevented_findings(db_path=db, limit=5)
        assert len(limited) == 5, "limit=5 で examples は 5 件に打ち切られる"

        matrix = read_review_decision_matrix(db_path=db)
        medium_fixed = sum(
            r["count"] for r in matrix if r["decision"] == "fixed" and r["severity"] == "medium"
        )
        assert medium_fixed == 7, (
            "matrix の fixed×medium 件数は examples の limit に張り付かず 7 のまま"
        )

    def test_since_filter(self, tmp_path: Path):
        """Q2-4: since 指定時 decided_at < since の行は除外される。"""
        from c3.db import fetch_prevented_findings  # noqa: PLC0415
        db = _make_c3_db(tmp_path)
        _seed_review_decision(db, checklist_id="CR-OLD-2", decision="fixed",
                               reviewer="code-reviewer", severity="high",
                               decided_at_iso="2020-01-01T00:00:00+00:00")
        _seed_review_decision(db, checklist_id="CR-NEW-2", decision="fixed",
                               reviewer="code-reviewer", severity="high",
                               decided_at_iso=_now_iso())

        result = fetch_prevented_findings(db_path=db, since="2025-01-01")
        assert [r["checklist_id"] for r in result] == ["CR-NEW-2"]

    def test_severity_unknown_fixed_rows_excluded(self, tmp_path: Path):
        """Q2-5: severity=NULL(unknown) の fixed 行は examples に現れない。"""
        from c3.db import fetch_prevented_findings  # noqa: PLC0415
        db = _make_c3_db(tmp_path)
        _seed_review_decision(db, checklist_id="CR-UNK-1", decision="fixed",
                               reviewer="code-reviewer", severity=None,
                               decided_at_iso=_now_iso())

        assert fetch_prevented_findings(db_path=db) == []

    def test_empty_db_returns_empty_list(self, tmp_path: Path):
        """Q2-6: 空 DB で [] を返す。"""
        from c3.db import fetch_prevented_findings  # noqa: PLC0415
        db = _make_c3_db(tmp_path)
        assert fetch_prevented_findings(db_path=db) == []

    def test_db_absent_returns_empty_list(self, tmp_path: Path):
        """Q2-7: DB 不在で [] を返す。"""
        from c3.db import fetch_prevented_findings  # noqa: PLC0415
        absent_db = tmp_path / "nonexistent.db"
        assert fetch_prevented_findings(db_path=absent_db) == []


class TestMetricsTimeFormatPrecondition:
    """Q7 群（DC-AS-001）: 時刻比較は全行 UTC ISO8601（+00:00 秒精度）前提であり、
    YYYY-MM-DD プレフィックス >= 比較が全行で日付順=時系列順と一致することを
    固定する。agent_cost_runs の突き当ては recorded_at（ts 列は存在しない）
    ことも固定する。"""

    def test_decided_at_stored_as_utc_iso8601_with_offset(self, tmp_path: Path):
        """Q7-1: insert_review_decision の decided_at が UTC ISO8601（+00:00
        秒精度）で格納され、YYYY-MM-DD プレフィックスの since 比較が成立する。"""
        import sqlite3 as _sqlite3  # noqa: PLC0415
        db = _make_c3_db(tmp_path)
        _seed_review_decision(db, checklist_id="CR-TS-1", decision="fixed",
                               reviewer="code-reviewer", severity="high",
                               decided_at_iso=_now_iso())

        conn = _sqlite3.connect(str(db))
        try:
            row = conn.execute(
                "SELECT decided_at FROM review_decisions WHERE checklist_id='CR-TS-1'"
            ).fetchone()
        finally:
            conn.close()
        assert row is not None
        stored = row[0]
        assert stored.endswith("+00:00"), f"decided_at は UTC オフセット付きであるはず: {stored!r}"
        assert re.match(r"^\d{4}-\d{2}-\d{2}T", stored), (
            f"YYYY-MM-DD プレフィックス比較が成立するはず: {stored!r}"
        )

    def test_recorded_at_stored_as_utc_iso8601_with_offset_no_ts_column(self, tmp_path: Path):
        """Q7-3: insert_agent_cost_run の recorded_at が UTC ISO8601（+00:00
        秒精度）で格納される。agent_cost_runs には ts 列が存在しない
        （突き当ては recorded_at）。"""
        import sqlite3 as _sqlite3  # noqa: PLC0415
        db = _make_c3_db(tmp_path)
        insert_agent_cost_run(
            session_id="s1", agent_id="agent-1", agent_type="developer",
            description=None, model="claude-sonnet-4-6-20260101", attribution_skill=None,
            input_tokens=10, output_tokens=5, cache_read_tokens=0, cache_create_tokens=0,
            total_cost_usd=0.01, db_path=db,
        )

        conn = _sqlite3.connect(str(db))
        try:
            cols = [r[1] for r in conn.execute("PRAGMA table_info(agent_cost_runs)").fetchall()]
            row = conn.execute(
                "SELECT recorded_at FROM agent_cost_runs WHERE session_id='s1'"
            ).fetchone()
        finally:
            conn.close()
        assert "ts" not in cols, "agent_cost_runs に ts 列は存在しないはず（recorded_at のみ）"
        assert row is not None
        assert row[0].endswith("+00:00")


class TestMetricsHelpersEmptyDbSmoke:
    """Q8 群: metrics の read ヘルパーが空 DB / DB 不在で例外を出さず空値を
    返すことの結合スモーク（tier-routing 撤去後の 3 本）。"""

    def test_helpers_no_exception_on_empty_db(self, tmp_path: Path):
        """Q8-1: 空 DB（migration 適用済み・行なし）で例外を出さず空リストを返す。"""
        from c3.db import fetch_prevented_findings, read_review_decision_matrix  # noqa: PLC0415
        db = _make_c3_db(tmp_path)

        assert read_review_decision_matrix(db_path=db) == []
        assert fetch_prevented_findings(db_path=db) == []
        assert read_agent_cost_summary(db_path=db) == []

    def test_helpers_no_exception_on_absent_db(self, tmp_path: Path):
        """Q8-2: DB ファイル自体が不在でも例外を出さない。"""
        from c3.db import fetch_prevented_findings, read_review_decision_matrix  # noqa: PLC0415
        absent_db = tmp_path / "nonexistent.db"

        assert read_review_decision_matrix(db_path=absent_db) == []
        assert fetch_prevented_findings(db_path=absent_db) == []
        assert read_agent_cost_summary(db_path=absent_db) == []


# ---------------------------------------------------------------------------
# R 群: connect() API & apply_busy_timeout() public alias (ADR-9)
# ---------------------------------------------------------------------------


class TestConnectAPI:
    """R 群: c3.db.connect() context manager と apply_busy_timeout() public alias

    ADR-9 で追加された公開 API のテスト。
    """

    def test_connect_is_public_name(self):
        """R1: c3.db.connect が公開名として存在する。"""
        from c3 import db as c3_db  # noqa: PLC0415
        assert hasattr(c3_db, "connect"), "c3.db.connect が存在しません"
        assert callable(c3_db.connect), "c3.db.connect は callable ではありません"

    def test_connect_is_context_manager(self, tmp_path):
        """R2: c3.db.connect が context manager として使える。"""
        from c3.db import connect  # noqa: PLC0415
        db_path = tmp_path / "test.db"

        with connect(db_path=str(db_path)) as conn:
            assert conn is not None
            result = conn.execute("SELECT 1").fetchall()
            assert result == [(1,)]

        with pytest.raises(Exception):
            conn.execute("SELECT 1")

    def test_connect_closes_on_normal_exit(self, tmp_path):
        """R3-1: 正常終了時に close が呼ばれる。"""
        from c3.db import connect  # noqa: PLC0415
        db_path = tmp_path / "test.db"

        with connect(db_path=str(db_path)) as conn:
            pass

        with pytest.raises(Exception):
            conn.execute("SELECT 1")

    def test_connect_closes_on_exception_in_with_block(self, tmp_path):
        """R3-2: with ブロック内で例外が送出された場合も close が呼ばれる。"""
        from c3.db import connect  # noqa: PLC0415
        db_path = tmp_path / "test.db"

        conn = None
        try:
            with connect(db_path=str(db_path)) as c:
                conn = c
                raise ValueError("test error")
        except ValueError:
            pass

        assert conn is not None
        with pytest.raises(Exception):
            conn.execute("SELECT 1")

    def test_connect_closes_on_pragma_failure(self, tmp_path, monkeypatch):
        """R3-3: PRAGMA 適用中に失敗した場合も close が呼ばれる。

        【E 周回 2 CR-NEW §4-b 是正・2026-08-05】修正前は `busy_timeout` PRAGMA しか
        実行されなかった。`PRAGMA busy_timeout` は SQLite ファイルヘッダを読まないため、
        非 SQLite ファイルに対しても例外を出さず素通りする（親 Claude 実測:
        `PRAGMA busy_timeout on 非SQLite -> 例外なし`）。そのため `with` ブロックは
        正常終了し、修正前のテストは **PRAGMA 失敗経路を一度も通っていなかった**
        （`if conn is not None:` の中の `pytest.raises` は「ファイルが SQLite でない」
        という別の理由で `conn.execute("SELECT 1")` が失敗しているだけで、
        close を検証できていなかった）。

        また `with connect(...) as c:` の `c` は、PRAGMA 失敗が `yield` より前に
        起きた場合はそもそも束縛されない（generator が `__enter__` 中に例外を
        送出するため、with 文の本体には入らない）。したがって旧実装の
        `conn = c` を with ブロック内に置くパターンでは、真の失敗経路を通っても
        `conn` を観測できない。本修正では `sqlite3.connect` を monkeypatch で
        ラップし、生成された接続オブジェクトを `c` の束縛に依存せず直接捕捉する。

        `wal=True` を併用して `PRAGMA journal_mode=WAL` の適用を強制し、
        実際に `sqlite3.DatabaseError` が送出される経路を通したうえで、
        捕捉した接続が close されていることを条件なしで直接観測する。
        """
        from c3.db import connect  # noqa: PLC0415
        import sqlite3 as sqlite3_module  # noqa: PLC0415

        bad_db = tmp_path / "not_sqlite.db"
        bad_db.write_text("this is not a sqlite database")

        real_sqlite3_connect = sqlite3_module.connect
        captured = []

        def _capture_and_connect(*args, **kwargs):
            c = real_sqlite3_connect(*args, **kwargs)
            captured.append(c)
            return c

        monkeypatch.setattr(sqlite3_module, "connect", _capture_and_connect)

        raised = None
        try:
            with connect(db_path=str(bad_db), wal=True):
                pass
        except sqlite3_module.DatabaseError as e:
            raised = e

        assert raised is not None, (
            "PRAGMA journal_mode=WAL で sqlite3.DatabaseError が発生しませんでした。"
            "wal=True 無しでは busy_timeout PRAGMA だけが実行され、非 SQLite ファイルでも"
            "例外なく素通りしていた（修正前の状態の再現になっています）。"
        )
        assert len(captured) == 1, (
            f"sqlite3.connect の捕捉回数が想定外です（実測: {len(captured)}）"
        )
        # close されたことを条件なしで直接観測する（if conn is not None: の廃止）。
        with pytest.raises(Exception):
            captured[0].execute("SELECT 1")

    def test_connect_applies_pragma_in_order(self, tmp_path):
        """R4: PRAGMA 適用順序が busy_timeout → WAL → row_factory。"""
        from c3.db import connect  # noqa: PLC0415
        db_path = tmp_path / "test.db"

        with connect(db_path=str(db_path), wal=True, busy_timeout_ms=3000) as conn:
            result = conn.execute("PRAGMA busy_timeout").fetchone()
            assert result[0] == 3000

            wal_mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
            assert wal_mode.upper() == "WAL"

    def test_connect_casts_busy_timeout_to_int(self, tmp_path):
        """R5: busy_timeout_ms に非整数を渡しても int() キャストが効く。"""
        from c3.db import connect  # noqa: PLC0415
        db_path = tmp_path / "test.db"

        with connect(db_path=str(db_path), busy_timeout_ms="5000") as conn:
            result = conn.execute("PRAGMA busy_timeout").fetchone()
            assert result[0] == 5000

    def test_apply_busy_timeout_is_public_alias(self):
        """R6: c3.db.apply_busy_timeout が公開名として存在し、
        c3.db._apply_busy_timeout と同一オブジェクトであること。
        """
        from c3 import db as c3_db  # noqa: PLC0415

        assert hasattr(c3_db, "apply_busy_timeout"), (
            "c3.db.apply_busy_timeout が存在しません"
        )
        assert hasattr(c3_db, "_apply_busy_timeout"), (
            "c3.db._apply_busy_timeout が存在しません"
        )

        assert c3_db.apply_busy_timeout is c3_db._apply_busy_timeout, (
            "public apply_busy_timeout と private _apply_busy_timeout が別物です"
        )

    def test_existing_j2_8_regression(self, tmp_path, monkeypatch):
        """R7: 既存テスト J2-8（read ヘルパーが busy_timeout を適用する）。tier 撤去で呼び出しを read_agent_cost_summary に差し替え。"""
        import c3.db as c3_db  # noqa: PLC0415
        db = _make_c3_db_v003(tmp_path)

        timeout_called = []
        original = c3_db._apply_busy_timeout

        def recording_apply_busy_timeout(conn):
            timeout_called.append(True)
            original(conn)

        monkeypatch.setattr(c3_db, "_apply_busy_timeout", recording_apply_busy_timeout)

        read_agent_cost_summary(db_path=db)
        assert timeout_called, "_apply_busy_timeout が呼ばれるべき"
