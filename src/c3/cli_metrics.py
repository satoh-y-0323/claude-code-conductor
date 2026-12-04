"""``c3 metrics`` - 効果の総括メトリクス CLI。

事前検出実績（レビュー指摘の fixed/accepted 判断記録）と Agent 別コストを
read-only で集計して表示する。

主な機能:
- ``c3 metrics``: 2 セクション構成の人間向け出力（[1] 事前検出実績 / Agent 別コスト）
- ``c3 metrics --json``: 機械可読 JSON 出力
- ``c3 metrics --since YYYY-MM-DD``: 全セクション共通の下限日付フィルタ
- ``c3 metrics --examples N``: 事前検出実例の表示件数上限（既定 5）

設計判断:
- headline の全カウント（fixed_medium_plus・critical/high/medium 内訳・
  fixed_unknown）は ``db.read_review_decision_matrix`` の fixed×severity
  バケットから本モジュールで導出する単一算出源とし、``db.fetch_prevented_findings``
  （実例専用・LIMIT あり）の行数は件数集計に使わない。
- ``data_available`` は section（prevented_detection / agent_cost）別に持つ。
  データが無いときは exit 0 とする（``--since`` 無しは「収集中」、``--since`` 有りは
  その日付以降の記録が無い旨を表示する）。
- 入力検証（``--since`` 書式 / ``--examples`` の正の整数）は DB アクセス前に
  stderr + exit 1 とする。
- DB の例外（``read_agent_cost_summary`` はテーブル不在以外を握らず伝える）は
  「DB アクセスエラー」として型名のみ stderr に出し exit 1 とする。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from typing import Any

from c3 import db as c3_db
from c3._terminal import sanitize_terminal_line


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "metrics",
        help="P4 効果の総括メトリクス（c3 metrics）",
    )
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="JSON 形式で出力",
    )
    parser.add_argument(
        "--since",
        default=None,
        help="YYYY-MM-DD 以降の記録のみ集計（全セクション共通フィルタ）",
    )
    parser.add_argument(
        "--examples",
        type=int,
        default=5,
        help="事前検出実例の表示件数上限（デフォルト 5）",
    )
    parser.set_defaults(handler=handle_metrics)


def handle_metrics(args: argparse.Namespace) -> int:
    since = getattr(args, "since", None)
    if since is not None:
        try:
            datetime.strptime(since, "%Y-%m-%d")
        except ValueError:
            print(
                f"--since の書式が不正です: {since!r}（期待: YYYY-MM-DD）",
                file=sys.stderr,
            )
            return 1

    examples = getattr(args, "examples", 5)
    if examples < 1:
        print(
            f"--examples は 1 以上の整数を指定してください: {examples!r}",
            file=sys.stderr,
        )
        return 1

    db_path = c3_db.locate_c3_db()
    if db_path is None or not db_path.exists():
        print(
            "DB が見つかりません: .claude/state/c3.db\n"
            "新セッションを開始すると SessionStart hook が自動で初期化します。",
            file=sys.stderr,
        )
        return 1

    try:
        snapshot = _collect_snapshot(
            db_path, since=since, examples=examples,
        )
    except Exception as exc:  # noqa: BLE001
        # 例外メッセージ本文（sqlite の "no such column: ..." 等・DB 内部スキーマ名や
        # パスを含みうる）は出力せず型名のみに統一した（db.py 全体の type(exc).__name__
        # 規律・SR-R-001 / db_sr_r001_complete パターンに整合）。
        print(
            f"DB アクセスエラー: {type(exc).__name__}\n"
            "schema_version が古い可能性。新セッションで自動マイグレーションされます。",
            file=sys.stderr,
        )
        return 1

    if getattr(args, "as_json", False):
        print(json.dumps(snapshot, ensure_ascii=False, indent=2))
        return 0

    _render_human(snapshot)
    return 0


def _sanitize_tree(value: Any) -> Any:
    """DB 由来の文字列を再帰的にサニタイズする（dict/list を辿り str 値のみ変換）。

    JSON 構造（キー名・ネスト・非文字列値の型）は維持し、str 値だけ
    ``sanitize_terminal_line`` を通す。item2（``--json`` 経路）と item6
    （人間向け出力の全 DB 由来フィールド）を単一算出源に集約し、「DB から
    読んだ文字列は snapshot 構築時に必ずサニタイズを通す」不変条件を満たす
    （SR-INJ-003・モジュール全体掃除）。数値・真偽値・None は素通しする。
    """
    if isinstance(value, str):
        return sanitize_terminal_line(value)
    if isinstance(value, dict):
        return {k: _sanitize_tree(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_sanitize_tree(v) for v in value]
    return value


def _collect_snapshot(
    db_path, since: str | None, examples: int,
) -> dict[str, Any]:
    """DB から metrics ヘルパーを読み snapshot dict を返す。

    DB 例外は握らず呼び出し元（handle_metrics）へ伝える。
    """
    matrix = c3_db.read_review_decision_matrix(db_path, since=since)
    example_rows = c3_db.fetch_prevented_findings(
        db_path, limit=examples, since=since,
    )
    cost_rows = c3_db.read_agent_cost_summary(db_path=db_path, since=since)

    prevented_detection = {
        "data_available": bool(matrix),
        "headline": _derive_headline(matrix),
        "matrix": matrix,
        "examples": example_rows,
    }
    agent_cost = {
        "data_available": bool(cost_rows),
        "rows": cost_rows,
    }

    # DB 由来の文字列フィールドを snapshot 構築時に一律サニタイズする。
    # headline は上でサニタイズ前の raw な matrix から導出済み（件数ロジックは不変）。
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "since": since,
        "examples": examples,
        "prevented_detection": _sanitize_tree(prevented_detection),
        "agent_cost": _sanitize_tree(agent_cost),
    }


def _derive_headline(matrix: list[dict]) -> dict[str, int]:
    """matrix の fixed×severity バケットから headline 全カウントを導出する。

    単一算出源（DC-AM-001）。``fetch_prevented_findings`` の行数は使わない。
    """
    fixed_by_severity: dict[str, int] = {}
    for row in matrix:
        if row["decision"] == "fixed":
            severity = row["severity"]
            fixed_by_severity[severity] = fixed_by_severity.get(severity, 0) + row["count"]

    # 相互参照: .claude/skills/dev-workflow/scripts/record_review_decision.py:_SEVERITY_VOCAB /
    # src/c3/db.py:fetch_prevented_findings の IN リテラル（item2）。
    # 語彙変更時は 3 箇所同期が必要・import 共有は実行コンテキスト分離のため不可。
    critical = fixed_by_severity.get("critical", 0)
    high = fixed_by_severity.get("high", 0)
    medium = fixed_by_severity.get("medium", 0)
    return {
        "fixed_medium_plus": critical + high + medium,
        "critical": critical,
        "high": high,
        "medium": medium,
        "fixed_unknown": fixed_by_severity.get("unknown", 0),
    }


def _render_human(snapshot: dict[str, Any]) -> None:
    """人間向けの 2 セクション構成で snapshot を stdout に出力する。"""
    print("== C3 効果メトリクス ==")
    since_label = snapshot["since"] or "指定なし"
    print(f"since={since_label} examples={snapshot['examples']}")
    print()

    pd = snapshot["prevented_detection"]
    print("[1] 事前検出実績（出荷前に捕捉したレビュー指摘）")
    if not pd["data_available"]:
        if snapshot["since"]:
            print(f"    {snapshot['since']} 以降の判断記録はありません。")
        else:
            print(
                "    収集中（forward-only）。判断記録が蓄積され次第、"
                "事前検出実績が表示されます。"
            )
    else:
        headline = pd["headline"]
        print(
            f"    ヘッドライン: fixed かつ Medium 以上 {headline['fixed_medium_plus']} 件"
            f"（critical {headline['critical']} / high {headline['high']} / "
            f"medium {headline['medium']}）"
        )
        print(
            f"                  ＋ severity 未記録の fixed {headline['fixed_unknown']} 件"
            "（unknown・下限値注記）"
        )
        print("    reviewer x severity x decision マトリクス（severity 未記録は unknown）:")
        # snapshot の文字列フィールドは _collect_snapshot で一律サニタイズ済みのため、
        # ここでの再サニタイズは行わない（DB 由来文字列の単一算出源は snapshot 層・item6）。
        for row in pd["matrix"]:
            print(
                f"      {str(row['reviewer']):<20} {row['severity']:<10} "
                f"{row['decision']:<10} {row['count']:>4}"
            )
        print("    直近の実例:")
        if not pd["examples"]:
            print("      （実例なし）")
        else:
            for ex in pd["examples"]:
                finding_display = str(ex["finding_text"])[:60]
                print(
                    f"      [{ex['severity']}] {ex['reviewer']} {ex['checklist_id']} "
                    f"{finding_display} ({ex['decided_at']})"
                )
    print()

    ac = snapshot["agent_cost"]
    print("Agent 別コスト")
    if not ac["data_available"]:
        if snapshot["since"]:
            print(f"    {snapshot['since']} 以降のコスト記録はありません。")
        else:
            print("    収集中。コスト記録が蓄積され次第、Agent 別コストが表示されます。")
    else:
        for row in ac["rows"]:
            print(
                f"      {str(row['agent_type']):<24} 実行 {row['runs']:>4} 回  "
                f"${(row['total_cost_usd'] or 0.0):.4f}  "
                f"in {row['input_tokens']} / out {row['output_tokens']} / "
                f"cache_read {row['cache_read_tokens']} / cache_create {row['cache_create_tokens']}"
            )
    print()
