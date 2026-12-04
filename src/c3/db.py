"""C3 SQLite write/read helpers.

review-hint: review_decisions の INSERT / SELECT ヘルパー（review_hint_inject.py から利用）。
cost: agent_cost_runs の書き込み・集計ヘルパー（usage_ingester / c3 metrics から）。

DB が見つからない場合・書き込みエラー時は静かにスキップし、呼び出し側の本体は
止めない（観測機能の失敗で全体を止めない方針）。

書き込みは Python 標準の `sqlite3` で行う（WAL モード）。
読み・分析は別途 DuckDB の sqlite_scanner で ATTACH する想定（duckdb-hybrid と整合）。

履歴: v1.11.0 までは `src/parallel_orchestra/c3_db.py` に置かれていたが、
PO 廃止計画（plan: atomic-foraging-sprout）の Step 1 で本ファイルに物理移動し、
v2.0.0 で PO 専用ヘルパー（record_task_results / fetch_po_results /
upsert_po_status / fetch_po_status）も同時に削除した。
"""

from __future__ import annotations

import contextlib
import logging
import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

logger = logging.getLogger(__name__)


# SQLite ロック衝突待機時間（ms）。並列書き込み増加に備えて 5 秒に設定する。
# 冪等に各書き込み関数で適用される。
# 公開定数として export し、migrate.py 等の呼び出し側から参照できるようにする（SSOT）。
BUSY_TIMEOUT_MS = 5000
_BUSY_TIMEOUT_MS = BUSY_TIMEOUT_MS  # 内部互換エイリアス（既存コードへの影響なし）


def apply_busy_timeout(
    conn: sqlite3.Connection,
    busy_timeout_ms: int | None = None,
) -> None:
    """SQLite 接続に busy_timeout PRAGMA を適用する。

    PRAGMA はパラメータバインドできないため値が整数であることを int() で強制する。
    現在 BUSY_TIMEOUT_MS は定数だが、将来 env 等から読まれた場合の PRAGMA
    インジェクション (`5000; ATTACH ...`) を未然に防ぐ防衛的キャスト [SR-INJ-001]。

    本モジュールで busy_timeout の PRAGMA 文を組み立てるのはここ 1 箇所だけである
    （int() キャストの二重定義を作らない）。:func:`connect` も override 値を
    ``busy_timeout_ms`` で渡してこの関数を経由する。

    引数名は :func:`connect` の ``busy_timeout_ms`` に統一している
    （E 周回 3 CR-N-004 是正・2026-08-05。是正前は本関数側のみ ``timeout_ms``
    という別名だった。未リリースの新設 API のため破壊的変更にはあたらない
    ・既存 17 箇所は引数なしの位置呼び出しのみで無影響）。

    Args:
        conn: PRAGMA を適用する接続。
        busy_timeout_ms: 待機時間（ms）の上書き値。``None``（既定）のときは
            モジュール定数 ``BUSY_TIMEOUT_MS`` を使う。既存の引数なし呼び出しは
            この既定により従来どおりの挙動を保つ。
    """
    effective_ms = BUSY_TIMEOUT_MS if busy_timeout_ms is None else busy_timeout_ms
    conn.execute(f"PRAGMA busy_timeout={int(effective_ms)}")


# 内部互換エイリアス（既存 17 箇所の呼び出しは無変更で動く）
_apply_busy_timeout = apply_busy_timeout


