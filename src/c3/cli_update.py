"""``c3 update`` - bring the project's ``.claude/`` up to date with the package template."""

from __future__ import annotations

import argparse
import filecmp
import os
import re
import shutil
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Literal

_ANSI_ESCAPE_RE = re.compile(r'\x1b\[[\x20-\x3f]*[\x40-\x7e]')

import c3
from c3._excludes import is_init_only, should_skip
from c3._terminal import sanitize_terminal_line, supports_color
from c3.adapters import print_adapter_actions, scaffold_adapters
from c3.paths import templates_dir
from c3.platforms import PLATFORM_CHOICES, expand_platforms


# ---------------------------------------------------------------------------
# Breaking changes dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BreakingChange:
    """1 エントリの breaking change 情報。immutable / hashable。"""
    version: str  # "X.Y.Z" 形式（先頭 'v' は strip 済み）
    en: str       # サニタイズ済み英語サマリ
    ja: str       # サニタイズ済み日本語サマリ


# ---------------------------------------------------------------------------
# Version comparison utilities
# ---------------------------------------------------------------------------

_ASCII_DIGITS_RE = re.compile(r"[0-9]+")


def _semver_tuple(v: str) -> tuple[int, int, int]:
    """`_compare_versions` でバリデーション済みの version 文字列を (major, minor, patch) に変換する。

    前提: v は _compare_versions の _parse() によるバリデーション済み入力。
    責務は「バリデーション済みトリプル整数化のみ」であり、エラーメッセージ詳細化は
    _compare_versions._parse() 側が担う（責務分離）。
    """
    s = v.lstrip("v")
    p = s.split(".")
    return (int(p[0]), int(p[1]), int(p[2]))


def _compare_versions(a: str, b: str) -> int:
    """2 つのバージョン文字列を比較する。

    Args:
        a: バージョン文字列（先頭 'v' 任意）
        b: バージョン文字列（先頭 'v' 任意）
    Returns:
        -1 (a < b) / 0 (a == b) / 1 (a > b)
    Raises:
        ValueError: SemVer 純粋形式 (X.Y.Z) でない場合（pre-release / build metadata 含む）
    """
    def _parse(v: str) -> tuple[int, int, int]:
        s = v.lstrip("v")
        # pre-release / build metadata は未サポート
        if "-" in s or "+" in s:
            raise ValueError(f"pre-release/build metadata not supported: {v!r}")
        parts = s.split(".")
        if len(parts) != 3:
            raise ValueError(f"not a 3-part SemVer: {v!r}")
        # int() は空白・全角数字を許容するため、ASCII の数字だけの完全一致で検証する
        if not all(_ASCII_DIGITS_RE.fullmatch(p) for p in parts):
            raise ValueError(f"non-integer version component: {v!r}")
        return (int(parts[0]), int(parts[1]), int(parts[2]))

    ta = _parse(a)
    tb = _parse(b)
    if ta < tb:
        return -1
    elif ta > tb:
        return 1
    return 0


def _bump_level(
    prev: str | None,
    curr: str,
) -> Literal["initial", "major", "minor", "patch", "same", "downgrade"]:
    """prev と curr を比較してバンプレベルを返す。

    Args:
        prev: 前バージョン文字列（None なら初回）
        curr: 現バージョン文字列
    Returns:
        "initial" / "major" / "minor" / "patch" / "same" / "downgrade"
    """
    if prev is None:
        return "initial"

    try:
        cmp = _compare_versions(prev, curr)
    except ValueError:
        # 不正な version は initial フォールバック（_load_version_checkpoint で None 化済みのため通常未到達）
        return "initial"

    if cmp == 0:
        return "same"
    if cmp > 0:
        return "downgrade"

    # prev < curr: major / minor / patch を判定（_semver_tuple は _compare_versions でバリデーション済み前提）
    pa = _semver_tuple(prev)
    pb = _semver_tuple(curr)
    if pb[0] > pa[0]:
        return "major"
    if pb[1] > pa[1]:
        return "minor"
    return "patch"


# ---------------------------------------------------------------------------
# breaking-changes.txt loader
# ---------------------------------------------------------------------------

