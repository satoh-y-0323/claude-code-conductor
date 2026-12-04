"""Tests for src/c3/cli_metrics.py (`c3 metrics` 効果の総括メトリクス CLI)。

観点:
- `--json` トップレベルスキーマ（generated_at/since/examples/
  prevented_detection/agent_cost）と section 別 data_available。
- headline（fixed_medium_plus・critical/high/medium 内訳・fixed_unknown）は
  `read_review_decision_matrix` から CLI 層で導出される単一算出源であり、
  `--examples` 上限を超える fixed 行があっても過小計上されないこと。
- 人間向け出力: ヘッドライン文字列・「収集中」表示。
- DB 不在 → stderr + exit 1 / 不正 `--since` 書式 → DB アクセス前に
  stderr + exit 1 / `--examples` の正の整数検証（0・負値の境界）。
- `--since` / `--examples` の反映。
- DB 由来文字列の人間向け出力でのサニタイズと、--json では値を保ち端末に生の制御文字を出さないこと
  （`\\uXXXX` で表す）、DB 例外時の stderr 型名のみ出力。

tier-routing 撤去に伴い、差し戻し・手戻りセクションと `--months` は無くなった
（Agent 別コストのテストは tests/test_cli_metrics_agent_cost.py）。
"""

from __future__ import annotations

import argparse
import sqlite3
from datetime import datetime
from pathlib import Path

import pytest

from c3 import cli_metrics
from c3 import db as c3_db


WORKTREE_ROOT = Path(__file__).parents[1]


# ---------------------------------------------------------------------------
# seed ヘルパー（tests/test_db.py の Q 群パターンを踏襲）
# ---------------------------------------------------------------------------


def _create_c3_db(db_path: Path) -> None:
    from c3.migrate import apply_pending_migrations  # noqa: PLC0415
    apply_pending_migrations(db_path)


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
    """review_decisions に任意の decided_at（ISO8601 文字列）で 1 行 INSERT した。"""
    c3_db.insert_review_decision(
        checklist_id=checklist_id,
        finding_text=finding_text,
        decision=decision,
        reviewer=reviewer,
        severity=severity,
        decided_at=datetime.fromisoformat(decided_at_iso),
        db_path=db,
    )