@contextlib.contextmanager
def connect(
    db_path: str | Path,
    *,
    wal: bool = False,
    row_factory: Any | None = None,
    busy_timeout_ms: int | None = None,
) -> Iterator[sqlite3.Connection]:
    """c3.db への接続を確立し、PRAGMA を適用して yield する。close は必ず行う。

    scripts/ ・ .claude/hooks/ ・ .claude/skills/*/scripts/ から再利用してよい公開 API。
    commit は呼び出し側の責務（本 API は commit / rollback を行わない）。

    Args:
        db_path: SQLite DB ファイルのパス。
        wal: True の場合、journal_mode=WAL を適用する（既定: False）。
        row_factory: sqlite3.Row など、カスタム行ファクトリを指定。
        busy_timeout_ms: ロック衝突時の待機時間（ms）。省略時は BUSY_TIMEOUT_MS。
    """
    conn = sqlite3.connect(str(db_path))
    try:
        # PRAGMA 適用順序: busy_timeout → WAL → row_factory。
        # busy_timeout を最初に置く理由: journal_mode=WAL への切り替え自体がロックを取るため、
        # 後に回すと busy_timeout が効く前の窓でロック競合に当たる経路ができる。
        # PRAGMA 文の組み立てと int() キャスト [SR-INJ-001] は apply_busy_timeout に一本化しており
        # ここでは再実装しない（override 値は busy_timeout_ms 引数で渡す）。
        apply_busy_timeout(conn, busy_timeout_ms)
        if wal:
            conn.execute("PRAGMA journal_mode=WAL")
        if row_factory is not None:
            conn.row_factory = row_factory
        yield conn
    finally:
        conn.close()


def locate_c3_db(start: Path | None = None) -> Path | None:
    """`.claude/state/c3.db` を探索する。

    解決順:
      1. 環境変数 ``C3_DB_PATH`` が設定されており有効なファイルを指していれば、それを返す
         （v2.0.0 で導入。worktree 内子プロセスから親リポの DB を直接参照する経路）。
      2. 旧環境変数 ``C3_PO_DB_PATH`` が設定されており有効なファイルを指していれば、それを返す
         （v1.x からの互換維持。次回 major リリースで削除予定）。
      3. 起点ディレクトリから親ディレクトリへ遡って ``.claude/state/c3.db`` を探す。
      4. 見つからなければ ``None``。

    環境変数が設定されているが指すパスが無効な場合は警告ログを出して 3. に fall-through する
    （C3 利用先で `session_start.py` がまだ走っていない、もしくは C3 環境ではない
    ケースの後方互換維持）。

    Args:
        start: 探索の起点。省略時は ``Path.cwd()``。

    Returns:
        c3.db への絶対パス、または見つからなければ ``None``。
    """
    for env_name in ("C3_DB_PATH", "C3_PO_DB_PATH"):
        env_path = os.environ.get(env_name)
        if not env_path:
            continue
        candidate = Path(env_path)
        if candidate.is_file():
            if env_name == "C3_PO_DB_PATH":
                logger.warning(
                    "C3_PO_DB_PATH is deprecated; rename to C3_DB_PATH"
                )
            return candidate.resolve()
        logger.warning(
            "%s set but file not found: %s (falling back to traversal)",
            env_name, env_path,
        )

    cwd = (start or Path.cwd()).resolve()
    for parent in [cwd, *cwd.parents]:
        candidate = parent / ".claude" / "state" / "c3.db"
        if candidate.is_file():
            return candidate.resolve()
    return None


# ---------------------------------------------------------------------------
# review-hint: review_decisions ヘルパー
# ---------------------------------------------------------------------------