def _load_breaking_changes(
    template_dir: Path,
) -> tuple[list[BreakingChange], list[str]]:
    """`breaking-changes.txt` を読み込みエントリと警告を返す。

    Returns:
        (entries, warnings):
          entries:  パース成功した BreakingChange のリスト（重複除外済み、ファイル記載順）
          warnings: パース時点で検出した警告の人間可読メッセージリスト
    Notes:
        - ファイル不在時は ([], []) を返す（古い wheel 互換）
        - 読み込み失敗（OSError）は ([], [warning]) を返し処理続行
        - BOM 検出時はファイル全体破棄 + warning（_load_deletions と同一挙動）
        - 副作用なし（読み取り専用）
    """
    bc_file = template_dir / "breaking-changes.txt"
    if not bc_file.exists():
        return [], []

    try:
        raw = bc_file.read_bytes()
    except OSError as exc:
        return [], [f"breaking-changes.txt: failed to read: {exc}"]

    # BOM チェック
    if raw.startswith(b"\xef\xbb\xbf"):
        return [], ["breaking-changes.txt: UTF-8 BOM detected; entire file ignored (re-save without BOM)"]

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        return [], [f"breaking-changes.txt: UTF-8 decode error: {exc}"]

    warnings: list[str] = []
    seen: set[str] = set()
    entries: list[BreakingChange] = []

    for line in text.splitlines():
        stripped = line.strip()

        # 空行・コメント行をスキップ
        if not stripped or stripped.startswith("#"):
            continue

        # pipe で分割（最大 3 フィールド、過剰な pipe は ja に統合）
        parts = stripped.split("|", maxsplit=2)
        if len(parts) < 3:
            warnings.append(
                f"breaking-changes.txt: insufficient pipe separators (expected 2), skipping: {stripped!r}"
            )
            continue

        version_raw, en_raw, ja_raw = parts

        # version の SemVer バリデーション (lstrip("v") 後に一度だけ実行)
        version_norm = version_raw.strip().lstrip("v")
        try:
            _compare_versions(version_norm, version_norm)
        except ValueError as exc:
            warnings.append(
                f"breaking-changes.txt: invalid SemVer version {version_raw.strip()!r}, skipping ({exc})"
            )
            continue

        # 重複 version は先勝ち
        if version_norm in seen:
            warnings.append(
                f"breaking-changes.txt: duplicate version {version_norm!r}, skipping (first entry wins)"
            )
            continue

        # 制御文字サニタイズ（strip 後にサニタイズ: L-02）
        en = sanitize_terminal_line(en_raw.strip())
        ja = sanitize_terminal_line(ja_raw.strip())

        seen.add(version_norm)
        entries.append(BreakingChange(version=version_norm, en=en, ja=ja))

    return entries, warnings


# ---------------------------------------------------------------------------
# Breaking changes range extraction
# ---------------------------------------------------------------------------

def _extract_breaking_changes_between(
    prev: str | None,
    curr: str,
    entries: list[BreakingChange],
) -> list[BreakingChange]:
    """半開区間 (prev, curr] に含まれる breaking changes を返す。

    Args:
        prev: 前バージョン（None なら全件を対象とする）
        curr: 現バージョン
        entries: _load_breaking_changes() の戻り値
    Returns:
        該当する BreakingChange のリスト（バージョン昇順）
    Notes:
        - prev >= curr (downgrade/same) の場合は [] を返す
        - prev=None の場合は curr 以下の全件を返す（initial）
    """
    if prev is not None:
        try:
            cmp = _compare_versions(prev, curr)
        except ValueError:
            return []
        if cmp >= 0:
            return []

    result: list[BreakingChange] = []
    for entry in entries:
        try:
            cmp_curr = _compare_versions(entry.version, curr)
        except ValueError:
            continue
        # curr より大きいエントリは除外
        if cmp_curr > 0:
            continue
        # prev がある場合は prev より大きいものだけ（半開区間: prev は除外）
        if prev is not None:
            try:
                cmp_prev = _compare_versions(entry.version, prev)
            except ValueError:
                continue
            if cmp_prev <= 0:
                continue
        result.append(entry)

    # バージョン昇順ソート
    result.sort(key=lambda e: tuple(int(x) for x in e.version.split(".")))
    return result


# ---------------------------------------------------------------------------
# Breaking changes printer
# ---------------------------------------------------------------------------