def _seed_cost_run_at(
    db: Path,
    *,
    session_id: str,
    agent_id: str,
    agent_type: str = "developer",
    model: str = "claude-sonnet-4-6-20260101",
    total_cost_usd: float,
    recorded_at_iso: str,
    input_tokens: int = 100,
    output_tokens: int = 50,
) -> None:
    """agent_cost_runs に任意の recorded_at（ISO8601 文字列）で直接 INSERT した。"""
    conn = sqlite3.connect(str(db))
    try:
        conn.execute(
            "INSERT INTO agent_cost_runs "
            "(session_id, agent_id, agent_type, description, model, "
            " attribution_skill, input_tokens, output_tokens, "
            " cache_read_tokens, cache_create_tokens, total_cost_usd, recorded_at) "
            "VALUES (?, ?, ?, NULL, ?, NULL, ?, ?, 0, 0, ?, ?)",
            (
                session_id, agent_id, agent_type, model,
                input_tokens, output_tokens, total_cost_usd, recorded_at_iso,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def _make_args(**overrides) -> argparse.Namespace:
    defaults = dict(
        as_json=False,
        since=None,
        examples=5,
    )
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


def _run(
    args: argparse.Namespace, db_path: Path, monkeypatch: pytest.MonkeyPatch
) -> int:
    monkeypatch.setattr(c3_db, "locate_c3_db", lambda start=None: db_path)
    return cli_metrics.handle_metrics(args)


def _seed_review_decision_raw(
    db: Path,
    *,
    checklist_id: str,
    decision: str,
    severity: str | None,
    decided_at: str,
    reviewer: str = "code-reviewer",
    finding_text: str = "finding text",
) -> None:
    """review_decisions に ``insert_review_decision`` の検証・整形を経由せず
    任意の生文字列（制御文字を含む checklist_id/decided_at や、
    ``fetch_prevented_findings``/``read_review_decision_matrix`` の
    フィルタ判定に使わない decision/severity）で直接 INSERT した。

    ``insert_review_decision`` は ``decided_at`` に ``datetime`` しか受け付けない
    ため、制御文字を含む生文字列をシードするには本ヘルパーで直接 INSERT する
    必要がある（item6 の制御文字混入シード専用）。
    """
    conn = sqlite3.connect(str(db))
    try:
        conn.execute(
            "INSERT INTO review_decisions "
            "(checklist_id, finding_text, decision, reason, "
            " context_summary, decided_at, reviewer, severity) "
            "VALUES (?, ?, ?, NULL, NULL, ?, ?, ?)",
            (checklist_id, finding_text, decision, decided_at, reviewer, severity),
        )
        conn.commit()
    finally:
        conn.close()


def _never_call_locate_c3_db(monkeypatch: pytest.MonkeyPatch) -> dict:
    """locate_c3_db が呼ばれたら記録する spy を仕込み、呼び出し検出用 dict を返す。

    入力検証（--since 書式・--examples 正の整数（1 以上））が DB アクセス前に
    行われることを固定するため、DB 探索そのものが発生しないことを確認する。
    """
    called = {"value": False}

    def _spy(start=None):
        called["value"] = True
        return None

    monkeypatch.setattr(c3_db, "locate_c3_db", _spy)
    return called


# ---------------------------------------------------------------------------
# DB 不在
# ---------------------------------------------------------------------------


class TestDbMissing:

    def test_db_missing_returns_exit1_with_stderr(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        """DB 不在時は exit 1 + stderr エラーメッセージを返す。"""
        nonexistent = tmp_path / "nonexistent.db"
        monkeypatch.setattr(c3_db, "locate_c3_db", lambda start=None: nonexistent)

        rc = cli_metrics.handle_metrics(_make_args())

        assert rc == 1
        err = capsys.readouterr().err
        assert "DB が見つかりません" in err

    def test_db_missing_json_mode_also_errors(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        nonexistent = tmp_path / "nonexistent.db"
        monkeypatch.setattr(c3_db, "locate_c3_db", lambda start=None: nonexistent)

        rc = cli_metrics.handle_metrics(_make_args(as_json=True))

        assert rc == 1


# ---------------------------------------------------------------------------
# 入力検証（DB アクセス前に exit 1）
# ---------------------------------------------------------------------------


class TestInputValidationBeforeDbAccess:

    def test_invalid_since_format_returns_exit1_before_db_access(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture,
    ) -> None:
        """不正な --since 書式は DB アクセス前に stderr + exit 1 で弾かれる。"""
        called = _never_call_locate_c3_db(monkeypatch)

        rc = cli_metrics.handle_metrics(_make_args(since="not-a-date"))

        assert rc == 1
        assert capsys.readouterr().err
        assert called["value"] is False, "--since 検証前に DB へアクセスしている"

    def test_invalid_since_wrong_separator_returns_exit1(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture,
    ) -> None:
        called = _never_call_locate_c3_db(monkeypatch)

        rc = cli_metrics.handle_metrics(_make_args(since="2026/07/07"))

        assert rc == 1
        assert called["value"] is False

    @pytest.mark.parametrize("examples", [0, -1])
    def test_examples_non_positive_returns_exit1_before_db_access(
        self, examples: int, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        """--examples 0 / 負値は DB アクセス前に stderr + exit 1。"""
        called = _never_call_locate_c3_db(monkeypatch)

        rc = cli_metrics.handle_metrics(_make_args(examples=examples))

        assert rc == 1
        assert capsys.readouterr().err
        assert called["value"] is False

    def test_default_examples_are_accepted(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        """既定値（examples=5）は正常に受理される（回帰防止）。"""
        db = tmp_path / "c3.db"
        _create_c3_db(db)

        rc = _run(_make_args(), db, monkeypatch)

        assert rc == 0

    def test_valid_since_format_is_accepted(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        db = tmp_path / "c3.db"
        _create_c3_db(db)

        rc = _run(_make_args(since="2026-01-01"), db, monkeypatch)

        assert rc == 0


# ---------------------------------------------------------------------------
# --json トップレベルスキーマ（section 別 data_available）
# ---------------------------------------------------------------------------


class TestJsonTopLevelSchema:

    def test_top_level_keys_present(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        db = tmp_path / "c3.db"
        _create_c3_db(db)

        rc = _run(_make_args(as_json=True), db, monkeypatch)

        assert rc == 0
        data = _load_json(capsys)
        for key in (
            "generated_at", "since", "examples",
            "prevented_detection", "agent_cost",
        ):
            assert key in data, f"トップレベルキー {key!r} が --json 出力に無い"
        for gone in ("months", "rework", "rework_cost"):
            assert gone not in data, f"撤去済みキー {gone!r} が --json 出力に残っている"

    def test_data_available_is_separated_per_section_not_top_level(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        """data_available はトップレベル単一フラグでなく各 section dict 内に
        分離されている（DC-GP-003）。"""
        db = tmp_path / "c3.db"
        _create_c3_db(db)

        rc = _run(_make_args(as_json=True), db, monkeypatch)

        assert rc == 0
        data = _load_json(capsys)
        assert "data_available" not in data
        assert "data_available" in data["prevented_detection"]
        assert "data_available" in data["agent_cost"]

    def test_empty_db_all_sections_data_unavailable(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        db = tmp_path / "c3.db"
        _create_c3_db(db)

        rc = _run(_make_args(as_json=True), db, monkeypatch)

        assert rc == 0
        data = _load_json(capsys)
        assert data["prevented_detection"]["data_available"] is False
        assert data["agent_cost"]["data_available"] is False


def _load_json(capsys: pytest.CaptureFixture) -> dict:
    import json as _json
    return _json.loads(capsys.readouterr().out)


# ---------------------------------------------------------------------------
# headline（matrix 単一算出源・examples 上限非張り付き境界）
# ---------------------------------------------------------------------------


class TestHeadlineMatrixDerivation:

    def test_headline_counts_match_matrix_fixed_severity_buckets(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        """headline の fixed_medium_plus・critical/high/medium 内訳・
        fixed_unknown は matrix の fixed×severity バケットと一致する
        （single source of truth・DC-AM-001）。"""
        db = tmp_path / "c3.db"
        _create_c3_db(db)
        _seed_review_decision(
            db, checklist_id="CR-H-001", decision="fixed", reviewer="security-reviewer",
            severity="critical", decided_at_iso="2026-06-01T00:00:00+00:00",
        )
        _seed_review_decision(
            db, checklist_id="CR-H-002", decision="fixed", reviewer="code-reviewer",
            severity="high", decided_at_iso="2026-06-02T00:00:00+00:00",
        )
        _seed_review_decision(
            db, checklist_id="CR-H-003", decision="fixed", reviewer="code-reviewer",
            severity="medium", decided_at_iso="2026-06-03T00:00:00+00:00",
        )
        _seed_review_decision(
            db, checklist_id="CR-H-004", decision="fixed", reviewer="code-reviewer",
            severity=None, decided_at_iso="2026-06-04T00:00:00+00:00",
        )
        _seed_review_decision(
            db, checklist_id="SR-H-001", decision="accepted", reviewer="security-reviewer",
            severity="low", decided_at_iso="2026-06-05T00:00:00+00:00",
        )

        rc = _run(_make_args(as_json=True), db, monkeypatch)

        assert rc == 0
        data = _load_json(capsys)
        headline = data["prevented_detection"]["headline"]
        assert headline["critical"] == 1
        assert headline["high"] == 1
        assert headline["medium"] == 1
        assert headline["fixed_medium_plus"] == 3
        assert headline["fixed_unknown"] == 1

        matrix = data["prevented_detection"]["matrix"]
        fixed_by_severity: dict[str, int] = {}
        for row in matrix:
            if row["decision"] == "fixed":
                fixed_by_severity[row["severity"]] = (
                    fixed_by_severity.get(row["severity"], 0) + row["count"]
                )
        assert fixed_by_severity.get("critical", 0) == headline["critical"]
        assert fixed_by_severity.get("high", 0) == headline["high"]
        assert fixed_by_severity.get("medium", 0) == headline["medium"]
        assert fixed_by_severity.get("unknown", 0) == headline["fixed_unknown"]

    def test_fixed_medium_plus_not_undercounted_when_exceeding_examples_limit(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        """fixed かつ Medium 以上の行を --examples 既定上限（5）より多く（7 件）
        シードしても、fixed_medium_plus は 7 を返し examples 件数（5）に
        張り付いて過小計上されない（DC-AM-001 round 3 の境界）。"""
        db = tmp_path / "c3.db"
        _create_c3_db(db)
        for i in range(7):
            _seed_review_decision(
                db, checklist_id=f"CR-B-{i:03d}", decision="fixed",
                reviewer="code-reviewer", severity="high",
                decided_at_iso=f"2026-06-{i + 1:02d}T00:00:00+00:00",
            )

        rc = _run(_make_args(as_json=True), db, monkeypatch)

        assert rc == 0
        data = _load_json(capsys)
        headline = data["prevented_detection"]["headline"]
        assert headline["fixed_medium_plus"] == 7, (
            "fixed_medium_plus が --examples 上限に張り付いて過小計上されている"
        )
        assert len(data["prevented_detection"]["examples"]) <= 5

    def test_headline_string_shown_in_human_output(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        """人間向け出力にヘッドライン件数（N・critical/high/medium 内訳・
        unknown 併記）が表示される。"""
        db = tmp_path / "c3.db"
        _create_c3_db(db)
        _seed_review_decision(
            db, checklist_id="CR-HS-001", decision="fixed", reviewer="security-reviewer",
            severity="critical", decided_at_iso="2026-06-01T00:00:00+00:00",
        )
        _seed_review_decision(
            db, checklist_id="CR-HS-002", decision="fixed", reviewer="code-reviewer",
            severity=None, decided_at_iso="2026-06-02T00:00:00+00:00",
        )

        rc = _run(_make_args(), db, monkeypatch)

        assert rc == 0
        out = capsys.readouterr().out
        assert "1" in out
        assert "unknown" in out or "未記録" in out


# ---------------------------------------------------------------------------
# role_distribution の 3 分類振り分け
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# section 別「収集中」抑止（DC-GP-003）
# ---------------------------------------------------------------------------


class TestSectionSeparatedCollectingDisplay:

    def test_all_empty_shows_collecting_message_exit0(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        db = tmp_path / "c3.db"
        _create_c3_db(db)

        rc = _run(_make_args(), db, monkeypatch)

        assert rc == 0
        out = capsys.readouterr().out
        assert "収集中" in out

    def test_prevented_detection_only_empty_json_data_available_separated(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        """prevented_detection のみ空で agent_cost にデータがある場合、
        `data_available` が section 別に true/false 混在で正しく分離される
        （DC-GP-003）。"""
        db = tmp_path / "c3.db"
        _create_c3_db(db)
        _seed_cost_run_at(
            db, session_id="sess-sep-1", agent_id="agent-sep-1",
            total_cost_usd=1.0, recorded_at_iso="2026-06-01T00:00:00+00:00",
        )

        data_json = _run_json(db, monkeypatch)

        assert data_json["prevented_detection"]["data_available"] is False
        assert data_json["agent_cost"]["data_available"] is True

    def test_prevented_detection_only_empty_human_output_exit0_and_shows_collecting(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        """[1] は「収集中」表示・Agent 別コストは独立に表示され exit 0 となる（DC-GP-003）。"""
        db = tmp_path / "c3.db"
        _create_c3_db(db)
        _seed_cost_run_at(
            db, session_id="sess-sep-2", agent_id="agent-sep-2",
            total_cost_usd=1.0, recorded_at_iso="2026-06-01T00:00:00+00:00",
        )

        rc = _run(_make_args(), db, monkeypatch)

        assert rc == 0
        out = capsys.readouterr().out
        assert "収集中" in out
        assert "developer" in out


def _run_json(db: Path, monkeypatch: pytest.MonkeyPatch) -> dict:
    """--json モードで再実行して parsed dict を返す（capsys は呼び出し側で
    別途 readouterr する必要があるため、本ヘルパー内で独立に capsys を
    使わずファイル記述子キャプチャに依存しない形で完結させる）。"""
    import io
    import contextlib
    import json as _json

    monkeypatch.setattr(c3_db, "locate_c3_db", lambda start=None: db)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = cli_metrics.handle_metrics(_make_args(as_json=True))
    assert rc == 0
    return _json.loads(buf.getvalue())


# ---------------------------------------------------------------------------
# --since / --examples の反映
# ---------------------------------------------------------------------------


class TestFlagReflection:

    def test_json_echoes_since_examples_values(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        db = tmp_path / "c3.db"
        _create_c3_db(db)

        rc = _run(
            _make_args(as_json=True, since="2026-05-01", examples=3),
            db, monkeypatch,
        )

        assert rc == 0
        data = _load_json(capsys)
        assert data["since"] == "2026-05-01"
        assert data["examples"] == 3

    def test_since_filters_out_rows_before_the_boundary(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        db = tmp_path / "c3.db"
        _create_c3_db(db)
        _seed_review_decision(
            db, checklist_id="CR-SNC-OLD", decision="fixed", reviewer="code-reviewer",
            severity="high", decided_at_iso="2026-01-01T00:00:00+00:00",
        )
        _seed_review_decision(
            db, checklist_id="CR-SNC-NEW", decision="fixed", reviewer="code-reviewer",
            severity="high", decided_at_iso="2026-06-01T00:00:00+00:00",
        )

        rc = _run(_make_args(as_json=True, since="2026-05-01"), db, monkeypatch)

        assert rc == 0
        data = _load_json(capsys)
        assert data["prevented_detection"]["headline"]["fixed_medium_plus"] == 1

    def test_examples_limits_example_list_length(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        db = tmp_path / "c3.db"
        _create_c3_db(db)
        for i in range(4):
            _seed_review_decision(
                db, checklist_id=f"CR-EX-{i:03d}", decision="fixed",
                reviewer="code-reviewer", severity="high",
                decided_at_iso=f"2026-06-{i + 1:02d}T00:00:00+00:00",
            )

        rc = _run(_make_args(as_json=True, examples=2), db, monkeypatch)

        assert rc == 0
        data = _load_json(capsys)
        assert len(data["prevented_detection"]["examples"]) == 2

# ---------------------------------------------------------------------------
# trend の JSON/人間向けゼロ埋め暦月集合一致（DC-AM-002）
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# [item1 SR-R-001] DB アクセス例外時の stderr は型名のみ（生メッセージ非露出）
# security-review-report-20260707-015605.md 指摘1・plan-report-20260707-020503.md
# fc1-tester。impl 前は Red（現状 handle_metrics は f"{exc}" を stderr に出力し
# 例外メッセージ本文がそのまま露出していた）。
# ---------------------------------------------------------------------------


class TestExceptionMessageSanitization:

    def test_db_access_error_stderr_omits_exception_message_body(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        """[item1] `_collect_snapshot` が例外を送出した際、stderr に例外
        メッセージ本文（DB 内部のテーブル名・列名等）が含まれず
        `type(exc).__name__` のみが出力されることを固定した。"""
        db = tmp_path / "c3.db"
        _create_c3_db(db)
        monkeypatch.setattr(c3_db, "locate_c3_db", lambda start=None: db)

        sensitive_message = "no such column: secret_internal_column_xyz"

        def _raise_operational_error(*args, **kwargs):
            raise sqlite3.OperationalError(sensitive_message)

        monkeypatch.setattr(
            c3_db, "read_review_decision_matrix", _raise_operational_error,
        )

        rc = cli_metrics.handle_metrics(_make_args())

        assert rc == 1
        err = capsys.readouterr().err
        assert sensitive_message not in err, "例外メッセージ本文が stderr に露出している"
        assert "OperationalError" in err, "例外の型名が stderr に出力されていない"


# ---------------------------------------------------------------------------
# [item2 SR-INJ-003] --json 経路: 値は DB の値のまま保ち、端末に出る JSON の
# 文字列に生の制御文字を出さない（ユーザー裁定 2026-12-05・ADR-4 改訂）。
# 旧期待（値から制御文字を除く）は、データを書き換えると機械が読む値が DB とずれるため改めた。
# ---------------------------------------------------------------------------


class TestJsonOutputSanitization:

    def test_json_finding_text_keeps_db_value_and_has_no_raw_controls(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        """[item2] `finding_text` に混入した ANSI エスケープ/制御文字は、`json.loads` した値が
        DB の値と一致し（ESC・BEL を含む）、端末に出る JSON の文字列そのものには生の ESC・BEL が
        無い（`\\u001b` 等で表される）。JSON 構造（キー・ネスト）は維持される。"""
        db = tmp_path / "c3.db"
        _create_c3_db(db)
        malicious = "before\x1b[31mafter\x07tail"
        _seed_review_decision(
            db, checklist_id="CR-INJ-001", decision="fixed", reviewer="code-reviewer",
            severity="high", decided_at_iso="2026-06-01T00:00:00+00:00",
            finding_text=malicious,
        )

        rc = _run(_make_args(as_json=True), db, monkeypatch)

        assert rc == 0
        import json as _json
        out = capsys.readouterr().out
        assert "\x1b" not in out, "端末に出る JSON に生の ESC がある"
        assert "\x07" not in out, "端末に出る JSON に生の BEL がある"
        assert "\\u001b" in out and "\\u0007" in out, "ESC・BEL が \\uXXXX で表されていない"
        data = _json.loads(out)
        examples = data["prevented_detection"]["examples"]
        assert len(examples) == 1
        assert examples[0]["finding_text"] == malicious, "値が DB の値と一致しない（書き換えられている）"
        # JSON 構造（キー・ネスト・checklist_id 値）は維持される
        assert examples[0]["checklist_id"] == "CR-INJ-001"
        for key in ("generated_at", "since", "examples", "prevented_detection", "agent_cost"):
            assert key in data


# ---------------------------------------------------------------------------
# [item6 SR-INJ-003] 人間向け出力の DB 由来全フィールドのサニタイズ
# impl 前は Red だった（当時 _render_human は reviewer/finding_text のみサニタイズし
# severity/decision/checklist_id/decided_at は未適用だった）。
# ---------------------------------------------------------------------------


class TestHumanOutputFieldSanitization:

    def test_matrix_severity_and_decision_control_chars_stripped(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        """[item6] matrix 行の `severity`/`decision` に混入した制御文字が
        人間向け出力から除去されることを固定した。"""
        db = tmp_path / "c3.db"
        _create_c3_db(db)
        _seed_review_decision_raw(
            db, checklist_id="CR-INJ-010", decision="fixed\x1b[2J",
            severity="high\x07", decided_at="2026-06-01T00:00:00+00:00",
        )

        rc = _run(_make_args(), db, monkeypatch)

        assert rc == 0
        out = capsys.readouterr().out
        assert "\x1b" not in out, "matrix の decision に含まれる ANSI エスケープが出力に残っている"
        assert "\x07" not in out, "matrix の severity に含まれる制御文字が出力に残っている"

    def test_examples_checklist_id_and_decided_at_control_chars_stripped(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        """[item6] 実例行の `checklist_id`/`decided_at` に混入した制御文字が
        人間向け出力から除去されることを固定した。"""
        db = tmp_path / "c3.db"
        _create_c3_db(db)
        _seed_review_decision_raw(
            db, checklist_id="CR-INJ-011\x1b[2K", decision="fixed",
            severity="high", decided_at="2026-06-01T00:00:00\x07+00:00",
        )

        rc = _run(_make_args(), db, monkeypatch)

        assert rc == 0
        out = capsys.readouterr().out
        assert "\x1b" not in out, "checklist_id に含まれる ANSI エスケープが出力に残っている"
        assert "\x07" not in out, "decided_at に含まれる制御文字が出力に残っている"


# ---------------------------------------------------------------------------
# [SR新規2 SR-NEW] sanitize_terminal_text の U+2028/U+2029 除去単体テスト
# security-review-report-20260707-022656.md 新規2・plan-report-20260707-023441.md
# fd1-tester。impl 前は Red だった（当時 _DISALLOWED_CONTROL_RE は ASCII C0/DEL
# のみを対象とし U+2028 LINE SEPARATOR / U+2029 PARAGRAPH SEPARATOR を除去
# しなかった）。
# ---------------------------------------------------------------------------


class TestSanitizeTerminalTextUnicodeLineSeparators:

    def test_sanitize_terminal_text_strips_u2028_and_u2029(self) -> None:
        """[SR新規2] `sanitize_terminal_text` が U+2028 (LINE SEPARATOR) /
        U+2029 (PARAGRAPH SEPARATOR) を除去することを固定した。"""
        from c3._terminal import sanitize_terminal_text  # noqa: PLC0415

        s = "before middle after"
        result = sanitize_terminal_text(s)
        assert " " not in result, "U+2028 が sanitize_terminal_text の出力に残っている"
        assert " " not in result, "U+2029 が sanitize_terminal_text の出力に残っている"
        assert "before" in result
        assert "middle" in result
        assert "after" in result


# ---------------------------------------------------------------------------
# [SR新規2 SR-NEW] c3 metrics 出力（--json / 人間向け）における U+2028 除去
# security-review-report-20260707-022656.md 新規2・plan-report-20260707-023441.md
# fd1-tester。impl 前は Red だった（当時 _DISALLOWED_CONTROL_RE が U+2028 を
# 除去対象に含まず、finding_text 経由で metrics 出力に露出していた）。
# ---------------------------------------------------------------------------


class TestUnicodeLineSeparatorSanitization:

    def test_json_finding_text_u2028_kept_as_value_and_escaped(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        """[SR新規2] `finding_text` に混入した U+2028 (LINE SEPARATOR) は、`--json` 出力の
        `json.loads` した値が DB の値と一致し、端末に出る JSON の文字列そのものには生の U+2028 が
        無い（`\\u2028` で表される）。JSON 構造（キー・ネスト）は維持される。
        （ユーザー裁定 2026-12-05・ADR-4 改訂: データは書き換えず、出口で無害化する）"""
        db = tmp_path / "c3.db"
        _create_c3_db(db)
        malicious = "before\u2028after"
        _seed_review_decision(
            db, checklist_id="CR-INJ-020", decision="fixed", reviewer="code-reviewer",
            severity="high", decided_at_iso="2026-06-01T00:00:00+00:00",
            finding_text=malicious,
        )

        rc = _run(_make_args(as_json=True), db, monkeypatch)

        assert rc == 0
        import json as _json
        out = capsys.readouterr().out
        assert "\u2028" not in out, "U+2028 が端末に出る JSON に生で残っている"
        assert "\\u2028" in out, "U+2028 が \\uXXXX で表されていない"
        data = _json.loads(out)
        examples = data["prevented_detection"]["examples"]
        assert len(examples) == 1
        assert examples[0]["finding_text"] == malicious, "値が DB の値と一致しない（書き換えられている）"
        assert examples[0]["checklist_id"] == "CR-INJ-020"
        for key in ("generated_at", "since", "examples", "prevented_detection", "agent_cost"):
            assert key in data

    def test_human_finding_text_u2028_stripped(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture,
    ) -> None:
        """[SR新規2] `finding_text` に混入した U+2028 (LINE SEPARATOR) が
        人間向け出力から除去されることを固定した。"""
        db = tmp_path / "c3.db"
        _create_c3_db(db)
        malicious = "before after"
        _seed_review_decision(
            db, checklist_id="CR-INJ-021", decision="fixed", reviewer="code-reviewer",
            severity="high", decided_at_iso="2026-06-02T00:00:00+00:00",
            finding_text=malicious,
        )

        rc = _run(_make_args(), db, monkeypatch)

        assert rc == 0
        out = capsys.readouterr().out
        assert " " not in out, "U+2028 が人間向け出力に残っている"