def fetch_review_decisions(
    checklist_id: str,
    *,
    db_path: Path | None = None,
    limit: int = 3,
    months_window: int = 6,
) -> list[dict]:
    """指定 checklist_id に対する過去判断を直近順で返す。

    Args:
        checklist_id: 'CR-Q-001' / 'SR-K-001' 等の ID。
        db_path: c3.db のパス。省略時は :func:`locate_c3_db` で探索。
        limit: 返す最大件数（直近順）。デフォルト 3。
        months_window: 何ヶ月前までを対象にするか。デフォルト 6 ヶ月。
            これより古いレコードは表示時に「[要再評価]」フラグの判定に使う。

    Returns:
        各行を dict にしたリスト。キー:
        ``checklist_id`` / ``finding_text`` / ``decision`` / ``reason`` /
        ``context_summary`` / ``decided_at`` / ``reviewer``。
        DB 不在 / エラー / レコード無しの場合は空リスト。
    """
    if db_path is None:
        db_path = locate_c3_db()
        if db_path is None:
            return []

    try:
        conn = sqlite3.connect(str(db_path))
        try:
            _apply_busy_timeout(conn)
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT checklist_id, finding_text, decision, reason, "
                "       context_summary, decided_at, reviewer "
                "FROM review_decisions "
                "WHERE checklist_id = ? "
                "ORDER BY decided_at DESC "
                "LIMIT ?",
                (checklist_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()
    except sqlite3.OperationalError as exc:
        logger.debug("fetch_review_decisions: table not found or inaccessible: %s", type(exc).__name__)
        return []
    except Exception as exc:  # noqa: BLE001
        logger.warning("failed to fetch review_decisions: %s", type(exc).__name__)
        return []


# insert_review_decision の二層目フェイルセーフ検証用（SR-V-001 item4）。
# 正規（厳格）の検証はアプリ層 record_review_decision.py が担う
# （CHECKLIST_ID_PATTERN=^(CR|SR|DC)-[A-Z]+-\d{3,}$ / _SEVERITY_VOCAB / _truncate）。
# db 層は将来 record_review_decision.py を経由しない直接呼び出しに対する最終防御として
# 「軽量」な検証のみを行う（例外は投げない・呼び出し元の挙動を変えない）:
#   - checklist_id: 接頭辞（CR-/SR-/DC-）を持たない完全に無構造な値のみ False で弾く。
#     アプリ層の厳格な連番形式（-\d{3,}）までは課さない。これはアプリ層の緩い ID
#     （CR-NEW 等）や db 直接呼び出しの既存経路を壊さないための意図的な弱検証である。
#   - severity: 語彙（critical/high/medium/low）外は NULL 化（アプリ層と同じ正規化）。
#   - finding_text/reason/context_summary: 過長時に切り詰め（DB 肥大化防止）。
_CHECKLIST_ID_PREFIX_RE = re.compile(r"^(CR|SR|DC)-")
_REVIEW_SEVERITY_VOCAB = frozenset({"critical", "high", "medium", "low"})
# db 層はフィールド差を設けない単一の緩いバックストップ上限（アプリ層より意図的に緩い）。
# アプリ層 record_review_decision.py は MAX_FINDING_LEN=2000 / MAX_REASON_LEN=2000 /
# MAX_CONTEXT_LEN=1000 とフィールドごとに厳しい上限を設けるが、db 層はそれをバイパスした
# 直接呼び出しに対する最終防御のため、フィールド別ではなく単一の緩い上限で DB 肥大化のみを
# 防ぐ。正規経路ではアプリ層上限が先に効くため、この 4000 文字に直接到達することはない。
_MAX_REVIEW_TEXT_CHARS = 4000
_MAX_REVIEW_TEXT_BYTES = 8 * 1024


def _truncate_review_text(value: str | None) -> str | None:
    """None/空文字はそのまま、超過時は文字数・UTF-8 バイト数の両上限で切り詰めた。

    hooks 側 record_review_decision.py の ``_truncate`` と同型のアルゴリズム
    （文字数超過分を切り詰め → UTF-8 バイト長超過分をさらに 1 文字ずつ削る二段）だが、
    hooks 側は importlib 単体ロード前提の自己完結方針（import 非依存）のため共通化せず
    意図的に重複させている（severity 語彙の相互参照方式と同型）。相違点: 本関数は固定上限・
    無警告、record_review_decision.py の ``_truncate`` は limit/name 引数付き・超過時 stderr 警告。
    """
    # 非 str 型は切り詰めを通さず素通しした（呼び出し 3 箇所の isinstance 三項演算子を
    # ここへ集約。fix-cycle-4 で導入した「非 str → 素通し」の意味論を関数内部で等価保持）。
    if not isinstance(value, str):
        return value
    if not value:
        return value
    if len(value) > _MAX_REVIEW_TEXT_CHARS:
        value = value[:_MAX_REVIEW_TEXT_CHARS]
    while len(value.encode("utf-8")) > _MAX_REVIEW_TEXT_BYTES:
        value = value[: max(1, len(value) - 1)]
    return value


def insert_review_decision(
    *,
    checklist_id: str,
    finding_text: str,
    decision: str,
    reason: str | None = None,
    context_summary: str | None = None,
    reviewer: str,
    severity: str | None = None,
    decided_at: datetime | None = None,
    db_path: Path | None = None,
) -> bool:
    """review_decisions に 1 行 INSERT する。

    Args:
        checklist_id: 'CR-Q-001' 等。
        finding_text: 指摘本文（参照表示用）。
        decision: 'fixed' | 'accepted' | 'deferred'。
        reason: 許容/保留時の理由（``decision='accepted'`` / ``'deferred'`` で必要）。
        context_summary: ファイル名・コミット等の補助情報。
        reviewer: 'code-reviewer' | 'security-reviewer' | 'design-critic'。
        severity: 'critical' | 'high' | 'medium' | 'low' | None（severity 未記録）。
            migration 006 で追加された任意列。
        decided_at: 判断日時（UTC 推奨）。省略時は ``datetime.now(timezone.utc)``。
        db_path: c3.db のパス。省略時は :func:`locate_c3_db` で探索。

    Returns:
        INSERT 成功時 True、DB 不在 / エラー時 False。

    Note:
        severity 列不在（migration 006 未適用）のレガシー DB では
        ``sqlite3.OperationalError``（"no such column: severity"）を捕捉し、
        severity を除いた旧 7 列 INSERT に 1 回だけリトライして True を返した
        （architecture-report §2-3(1) のレガシーフォールバック）。
    """
    # 二層目フェイルセーフ検証（SR-V-001 item4）。checklist_id が接頭辞すら持たない
    # 無構造値なら DB に蓄積させず False を返す（例外は投げない）。severity の語彙外
    # 正規化・過長文字列の切り詰めもここで防御的に行う。
    # 型ガードを前置し、非 str 型入力（record_review_decision.py を経由しない将来の
    # 直接呼び出しが型契約を破った場合）でも例外を呼び出し元へ伝播させずフェイルセーフに倒す:
    #   - checklist_id 非 str → False（無構造値と同じく DB に載せない）
    #   - severity 非 str → None 化（語彙外と同じく NULL 化）
    #   - finding_text/reason/context_summary 非 str → 切り詰めを通さず素通し
    try:
        if not isinstance(checklist_id, str) or not _CHECKLIST_ID_PREFIX_RE.match(checklist_id):
            logger.debug(
                "insert_review_decision: checklist_id lacks CR-/SR-/DC- prefix, skipped"
            )
            return False
        if severity is not None:
            if not isinstance(severity, str):
                severity = None
            else:
                normalized = severity.strip().lower()
                severity = normalized if normalized in _REVIEW_SEVERITY_VOCAB else None
        finding_text = _truncate_review_text(finding_text)
        reason = _truncate_review_text(reason)
        context_summary = _truncate_review_text(context_summary)
    except Exception as exc:  # noqa: BLE001
        logger.warning("insert_review_decision: type-guard failed: %s", type(exc).__name__)
        return False

    if db_path is None:
        db_path = locate_c3_db()
        if db_path is None:
            return False

    if decided_at is None:
        from datetime import timezone as _tz  # noqa: PLC0415
        decided_at = datetime.now(_tz.utc)
    decided_iso = decided_at.isoformat(timespec="seconds")

    try:
        conn = sqlite3.connect(str(db_path))
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            _apply_busy_timeout(conn)
            try:
                conn.execute(
                    "INSERT INTO review_decisions "
                    "(checklist_id, finding_text, decision, reason, "
                    " context_summary, decided_at, reviewer, severity) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        checklist_id,
                        finding_text,
                        decision,
                        reason,
                        context_summary,
                        decided_iso,
                        reviewer,
                        severity,
                    ),
                )
            except sqlite3.OperationalError as exc:
                exc_msg = str(exc)
                if "no such column" not in exc_msg and "has no column named" not in exc_msg:
                    raise
                # severity 列不在のレガシー DB: 旧 7 列 INSERT に 1 回だけリトライする。
                logger.debug(
                    "insert_review_decision: severity column not found, "
                    "retrying with legacy 7-column INSERT: %s",
                    type(exc).__name__,
                )
                conn.execute(
                    "INSERT INTO review_decisions "
                    "(checklist_id, finding_text, decision, reason, "
                    " context_summary, decided_at, reviewer) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        checklist_id,
                        finding_text,
                        decision,
                        reason,
                        context_summary,
                        decided_iso,
                        reviewer,
                    ),
                )
            conn.commit()
        finally:
            conn.close()
        return True
    except sqlite3.OperationalError as exc:
        logger.debug("insert_review_decision: table not found or inaccessible: %s", type(exc).__name__)
        return False
    except Exception as exc:  # noqa: BLE001
        logger.warning("failed to insert review_decision: %s", type(exc).__name__)
        return False