def _print_breaking_changes(
    relevant: list[BreakingChange],
    *,
    bump: str,
    prev: str | None,
    curr: str,
    parse_warnings: list[str],
) -> None:
    """Breaking changes を bump レベルに応じて表示する。

    Args:
        relevant:      表示対象の BreakingChange リスト
        bump:          _bump_level() の戻り値
        prev:          前バージョン（None なら初回）
        curr:          現バージョン
        parse_warnings: _load_breaking_changes() の警告リスト
    Notes:
        - bump == "same" は何も表示しない（parse_warnings がある場合のみ stderr に表示）
        - bump == "downgrade" は stderr に 1 行 warning のみ
        - initial / major は relevant が空でもヘッダを表示する（bump 発生通知のため）。
          ただし initial + relevant 空の場合は「エントリなし」のヘッダを表示する（L-03）。
        - minor / patch は count==0 で早期 return する（UX: 不要なヘッダを抑制）。
        - parse_warnings は常に stderr に出力する（M-03: CLI 慣習: 警告は stderr へ集約）。
    """
    # F-03: バージョン表示文字列を予防的にサニタイズする（ESC シーケンス等の注入防止）
    prev_disp = sanitize_terminal_line(
        f"v{prev}" if prev and not prev.startswith("v") else (prev or "(none)")
    )
    curr_disp = sanitize_terminal_line(
        f"v{curr}" if not curr.startswith("v") else curr
    )

    if bump == "downgrade":
        print(
            f"warning: downgrade detected ({prev_disp} → {curr_disp}); checkpoint will not be updated",
            file=sys.stderr,
        )
        if parse_warnings:
            for w in parse_warnings:
                print(f"breaking-changes.txt warning: {w}", file=sys.stderr)
        return

    if bump == "same":
        if parse_warnings:
            for w in parse_warnings:
                print(f"breaking-changes.txt warning: {w}", file=sys.stderr)
        return

    # initial / major / minor / patch
    if bump == "initial":
        # L-03: initial + relevant 空の場合はエントリなしを明示する
        if relevant:
            header_text = f"初回 checkpoint 作成: breaking changes を全件表示します ({curr_disp})"
        else:
            header_text = f"初回 checkpoint 作成 ({curr_disp}): breaking-changes.txt にエントリなし"
        header = _color(header_text, "\033[33m")
        print(header)
    elif bump == "major":
        header_text = (
            f"MAJOR バージョン bump が検出されました ({prev_disp} → {curr_disp})"
        )
        header = _color(header_text, "\033[31m")
        print(header)
    else:
        # minor / patch: 表示すべきエントリが無ければ早期 return
        count = len(relevant)
        if count == 0:
            # M-03: parse_warnings は stderr に統一
            if parse_warnings:
                for w in parse_warnings:
                    print(f"breaking-changes.txt warning: {w}", file=sys.stderr)
            return
        header_text = f"{count} 件の breaking changes ({prev_disp} → {curr_disp})"
        header = _color(header_text, "\033[33m")
        print(header)

    for entry in relevant:
        print(f"  - v{entry.version}:")
        print(f"      [en] {entry.en}")
        print(f"      [ja] {entry.ja}")

    # M-03: parse_warnings は stderr に統一
    if parse_warnings:
        print("breaking-changes.txt warnings:", file=sys.stderr)
        for w in parse_warnings:
            print(f"  - {w}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Version checkpoint I/O
# ---------------------------------------------------------------------------

def _load_version_checkpoint(claude_root: Path) -> str | None:
    """`.claude/state/c3_version.txt` からバージョンを読み込む。

    Returns:
        バージョン文字列（先頭 'v' strip 済み）、または None（不在・破損・SemVer 不適合）
    """
    checkpoint = claude_root / "state" / "c3_version.txt"
    if not checkpoint.exists():
        return None

    try:
        text = checkpoint.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        # 不正な UTF-8 も破損として None（docstring の約束）
        return None

    if not text:
        return None

    version = text.lstrip("v")
    try:
        _compare_versions(version, version)
    except ValueError:
        return None

    return version


def _save_version_checkpoint(claude_root: Path, version: str) -> None:
    """`.claude/state/c3_version.txt` にバージョンを atomic write する。

    Args:
        claude_root: 利用先の `.claude/` ディレクトリパス
        version:     保存するバージョン文字列
    Notes:
        - `state/` ディレクトリが無ければ作成する
        - tmp ファイルに書き出し → os.replace で atomic write
        - OSError は再 raise せず stderr warning に変換
    """
    path = claude_root / "state" / "c3_version.txt"
    # F-02: PID + uuid4 の組み合わせで並走時の tmp パス衝突を実質ゼロにする
    tmp = path.with_name(f"c3_version.txt.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(f"{version}\n", encoding="utf-8")
        os.replace(tmp, path)
    except OSError as exc:
        print(f"warning: failed to save version checkpoint: {exc}", file=sys.stderr)
        # tmp が残っている場合は除去を試みる
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "update",
        help="Refresh .claude/ from the bundled template (skips local files)",
        description=(
            "Compare the project's .claude/ to the bundled template and "
            "overwrite framework files that differ. User-managed files "
            "(reports/, memory/sessions/, docs/decisions.md, etc.) are "
            "always skipped."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would change without writing anything",
    )
    parser.add_argument(
        "--target",
        type=Path,
        default=None,
        help="Destination directory (defaults to the current working directory)",
    )
    parser.add_argument(
        "--platform",
        choices=PLATFORM_CHOICES,
        default="claude",
        help="Target host adapter to update. Defaults to claude.",
    )
    parser.add_argument(
        "--yes", "-y",
        action="store_true",
        help="Skip the deletion confirmation prompt (for CI/automated workflows). No effect with --dry-run.",
    )
    parser.set_defaults(handler=handle)


def handle(args: argparse.Namespace) -> int:
    target_root: Path = (args.target or Path.cwd()).resolve()
    platforms = expand_platforms(args.platform)
    dest = target_root / ".claude"
    if not dest.is_dir():
        print(
            f"no .claude/ directory found in {target_root}. "
            "Run `c3 init` first.",
            file=sys.stderr,
        )
        return 1

    changed = 0
    if "claude" in platforms:
        template = templates_dir()

        # === 新規: breaking changes 表示 + MAJOR 承認ブロック ===
        # add/update の前に実行することで、MAJOR cancel 時にファイル変更も防ぐ (Q-01 確定)
        prev = _load_version_checkpoint(dest)
        curr = c3.__version__
        bc_entries, bc_parse_warns = _load_breaking_changes(template)
        bump = _bump_level(prev, curr)
        relevant = _extract_breaking_changes_between(prev, curr, bc_entries)
        _print_breaking_changes(relevant, bump=bump, prev=prev, curr=curr, parse_warnings=bc_parse_warns)

        if bump == "major" and relevant:
            if args.dry_run:
                print("(dry-run: confirmation would be required for major bump)")
            elif args.yes:
                print("(--yes: skipping prompt)")
            else:
                try:
                    answer = input("Proceed with major version update? [y/N]: ").strip().lower()
                except EOFError:
                    answer = ""
                if answer not in ("y", "yes"):
                    print("major version update cancelled by user")
                    return 0
        # ===================================================

        actions = list(_walk_diff(template, dest))
        changed += len(actions)

        if args.dry_run:
            if actions:
                print(f"{len(actions)} file(s) would change:")
                for action, path in actions:
                    print(f"  {action}: {path.relative_to(dest)}")
            else:
                print("claude template up to date")
        else:
            for action, abs_path in actions:
                rel = abs_path.relative_to(dest)
                src = template / rel
                if action == "add" or action == "update":
                    abs_path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, abs_path)
                    print(f"  {action}: {rel}")

        # === 新規: 削除処理 ===
        entries, parse_warnings = _load_deletions(template)
        result = _apply_deletions(
            entries,
            claude_root=dest.resolve(),
            dry_run=args.dry_run,
            assume_yes=args.yes,
        )
        # parse_warnings を warnings に統合
        result["warnings"] = parse_warnings + result["warnings"]
        report = _format_deletion_report(result, dry_run=args.dry_run, assume_yes=args.yes)
        if report:
            print(report)
        # 削除件数を全体カウンタに反映
        if not args.dry_run:
            changed += len(result["deleted"])

        # === 新規: version checkpoint 書き込み (claude block の最終ステップ) ===
        # Q-02 確定: adapter 失敗時も claude block 成功なら checkpoint 更新
        # MAJOR cancel 時は上の `return 0` で早期 return されており、ここに到達しない（暗黙的スキップ）
        # deletions cancel 時は result["cancelled"] == True でスキップ
        # downgrade 時は checkpoint を更新しない (AC-F-05)
        # dry_run 時は checkpoint を更新しない
        if not args.dry_run and bump != "downgrade" and not result.get("cancelled", False):
            _save_version_checkpoint(dest, curr)
        # ===================================================

    adapter_platforms = tuple(p for p in platforms if p != "claude")
    if adapter_platforms:
        try:
            adapter_actions = scaffold_adapters(
                target_root,
                adapter_platforms,
                dry_run=args.dry_run,
            )
        except (FileNotFoundError, ValueError) as exc:
            print(f"adapter update failed: {exc}", file=sys.stderr)
            return 1
        changed += len(adapter_actions)
        print_adapter_actions(adapter_actions, dry_run=args.dry_run)

    if changed == 0:
        print("up to date")
    elif not args.dry_run:
        print(f"{changed} file(s) updated")
    return 0


def _color(text: str, ansi: str) -> str:
    """ANSI カラーコードを付与する private ヘルパー。supports_color() が False なら素テキストを返す。"""
    if supports_color():
        return f"{ansi}{text}\033[0m"
    return text


def _load_deletions(template_dir: Path) -> tuple[list[str], list[str]]:
    """`deletions.txt` を読み込みパス候補と無視警告を返す。

    Returns:
        (entries, warnings):
          entries:  正常にパース・前 validate を通過した `.claude/` 相対 POSIX パス文字列のリスト
                    （順序保持 dedupe 済み、絶対パス・空行・コメントを除外）
          warnings: パース時点で検出した「不正行・無視理由」の人間可読メッセージ
                    （`.claude/` プレフィックス禁止 / BOM 検出 / 文字列レベル不正など）
    Notes:
        - ファイル不在時は ([], []) を返す（後方互換: deletions.txt 未配布の wheel でも動く）
        - 読み込み失敗（OSError）は ([], [warning]) を返し処理続行
        - 本関数はファイルシステムを変更しない（読み取り専用）
    """
    deletions_file = template_dir / "deletions.txt"
    if not deletions_file.exists():
        return [], []

    try:
        raw = deletions_file.read_bytes()
    except OSError as exc:
        return [], [f"deletions.txt: failed to read: {exc}"]

    # BOM チェック
    if raw.startswith(b"\xef\xbb\xbf"):
        return [], ["deletions.txt: UTF-8 BOM detected; entire file ignored (re-save without BOM)"]

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        return [], [f"deletions.txt: UTF-8 decode error: {exc}"]

    warnings: list[str] = []
    seen: dict[str, None] = {}

    for line in text.splitlines():
        stripped = line.strip()

        # 空行・コメント行をスキップ
        if not stripped or stripped.startswith("#"):
            continue

        # 文字列レベルの事前バリデーション（_validate_deletion_path と重複するが、
        # ロード段階で警告を明示するため再チェック）
        # 絶対パス
        if stripped.startswith("/"):
            warnings.append(f"absolute path not allowed: {stripped}")
            continue
        # home-relative
        if stripped.startswith("~"):
            warnings.append(f"home-relative path not allowed: {stripped}")
            continue
        # バックスラッシュ
        if "\\" in stripped:
            warnings.append(f"backslash in path not allowed: {stripped}")
            continue
        # Windows ドライブレター
        if re.match(r"^[A-Za-z]:", stripped):
            warnings.append(f"drive letter not allowed: {stripped}")
            continue
        # .claude/ プレフィックス禁止
        if stripped.startswith(".claude/"):
            warnings.append(f"do not prefix with .claude/: {stripped}")
            continue
        # .. / . 含み
        # step 7 (parts チェック) の前段。PurePosixPath 正規化前に文字列レベルで弾く。
        # 注意: PurePosixPath('./foo').parts は ('foo',) と正規化されるため文字列チェックを先に行う
        if stripped.startswith("./") or stripped.startswith("../"):
            warnings.append(f"relative-traversal path not allowed: {stripped}")
            continue
        if any(part in {".", ".."} for part in PurePosixPath(stripped).parts):
            warnings.append(f"relative-traversal path not allowed: {stripped}")
            continue

        # ANSI エスケープシーケンス検出 → warning + skip
        if _ANSI_ESCAPE_RE.search(stripped):
            warnings.append(f"ANSI escape sequence not allowed: {stripped!r}")
            continue

        # 順序保持 dedupe
        if stripped not in seen:
            seen[stripped] = None

    return list(seen.keys()), warnings


def _validate_deletion_path(rel: str, claude_root: Path) -> tuple[Path | None, str | None]:
    """1 エントリのセーフガードを実行し、削除可能な絶対 Path を返す。

    Args:
        rel:         deletions.txt から読んだ `.claude/` 相対 POSIX パス
        claude_root: 利用先プロジェクトの `.claude/` の resolve 済み絶対パス
    Returns:
        (resolved_path, warning):
          resolved_path: 安全に削除可能と判定された絶対 Path。不正・対象外なら None
          warning: 不正検出時の理由メッセージ（人間可読、削除レポートの一部として stdout 出力用）。
                   正常時は None。「ファイル不在（=既に削除済み）」は warning ではなく
                   呼び出し側で「skipped (already absent)」として処理する

    セーフガード順序（15 段）:
      1. 空文字列 / 空白のみ
      2. 文字列レベル: 先頭 /
      3. 文字列レベル: 先頭 ~
      4. 文字列レベル: バックスラッシュ含み
      5. 文字列レベル: Windows ドライブレター
      6. 文字列レベル: .claude/ プレフィックス禁止
      7. パーツレベル: . / .. 含み
      8. Path.is_symlink() で symlink 拒否（resolve 前の candidate に対して）
         ※ resolve() 後は実体先を指すため is_symlink() が常に False になる
      9. Path.resolve() で実体解決
      10. claude_root in resolved.parents で範囲確認
      11. resolved == claude_root 拒否（step 10 と統合）
      12. deletions.txt 自己削除保護
      13. init-only ファイル保護（利用先ユーザーが育てた内容を守る）
      14. Path.is_dir() でディレクトリ拒否
      15. Path.is_file() で実在確認（not file → None, None → absent として処理）

    Notes on step 13 (init-only):
      - 判定は `resolved.relative_to(claude_root).as_posix()` で正規化した
        相対 POSIX パスに対して行われるため、二重スラッシュ・末尾スラッシュなどの
        表記ゆれは自動的に正規化される
      - 大小文字の違いは新設の成分正規化（各パート に `.lower().rstrip('. ')` 適用）
        で対応され、全 OS で保護される（従来は `resolve()` による実体ケース正準化に
        依存すると書かれていたが、実体がない場合は `resolve()` はケース正準化を
        行わないため、全 OS 対応には成分正規化が必須）
      - 成分正規化では空文字成分も保持する（除去すると別実体が過剰保護で
        同じパターンにマッチするリスク）。`resolved` が `.` / `..` を既に解決済み
        なので迂回リスクなし
      - Unicode 正規化形（macOS の NFD など）は `.lower()` では畳まれないため、
        INIT_ONLY_PATTERNS に非 ASCII 名を追加した場合は本方式では保護できない
        という制限あり
      - `relative_to()` が失敗しないのは step 10 で `claude_root in
        resolved.parents` の check を先行させているため
    """
    # 1. 空文字列 / 空白のみ
    if not rel.strip():
        return None, "empty path"

    # 2. 先頭 /（絶対パス）
    if rel.startswith("/"):
        return None, f"absolute path not allowed: {rel}"

    # 3. 先頭 ~（home-relative）
    if rel.startswith("~"):
        return None, f"home-relative path not allowed: {rel}"

    # 4. バックスラッシュ含み
    if "\\" in rel:
        return None, f"backslash in path not allowed: {rel}"

    # 5. Windows ドライブレター
    if re.match(r"^[A-Za-z]:", rel):
        return None, f"drive letter not allowed: {rel}"

    # 6. .claude/ プレフィックス禁止
    if rel.startswith(".claude/"):
        return None, f"do not prefix with .claude/: {rel}"

    # 7. パーツレベル: . / .. 含み
    # step 7 の正規化に依存しないための先行チェック:
    # PurePosixPath('./foo').parts は ('foo',) と正規化されるため、
    # 文字列レベルで './' / '../' を先にチェックする
    if rel.startswith("./") or rel.startswith("../"):
        return None, f"relative-traversal path not allowed: {rel}"
    try:
        parts = PurePosixPath(rel).parts
    except Exception:
        return None, f"invalid path: {rel}"
    if any(part in {".", ".."} for part in parts):
        return None, f"relative-traversal path not allowed: {rel}"

    # candidate を Path 化
    candidate = claude_root / rel

    # 8. symlink チェック（resolve() 前の candidate に対して）
    # ※ resolve() 後は実体先を指すため is_symlink() が常に False になる
    if candidate.is_symlink():
        return None, f"symlink not allowed: {rel}"

    # 9. resolve() で実体解決
    try:
        resolved = candidate.resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        return None, f"cannot resolve: {rel}: {exc}"

    # 10/11. claude_root 配下かつ claude_root 自身でないことを確認
    if resolved == claude_root or claude_root not in resolved.parents:
        return None, f"path escapes .claude/: {rel}"

    # 12. deletions.txt 自己削除保護
    if resolved == claude_root / "deletions.txt":
        return None, "deletions.txt itself cannot be deleted (self-referencing guard)"

    # 13. init-only ファイル保護（利用先ユーザーが育てた内容を守る）
    # step 10/11/12 と同様に resolved から相対 POSIX パスを導出して比較する。
    # さらに各パス成分を正規化して大小文字・末尾ドット/スペースを除去
    # （`resolved` ベースなので二重スラッシュ・末尾スラッシュは既に解決済み）。
    try:
        rel_posix = resolved.relative_to(claude_root).as_posix()
        # 各成分に .lower().rstrip('. ') を適用（.claude/hooks/_hook_utils.norm_component と同一ロジック）。
        # 空成分も保持する（除去すると別実体が同じパターンで過剰保護になる）。
        # resolved は . / .. を既に解決済みなので迂回リスクなし
        normalized_rel = "/".join(  # nul-boundary: allow(パス区切りの再結合。fnmatch へ渡す FS 表記の "/" であり、内部で再パースする機械可読な行集合ではない)
            part.lower().rstrip('. ') for part in rel_posix.split("/")
        )
    except ValueError:
        # step 10 で済み check 済みのため通常到達しない
        return None, f"path escapes .claude/: {rel}"
    if is_init_only(normalized_rel):
        return None, f"init-only file cannot be deleted: {normalized_rel}"

    # 14. ディレクトリ拒否
    if resolved.is_dir():
        return None, f"directory deletion not supported: {rel}"

    # 15. ファイル実在確認（不在は warning なし）
    if not resolved.is_file():
        return None, None  # absent として処理

    return resolved, None


def _apply_deletions(
    entries: list[str],
    claude_root: Path,
    *,
    dry_run: bool,
    assume_yes: bool,
) -> dict[str, Any]:
    """deletions.txt のエントリ群に基づいて削除を実施（または予告）する。

    Args:
        entries:     `_load_deletions()` が返した検証前のパスリスト
        claude_root: 利用先 `.claude/` の resolve 済み絶対パス
        dry_run:     True なら予告のみ・ファイルシステム変更なし
        assume_yes:  True ならプロンプトをスキップして削除実行
    Returns:
        {
          "to_delete":  list[str]  # 候補表示用（rel path）
          "deleted":    list[str]  # 実際に削除したファイルの rel path
          "absent":     list[str]  # 既に存在しないファイル
          "errors":     list[str]  # 削除失敗（OSError 等）
          "warnings":   list[str]  # セーフガードで弾かれたエントリの理由
          "cancelled":  bool       # プロンプトで N が選ばれた場合 True
        }
    """
    result: dict[str, Any] = {
        "to_delete": [],
        "deleted": [],
        "absent": [],
        "errors": [],
        "warnings": [],
        "cancelled": False,
    }

    candidates: list[tuple[str, Path]] = []  # (rel, resolved)

    for rel in entries:
        resolved, warning = _validate_deletion_path(rel, claude_root)
        if warning is not None:
            result["warnings"].append(warning)
        elif resolved is None:
            # is_file() が False（ファイル不在）
            result["absent"].append(rel)
        else:
            candidates.append((rel, resolved))
            result["to_delete"].append(rel)

    # dry_run: 予告のみ
    if dry_run:
        return result

    # 削除候補なし
    if not candidates:
        return result

    # プロンプト前に候補一覧を表示（キャンセル後も見えるように先行表示）
    header = _color(
        f"deletions: {len(candidates)} file(s) will be removed:",
        "\033[33m",
    )
    print(header)
    for rel, _ in candidates:
        print(_bullet_line(rel))

    # プロンプト（assume_yes でなければ）
    if not assume_yes:
        try:
            answer = input("Proceed with deletion? [y/N]: ").strip().lower()
        except EOFError:
            answer = ""  # 非対話環境では N 扱い（誤削除防止）
        if answer not in ("y", "yes"):
            result["cancelled"] = True
            return result

    # 削除実行
    for rel, resolved in candidates:
        try:
            resolved.unlink()
            result["deleted"].append(rel)
        except OSError as exc:
            result["errors"].append(f"{rel}: {exc.strerror}")

    return result


def _bullet_line(text: str) -> str:
    """外部由来の文字列 1 件を、無害化した箇条の 1 行にする（deletions の一覧の唯一の組み立て）。"""
    return f"  - {sanitize_terminal_line(text)}"


def _format_deletion_details(result: dict[str, Any]) -> list[str]:
    """absent / errors / warnings の詳細行を組み立てる（唯一の出力経路）。

    dry-run・通常実行の別を引数に取らない。状態による出し分けを持たないことが
    この関数の契約であり、呼び出し側は結果を無条件に連結する。
    各要素の本文は sanitize_terminal_line を通す（ADR-8）。
    """
    lines: list[str] = []

    absent = result["absent"]
    errors = result["errors"]
    warnings = result["warnings"]

    if absent:
        lines.append(f"deletions: {len(absent)} already absent:")
        for rel in absent:
            lines.append(_bullet_line(rel))
    if errors:
        lines.append(_color(f"deletions: {len(errors)} error(s):", "\033[31m"))
        for e in errors:
            lines.append(_bullet_line(e))
    if warnings:
        lines.append(_color(f"deletions: {len(warnings)} warning(s):", "\033[33m"))
        for w in warnings:
            lines.append(_bullet_line(w))

    return lines


def _format_deletion_summary(result: dict[str, Any]) -> str:
    """通常実行の状態行に出すサマリ 1 行を組み立てる。

    `_format_deletion_report` の行数を抑えるための抽出であり、文言・色・書式は
    抽出前と同一。件数のみを見るため詳細一覧は組み立てない（詳細は
    `_format_deletion_details` の担当）。
    """
    deleted_count = _color(f"{len(result['deleted'])} deleted", "\033[32m")
    error_count = len(result["errors"])
    error_str = (
        _color(f"{error_count} error(s)", "\033[31m")
        if error_count > 0
        else f"{error_count} errors"
    )
    absent_count = len(result["absent"])
    warn_count = len(result["warnings"])
    warn_str = (
        _color(f"{warn_count} warning(s)", "\033[33m")
        if warn_count > 0
        else f"{warn_count} warning(s)"
    )
    return (
        f"deletions: {deleted_count}, {absent_count} absent,"
        f" {error_str}, {warn_str}"
    )


def _format_deletion_report(result: dict[str, Any], *, dry_run: bool, assume_yes: bool = False) -> str:
    """`_apply_deletions()` の戻り値を人間可読な stdout テキストに整形する。

    Args:
        result:     `_apply_deletions()` の戻り値 dict
        dry_run:    True なら dry-run 出力フォーマット
        assume_yes: True かつ通常実行の場合、`(--yes: skipping prompt)` を出力

    構成は 3 段（(1) 状態行 / (2) 詳細 / (3) 締め）に固定する。前提は以下:

    - サマリ行の条件は `any_info`（to_delete / deleted / absent / errors / warnings の
      5 要素すべてを見る）であるため、「`deleted` が非空なら `to_delete` も非空」といった
      `_apply_deletions` 側の不変則に依存しない
    - 状態行の条件と締めの条件は相補的であり、通常実行では必ず状態行が 1 本出る。
      締めの `not cancelled` が `cancelled` 行との同時出力を構造的に排除する
    - 詳細（absent / errors / warnings）は `_format_deletion_details` が
      唯一の出力経路である。ここでは分岐を持たせず無条件に連結する。
      状態分岐の中で詳細を出す実装を再び足してはならない（本欠陥の再発経路）
    """
    lines: list[str] = []

    to_delete = result["to_delete"]
    deleted = result["deleted"]
    absent = result["absent"]
    errors = result["errors"]
    warnings = result["warnings"]
    cancelled = result["cancelled"]

    any_info = bool(to_delete or deleted or absent or errors or warnings)

    # --- (1) 状態行 ─ 経路・状態ごとに異なるのはここだけ ---
    if dry_run:
        if to_delete:
            header = _color(
                f"deletions: {len(to_delete)} file(s) would be removed:",
                "\033[33m",
            )
            lines.append(header)
            for rel in to_delete:
                # rel は deletions.txt 由来の外部文字列。_validate_deletion_path は
                # パスの安全性しか検査せず、_load_deletions の ANSI 検査も CSI 形式
                # のみを弾くため、OSC / bare ESC / BS / BEL は生き残り得る（ADR-8 改訂 6）。
                lines.append(_bullet_line(rel))
    else:
        # 候補一覧は _apply_deletions() 内でプロンプト前に表示済み。
        # assume_yes の場合はプロンプトスキップを明示する。
        # NOTE: assume_yes=True のとき _apply_deletions は input() を呼ばないため
        # cancelled は常に False。`not cancelled` 条件は意図的な防御（assume_yes 時に
        # 別経路で cancel が発生する将来拡張への保険）
        if to_delete and not cancelled and assume_yes:
            lines.append("(--yes: skipping prompt)")

        if cancelled:
            lines.append("deletions: cancelled by user (no files removed)")
        elif any_info:
            lines.append(_format_deletion_summary(result))

    # --- (2) 詳細 ─ 単一・無条件。分岐を持たない ---
    lines.extend(_format_deletion_details(result))

    # --- (3) 締め ---
    if not any_info and not cancelled:
        lines.append("deletions: nothing to delete")
    elif dry_run:
        lines.append("(dry-run: no files were modified)")

    return "\n".join(lines)  # nul-boundary: allow(c3 update のサマリ表示テキスト。表示専用で再パースしない)


def _walk_diff(template: Path, dest: Path):
    """Yield (action, absolute_dest_path) tuples for files that differ.

    Only ``add`` and ``update`` are emitted; we never delete files in dest.
    Personal/working files (per ``c3._excludes``) are skipped both as bundle
    sources and as overwrite targets.

    Init-only files (``INIT_ONLY_PATTERNS``) are placed when absent but never
    overwritten: the destination copy is user-owned once it exists (e.g. the
    promoted-rules index that ``/promote-pattern`` appends to, or the shipped
    ``.gitignore`` a project may add its own exclusions to).
    """
    for src_file in _iter_files(template):
        rel = src_file.relative_to(template)
        rel_posix = rel.as_posix()
        if should_skip(rel_posix):
            continue
        target = dest / rel
        if not target.exists():
            yield "add", target
        elif is_init_only(rel_posix):
            continue
        elif not filecmp.cmp(src_file, target, shallow=False):
            yield "update", target


def _iter_files(root: Path):
    for entry in root.iterdir():
        if entry.is_dir():
            yield from _iter_files(entry)
        elif entry.is_file():
            yield entry