def aggregate_decisions(rows: list[dict]) -> dict:
    """fetch_review_decisions の結果を要約する。

    Returns:
        ``{"total": int, "fixed": int, "accepted": int, "deferred": int}``。
        rows が空でも 0 埋めで返す。
    """
    summary = {"total": len(rows), "fixed": 0, "accepted": 0, "deferred": 0}
    for r in rows:
        d = r.get("decision")
        if d in summary:
            summary[d] += 1  # type: ignore[index]
    return summary


# ---------------------------------------------------------------------------
# metrics: 効果総括ヘルパー（P4 効果の総括メトリクス `c3 metrics`・architecture §2-3(2)）
#
# 全て read-only（書き込まない）。
#
# 共通規約: db_path=None は locate_c3_db() で解決する。DB 不在・テーブル不在・
# その他エラー時は空値（[] または 0 埋め dict）を返し例外を投げない
# （既存 read ヘルパーの流儀を踏襲）。
#
# since: str | None は "YYYY-MM-DD" 文字列で、比較対象列（decided_at /
# recorded_at。いずれも UTC ISO8601 秒精度で格納・DC-AS-001）に対する
# ">= since" の文字列（辞書順）比較で適用する。列名は表ごとに異なる点に注意:
# review_decisions は decided_at、agent_cost_runs は recorded_at。
# ---------------------------------------------------------------------------

def read_review_decision_matrix(
    db_path: Path | None = None,
    since: str | None = None,
) -> list[dict]:
    """review_decisions を reviewer×severity×decision で集計する。

    severity は ``COALESCE(severity, 'unknown')`` で NULL を "unknown" バケット
    にまとめる。headline の全カウント（fixed_medium_plus・critical/high/medium
    内訳・fixed_unknown）は本ヘルパーの ``(decision='fixed', severity=<各バケット>)``
    から CLI 層で導出する単一算出源であり、専用ヘルパーは設けない
    （two sources of truth を作らない・DC-AM-001）。

    Args:
        db_path: c3.db のパス。省略時は :func:`locate_c3_db` で探索。
        since: "YYYY-MM-DD"。指定時 decided_at >= since の行のみ集計する。

    Returns:
        ``[{"reviewer": str, "severity": str, "decision": str, "count": int}, ...]``。
        DB 不在 / エラー / 行なしの場合は空リスト。
    """
    if db_path is None:
        db_path = locate_c3_db()
        if db_path is None:
            return []

    where = ""
    params: tuple = ()
    if since is not None:
        where = "WHERE decided_at >= ? "
        params = (since,)

    try:
        conn = sqlite3.connect(str(db_path))
        try:
            _apply_busy_timeout(conn)
            rows = conn.execute(
                "SELECT reviewer, COALESCE(severity, 'unknown') AS severity, "
                "       decision, COUNT(*) AS count "
                "FROM review_decisions "
                f"{where}"
                "GROUP BY reviewer, COALESCE(severity, 'unknown'), decision",
                params,
            ).fetchall()
        finally:
            conn.close()
    except sqlite3.OperationalError as exc:
        logger.debug("read_review_decision_matrix: table not found or inaccessible: %s", type(exc).__name__)
        return []
    except Exception as exc:  # noqa: BLE001
        logger.warning("failed to read_review_decision_matrix: %s", type(exc).__name__)
        return []

    return [
        {"reviewer": reviewer, "severity": severity, "decision": decision, "count": count}
        for reviewer, severity, decision, count in rows
    ]


def fetch_prevented_findings(
    db_path: Path | None = None,
    limit: int = 5,
    since: str | None = None,
) -> list[dict]:
    """事前検出できた指摘の実例（examples 表示専用）を直近順で返す。

    ``decision='fixed' AND severity IN ('critical','high','medium')`` のみ
    対象（severity 未記録の fixed 行はここに現れない）。本ヘルパーは実例
    リスト表示専用であり、``limit`` で打ち切られた行数を件数集計（headline）
    に流用してはならない（DC-AM-001・単一算出源は :func:`read_review_decision_matrix`）。

    Args:
        db_path: c3.db のパス。省略時は :func:`locate_c3_db` で探索。
        limit: 返す最大件数（デフォルト 5）。
        since: "YYYY-MM-DD"。指定時 decided_at >= since の行のみ対象。

    Returns:
        ``[{"checklist_id", "reviewer", "severity", "finding_text",
        "decided_at", "context_summary"}, ...]``（decided_at DESC）。
        DB 不在 / エラー / 該当なしの場合は空リスト。
    """
    if db_path is None:
        db_path = locate_c3_db()
        if db_path is None:
            return []

    since_clause = ""
    since_params: tuple = ()
    if since is not None:
        since_clause = "AND decided_at >= ? "
        since_params = (since,)

    try:
        conn = sqlite3.connect(str(db_path))
        try:
            _apply_busy_timeout(conn)
            conn.row_factory = sqlite3.Row
            # 相互参照: .claude/skills/dev-workflow/scripts/record_review_decision.py:_SEVERITY_VOCAB /
            # src/c3/cli_metrics.py:_derive_headline の severity リテラル（item2）。
            # 語彙変更時は 3 箇所同期が必要・import 共有は実行コンテキスト分離のため不可。
            rows = conn.execute(
                "SELECT checklist_id, reviewer, severity, finding_text, "
                "       decided_at, context_summary "
                "FROM review_decisions "
                "WHERE decision = 'fixed' AND severity IN ('critical', 'high', 'medium') "
                f"{since_clause}"
                "ORDER BY decided_at DESC LIMIT ?",
                (*since_params, limit),
            ).fetchall()
        finally:
            conn.close()
    except sqlite3.OperationalError as exc:
        logger.debug("fetch_prevented_findings: table not found or inaccessible: %s", type(exc).__name__)
        return []
    except Exception as exc:  # noqa: BLE001
        logger.warning("failed to fetch_prevented_findings: %s", type(exc).__name__)
        return []

    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# usage-ingester: agent_cost_runs / usage_ingest_state ヘルパー（v2.21.0）
# ---------------------------------------------------------------------------


def insert_agent_cost_run(
    *,
    session_id: str,
    agent_id: str,
    agent_type: str,
    description: str | None,
    model: str,
    attribution_skill: str | None,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int,
    cache_create_tokens: int,
    total_cost_usd: float,
    db_path: Path | None = None,
) -> bool:
    """agent_cost_runs に 1 行 upsert する。

    PK=(session_id, agent_id, model) で「1 エージェント × 1 モデル = 1 行」。
    同一 PK が既に存在する場合は全数値列・total_cost_usd・recorded_at を最新合算値に上書き。

    Args:
        session_id: セッション UUID。
        agent_id: 'agent-<id>' または 'mainline'。
        agent_type: meta.json の agentType / 'mainline'。
        description: meta.json の description（任意）。
        model: message.model 文字列。
        attribution_skill: assistant レコードの attributionSkill（任意）。
        input_tokens: 入力トークン数（jsonl 内合算値）。
        output_tokens: 出力トークン数（jsonl 内合算値）。
        cache_read_tokens: キャッシュ読み込みトークン数（jsonl 内合算値）。
        cache_create_tokens: キャッシュ書き込みトークン数（jsonl 内合算値）。
        total_cost_usd: compute_cost_usd が返した USD コスト。
        db_path: c3.db のパス。省略時は locate_c3_db() で探索。

    Returns:
        upsert 成功時 True、DB 不在 / sqlite3.Error 時は静かに False。
    """
    if db_path is None:
        db_path = locate_c3_db()
        if db_path is None:
            return False

    from datetime import timezone as _tz  # noqa: PLC0415
    now_iso = datetime.now(_tz.utc).isoformat(timespec="seconds")

    try:
        conn = sqlite3.connect(str(db_path))
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            _apply_busy_timeout(conn)
            conn.execute(
                "INSERT INTO agent_cost_runs "
                "(session_id, agent_id, agent_type, description, model, "
                " attribution_skill, input_tokens, output_tokens, "
                " cache_read_tokens, cache_create_tokens, "
                " total_cost_usd, recorded_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(session_id, agent_id, model) DO UPDATE SET "
                "  agent_type = excluded.agent_type, "
                "  description = excluded.description, "
                "  attribution_skill = excluded.attribution_skill, "
                "  input_tokens = excluded.input_tokens, "
                "  output_tokens = excluded.output_tokens, "
                "  cache_read_tokens = excluded.cache_read_tokens, "
                "  cache_create_tokens = excluded.cache_create_tokens, "
                "  total_cost_usd = excluded.total_cost_usd, "
                "  recorded_at = excluded.recorded_at",
                (
                    session_id, agent_id, agent_type, description, model,
                    attribution_skill, input_tokens, output_tokens,
                    cache_read_tokens, cache_create_tokens,
                    total_cost_usd, now_iso,
                ),
            )
            conn.commit()
        finally:
            conn.close()
        return True
    except sqlite3.OperationalError as exc:
        logger.debug("insert_agent_cost_run: table not found or inaccessible: %s", type(exc).__name__)
        return False
    except Exception as exc:  # noqa: BLE001
        logger.warning("failed to insert_agent_cost_run: %s", type(exc).__name__)
        return False


def read_agent_cost_summary(
    *,
    db_path: Path | None = None,
    since: str | None = None,
) -> list[dict]:
    """agent_cost_runs を agent_type 別に集計した結果を返す（件数上限なし）。

    SELECT agent_type, COUNT(*) runs, SUM(total_cost_usd), SUM(input_tokens),
    SUM(output_tokens), SUM(cache_read_tokens), SUM(cache_create_tokens)
    FROM agent_cost_runs [WHERE recorded_at >= ?] GROUP BY agent_type
    ORDER BY total_cost_usd DESC

    Args:
        db_path: c3.db のパス。省略時は locate_c3_db() で探索。
        since: "YYYY-MM-DD"。指定時は recorded_at >= since の行だけを集計する。

    Returns:
        各行を dict にしたリスト。キー:
        ``agent_type`` / ``runs`` / ``total_cost_usd`` /
        ``input_tokens`` / ``output_tokens`` /
        ``cache_read_tokens`` / ``cache_create_tokens``。
        DB 不在・テーブル不在（no such table）のときだけ空リスト。
        それ以外の DB 例外（列欠け・破損等）は握らず呼び出し元へ伝える。
    """
    if db_path is None:
        db_path = locate_c3_db()
        if db_path is None:
            return []

    where = ""
    params: tuple = ()
    if since is not None:
        where = "WHERE recorded_at >= ? "
        params = (since,)

    try:
        conn = sqlite3.connect(str(db_path))
        try:
            _apply_busy_timeout(conn)
            rows = conn.execute(
                "SELECT agent_type, "
                "       COUNT(*) AS runs, "
                "       SUM(total_cost_usd) AS total_cost_usd, "
                "       SUM(input_tokens) AS input_tokens, "
                "       SUM(output_tokens) AS output_tokens, "
                "       SUM(cache_read_tokens) AS cache_read_tokens, "
                "       SUM(cache_create_tokens) AS cache_create_tokens "
                "FROM agent_cost_runs "
                f"{where}"
                "GROUP BY agent_type "
                "ORDER BY total_cost_usd DESC",
                params,
            ).fetchall()
        finally:
            conn.close()
    except sqlite3.OperationalError as exc:
        # テーブル不在（DB 未初期化）だけ空を返す。他の OperationalError は伝える。
        if "no such table" in str(exc):
            logger.debug("read_agent_cost_summary: table not found: %s", type(exc).__name__)
            return []
        raise

    return [
        {
            "agent_type": row[0],
            "runs": row[1],
            "total_cost_usd": row[2],
            "input_tokens": row[3],
            "output_tokens": row[4],
            "cache_read_tokens": row[5],
            "cache_create_tokens": row[6],
        }
        for row in rows
    ]


def get_ingest_offset(
    file_key: str,
    *,
    db_path: Path | None = None,
) -> int:
    """usage_ingest_state から処理済み行数（offset）を返す。

    Args:
        file_key: '<session>:mainline' / '<session>:agent-<id>'。
        db_path: c3.db のパス。省略時は locate_c3_db() で探索。

    Returns:
        処理済み行数。行・テーブル不在・DB 不在は 0 を返す。
    """
    if db_path is None:
        db_path = locate_c3_db()
        if db_path is None:
            return 0

    try:
        conn = sqlite3.connect(str(db_path))
        try:
            # WAL は書き込みヘルパー呼び出し時または migrate 時に設定済みの前提
            # （既存 read_recent_outcomes 等の read ヘルパーと同方針 / CR-M-001）
            _apply_busy_timeout(conn)
            row = conn.execute(
                "SELECT last_offset FROM usage_ingest_state WHERE file_key = ?",
                (file_key,),
            ).fetchone()
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001
        logger.debug("get_ingest_offset: %s", type(exc).__name__)
        return 0

    return row[0] if row is not None else 0


def set_ingest_offset(
    file_key: str,
    offset: int,
    *,
    db_path: Path | None = None,
) -> bool:
    """usage_ingest_state に offset を upsert する。

    Args:
        file_key: '<session>:mainline' / '<session>:agent-<id>'。
        offset: 処理済み行数（= 次回開始行）。
        db_path: c3.db のパス。省略時は locate_c3_db() で探索。

    Returns:
        upsert 成功時 True、DB 不在 / エラー時は静かに False。
    """
    if db_path is None:
        db_path = locate_c3_db()
        if db_path is None:
            return False

    from datetime import timezone as _tz  # noqa: PLC0415
    now_iso = datetime.now(_tz.utc).isoformat(timespec="seconds")

    try:
        conn = sqlite3.connect(str(db_path))
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            _apply_busy_timeout(conn)
            conn.execute(
                "INSERT INTO usage_ingest_state "
                "(file_key, last_offset, last_processed_at) "
                "VALUES (?, ?, ?) "
                "ON CONFLICT(file_key) DO UPDATE SET "
                "  last_offset = excluded.last_offset, "
                "  last_processed_at = excluded.last_processed_at",
                (file_key, offset, now_iso),
            )
            conn.commit()
        finally:
            conn.close()
        return True
    except sqlite3.OperationalError as exc:
        logger.debug("set_ingest_offset: table not found or inaccessible: %s", type(exc).__name__)
        return False
    except Exception as exc:  # noqa: BLE001
        logger.warning("failed to set_ingest_offset: %s", type(exc).__name__)
        return False
