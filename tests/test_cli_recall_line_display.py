"""`c3 recall` の出力: データは生のまま保ち、端末への出口（JSON の直列化・人間向けの描画）で無害化する。

- `c3 recall search`: `_filter_hits` は値を変えない。`--json` の hit（path・source_type・
  chunk_label・snippet）は索引の値と完全に一致し（`json.loads` で読み戻した値）、端末に出る
  JSON の文字列には生の制御文字が無い。人間向け（`_print_search_human`）では path・
  source_type・chunk_label は 1 行向け、snippet は複数行向けで無害化される。
- `c3 recall stats`: `--json` は meta.json 由来の値を保ち、JSON の文字列に生の制御文字が無い。
  人間向けは index_path・rebuilt_at・model・dim が 1 行向けで無害化される。
- 失敗の行（`{exc}` を出す行）に、例外の文面に入った外部由来の制御文字・改行が生で出ない。

JSON の文字列を数えるときは、indent の構造の改行（LF）を除く（JSON の文字列の中の LF は
json が `\\n` にエスケープする）。
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import pytest

from c3 import cli_recall
from c3.recall_index import ChunkRecord

# LF 以外の制御・不可視文字（CR・タブ・C0・C1・ゼロ幅・行区切り・双方向制御・BOM）。
_BAD_CHARS_RE = re.compile(
    "[\x00-\x09\x0b-\x1f\x7f-\x9f\u200b-\u200f\u2028\u2029\u202a-\u202e\u2066-\u2069\ufeff]"
)

_EVIL = "x\r\nFAKE-ROW\x1b[31m\x9b31m\u202eevil\u200b\u2028tail\ttab"


def _record(**over) -> ChunkRecord:
    fields = {
        "source_type": "report",
        "path": "a/b.md",
        "chunk_id": "label",
        "snippet": "body",
        "mtime": 0.0,
    }
    fields.update(over)
    return ChunkRecord(**fields)


def _hits(**over) -> list[dict]:
    return cli_recall._filter_hits(
        [(1, 0.1, _record(**over))], source_filter="all", min_score=0.0, top=5
    )


def _raw_hit(**over) -> dict:
    """索引の値のまま（無害化されていない）hit。人間向けの描画が自分で無害化することを測る。"""
    hit = {
        "chunk_id": 1,
        "score": 0.9,
        "distance": 0.1,
        "source_type": "report",
        "path": "a/b.md",
        "chunk_label": "label",
        "snippet": "body",
    }
    hit.update(over)
    return hit


def _assert_no_raw_controls(text: str, what: str) -> None:
    bad = _BAD_CHARS_RE.findall(text)
    assert not bad, f"{what}: 生の制御・不可視文字が出ている: {[hex(ord(c)) for c in bad]}"


def _assert_no_fake_row(text: str, what: str) -> None:
    fake = [ln for ln in text.splitlines() if ln.lstrip().startswith("FAKE-ROW")]
    assert not fake, f"{what}: 偽の行が現れている: {fake}"


# ---------------------------------------------------------------------------
# search: データの層は値を変えない・JSON は値を保ち生の制御文字を出さない
# ---------------------------------------------------------------------------

def test_filter_hits_does_not_alter_values():
    """`_filter_hits` は索引の値を書き換えない（無害化は出口で行う）。"""
    (hit,) = _hits(
        path="p" + _EVIL, source_type="s" + _EVIL, chunk_id="l" + _EVIL,
        snippet="body\n" + _EVIL,
    )
    assert hit["path"] == "p" + _EVIL
    assert hit["source_type"] == "s" + _EVIL
    assert hit["chunk_label"] == "l" + _EVIL
    assert hit["snippet"] == "body\n" + _EVIL


def test_search_json_keeps_values_and_emits_no_raw_controls(capsys):
    """--json: json.loads した値は元の値と完全に一致し、端末に出る文字列に生の制御文字が無い。"""
    snippet = "line1\n" + _EVIL
    hits = _hits(path="p" + _EVIL, source_type="s" + _EVIL, chunk_id="l" + _EVIL, snippet=snippet)
    cli_recall._print_search_json("q" + _EVIL, hits)
    out = capsys.readouterr().out
    _assert_no_raw_controls(out, "search --json")
    payload = json.loads(out)
    (hit,) = payload["hits"]
    assert hit["path"] == "p" + _EVIL
    assert hit["source_type"] == "s" + _EVIL
    assert hit["chunk_label"] == "l" + _EVIL
    assert hit["snippet"] == snippet
    assert payload["query"] == "q" + _EVIL


class _FakeSearchIndex:
    """`RecallIndex` の代わり。索引の中身（raw_hits）と load の失敗を差し替える。"""

    raw_hits: list = []
    load_error: Exception | None = None

    def __init__(self, **kwargs) -> None:
        pass

    def load(self) -> bool:
        if _FakeSearchIndex.load_error is not None:
            raise _FakeSearchIndex.load_error
        return True

    def search(self, vec, top_k):
        return list(_FakeSearchIndex.raw_hits)


class _FakeEmbedder:
    model_name = "fake"
    dim = 3

    def embed_query(self, text):
        return [1.0, 0.0, 0.0]


def _search_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, records=(), load_error=None):
    repo = tmp_path / "repo"
    state = repo / ".claude" / "state"
    state.mkdir(parents=True)
    (state / "recall.hnsw").write_bytes(b"x")
    (state / "recall_meta.json").write_text("{}", encoding="utf-8")
    _FakeSearchIndex.raw_hits = [(i, 0.1, rec) for i, rec in enumerate(records, start=1)]
    _FakeSearchIndex.load_error = load_error
    monkeypatch.setattr(cli_recall, "_build_embedder_or_report_error", lambda: _FakeEmbedder())
    monkeypatch.setattr(cli_recall, "RecallIndex", _FakeSearchIndex)
    monkeypatch.setattr(cli_recall, "warn_if_stale", lambda *a, **k: None)
    monkeypatch.setenv("NO_COLOR", "1")
    return repo


def _search_args(repo: Path, *, as_json: bool) -> argparse.Namespace:
    return argparse.Namespace(
        recall_command="search", query="q", top=5, source="all", min_score=0.0,
        json=as_json, target=repo,
    )


def test_search_command_json_values_match_the_index(tmp_path, monkeypatch, capsys):
    """c3 recall search --json（実際の入口）: hit の値は索引の値と完全に一致し、生の制御文字が無い。"""
    rec = _record(
        path="p" + _EVIL, source_type="s" + _EVIL, chunk_id="l" + _EVIL, snippet="a\n" + _EVIL
    )
    repo = _search_repo(tmp_path, monkeypatch, records=[rec])
    assert cli_recall.handle(_search_args(repo, as_json=True)) == 0
    out = capsys.readouterr().out
    _assert_no_raw_controls(out, "c3 recall search --json")
    (hit,) = json.loads(out)["hits"]
    assert hit["path"] == rec.path
    assert hit["source_type"] == rec.source_type
    assert hit["chunk_label"] == rec.chunk_id
    assert hit["snippet"] == rec.snippet


def test_search_command_human_emits_no_raw_controls_and_no_fake_row(
    tmp_path, monkeypatch, capsys
):
    """c3 recall search（人間向け・実際の入口）: 索引の値が細工されていても生の制御文字・偽の行が出ない。"""
    rec = _record(
        path="p" + _EVIL, source_type="s" + _EVIL, chunk_id="l" + _EVIL,
        # snippet は複数行の欄: LF とタブは残る。ここでは LF・タブ以外の制御文字だけを入れる
        # （LF で始まる行は snippet の正当な改行なので、偽の行の検査の対象にしない）。
        snippet="first\r\nsecond\x1b[31m\x9b31m\u202eevil\u200b\u2028tail",
    )
    repo = _search_repo(tmp_path, monkeypatch, records=[rec])
    assert cli_recall.handle(_search_args(repo, as_json=False)) == 0
    out = capsys.readouterr().out
    assert "first" in out and "evil" in out, f"描画が空振り: {out!r}"
    _assert_no_raw_controls(out, "c3 recall search")
    _assert_no_fake_row(out, "c3 recall search")


def test_human_line_fields_are_sanitized_at_render(capsys, monkeypatch):
    """人間向けの描画: 値が無害化されていない hit でも、path・source_type・chunk_label に
    生の制御文字・偽の行が出ない。"""
    monkeypatch.setenv("NO_COLOR", "1")
    hit = _raw_hit(path="p" + _EVIL, source_type="s" + _EVIL, chunk_label="l" + _EVIL)
    cli_recall._print_search_human("q", [hit])
    out = capsys.readouterr().out
    assert "evil" in out, f"描画が空振り: {out!r}"
    _assert_no_raw_controls(out, "人間向けの描画")
    _assert_no_fake_row(out, "人間向けの描画")


def test_human_snippet_has_no_cr_but_keeps_line_breaks(capsys, monkeypatch):
    """snippet は複数行の欄: CR・制御文字は生で出ず、LF は改行として残る。"""
    monkeypatch.setenv("NO_COLOR", "1")
    hit = _raw_hit(snippet="first\r\nsecond\rthird\x1b[31m\x9b")
    cli_recall._print_search_human("q", [hit])
    out = capsys.readouterr().out
    assert "\r" not in out, f"CR が生で出ている: {out!r}"
    _assert_no_raw_controls(out, "snippet")
    assert "first\n    second" in out, f"LF が改行として残っていない: {out!r}"


# ---------------------------------------------------------------------------
# stats
# ---------------------------------------------------------------------------

def _write_meta(repo: Path, **over) -> None:
    payload = {
        "model": "m",
        "dim": 4,
        "created_at": "2026-01-01T00:00:00",
        "rebuilt_at": "2026-01-02T00:00:00",
        "chunks": {},
    }
    payload.update(over)
    meta = repo / ".claude" / "state" / "recall_meta.json"
    meta.parent.mkdir(parents=True, exist_ok=True)
    meta.write_text(json.dumps(payload), encoding="utf-8")


def _stats_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / ".claude").mkdir(parents=True)
    return repo


def test_stats_json_keeps_meta_values_and_emits_no_raw_controls(tmp_path, capsys):
    """stats --json: meta.json 由来の値は値として保たれ、端末に出る文字列に生の制御文字が無い。"""
    repo = _stats_repo(tmp_path)
    _write_meta(
        repo,
        model="m" + _EVIL,
        rebuilt_at="r" + _EVIL,
        created_at="c" + _EVIL,
        chunks={"1": {"source_type": "s" + _EVIL}, "2": {"source_type": "s" + _EVIL}},
    )
    rc = cli_recall.handle(argparse.Namespace(recall_command="stats", json=True, target=repo))
    assert rc == 0
    out = capsys.readouterr().out
    _assert_no_raw_controls(out, "stats --json")
    payload = json.loads(out)
    assert payload["model"] == "m" + _EVIL
    assert payload["rebuilt_at"] == "r" + _EVIL
    assert payload["created_at"] == "c" + _EVIL
    assert payload["by_source"] == {"s" + _EVIL: 2}


def test_stats_human_line_fields_are_sanitized(tmp_path, capsys, monkeypatch):
    """recall stats の人間向け出力: rebuilt_at・model に生の制御・不可視文字・偽の行が出ない。"""
    monkeypatch.setenv("NO_COLOR", "1")
    repo = _stats_repo(tmp_path)
    _write_meta(repo, model="m" + _EVIL, rebuilt_at="t" + _EVIL)
    rc = cli_recall.handle(
        argparse.Namespace(recall_command="stats", json=False, target=repo)
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "Embedding model: m" in out, f"描画が空振り: {out!r}"
    _assert_no_raw_controls(out, "stats")
    _assert_no_fake_row(out, "stats")


def _stats_dict(**over) -> dict:
    stats = {
        "total_chunks": 0,
        "by_source": {},
        "model": "m",
        "dim": 4,
        "created_at": None,
        "rebuilt_at": "t",
        "index_path": "/idx",
        "index_size_bytes": 0,
    }
    stats.update(over)
    return stats


def test_stats_human_index_path_is_sanitized(capsys, monkeypatch):
    """recall stats の人間向け出力: index_path に生の制御・不可視文字・偽の行が出ない。

    index_path は実ファイルシステムの名前に由来し、Windows ではタブ・ESC を含む名前の
    ディレクトリを作れないため、統計の値を直接与えて表示を測る。
    """
    monkeypatch.setenv("NO_COLOR", "1")
    cli_recall._print_stats_human(_stats_dict(index_path="/idx" + _EVIL))
    out = capsys.readouterr().out
    assert "Index file: /idx" in out
    _assert_no_raw_controls(out, "stats の index_path")
    _assert_no_fake_row(out, "stats の index_path")


def test_stats_human_dim_is_sanitized(capsys, monkeypatch):
    """recall stats の人間向け出力: meta.json 由来の dim に生の制御・不可視文字・偽の行が出ない。"""
    monkeypatch.setenv("NO_COLOR", "1")
    cli_recall._print_stats_human(_stats_dict(dim="4" + _EVIL))
    out = capsys.readouterr().out
    assert "Embedding model: m (4" in out, f"描画が空振り: {out!r}"
    _assert_no_raw_controls(out, "stats の dim")
    _assert_no_fake_row(out, "stats の dim")


# ---------------------------------------------------------------------------
# 失敗の行（`{exc}` を出す行）
# ---------------------------------------------------------------------------

_EVIL_EXC = "boom\r\nFAKE-ROW\x1b[31m\x9b31m\u202eevil\u200b\u2028tail"


def _assert_failure_line_clean(err: str, what: str) -> None:
    assert "boom" in err, f"{what}: 失敗の行が出ていない: {err!r}"
    _assert_no_raw_controls(err, what)
    _assert_no_fake_row(err, what)


def test_failure_line_search_load_error_is_one_line(tmp_path, monkeypatch, capsys):
    repo = _search_repo(tmp_path, monkeypatch, load_error=RuntimeError(_EVIL_EXC))
    assert cli_recall.handle(_search_args(repo, as_json=False)) == 1
    _assert_failure_line_clean(capsys.readouterr().err, "search の load 失敗")


def test_failure_line_stats_cannot_read_meta_is_one_line(tmp_path, monkeypatch, capsys):
    repo = _stats_repo(tmp_path)
    _write_meta(repo)
    original = Path.read_text

    def fake_read_text(self, *args, **kwargs):
        if self.name == "recall_meta.json":
            raise OSError(_EVIL_EXC)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", fake_read_text)
    rc = cli_recall.handle(argparse.Namespace(recall_command="stats", json=False, target=repo))
    assert rc == 1
    _assert_failure_line_clean(capsys.readouterr().err, "stats の meta 読み込み失敗")


def test_failure_line_embedding_model_load_error_is_one_line(monkeypatch, capsys):
    import c3.embedding as embedding  # noqa: PLC0415

    class _Boom:
        def __init__(self):
            raise Exception(_EVIL_EXC)

    monkeypatch.setattr(embedding, "FastEmbedBackend", _Boom)
    assert cli_recall._build_embedder_or_report_error() is None
    _assert_failure_line_clean(capsys.readouterr().err, "モデル読み込み失敗")


def test_failure_line_missing_dependency_detail_is_one_line(monkeypatch, capsys):
    import c3.embedding as embedding  # noqa: PLC0415

    class _Missing:
        def __init__(self):
            raise ImportError(_EVIL_EXC)

    monkeypatch.setattr(embedding, "FastEmbedBackend", _Missing)
    assert cli_recall._build_embedder_or_report_error() is None
    _assert_failure_line_clean(capsys.readouterr().err, "依存の欠落の detail")


# ---------------------------------------------------------------------------
# 対照（Red の時点で緑になるのが正しい）
# ---------------------------------------------------------------------------

def test_control_normal_hit_prints_fields(capsys, monkeypatch):
    """対照: 通常の値はそのまま出る（日本語の path を含む）。"""
    monkeypatch.setenv("NO_COLOR", "1")
    cli_recall._print_search_human("q", _hits(path="日本語/b.md"))
    out = capsys.readouterr().out
    assert "日本語/b.md" in out and "report" in out and "label" in out


def test_control_normal_json_values_unchanged(capsys):
    """対照: 通常の値は --json でもそのまま出る。"""
    cli_recall._print_search_json("q", _hits(path="日本語/b.md"))
    (hit,) = json.loads(capsys.readouterr().out)["hits"]
    assert (hit["path"], hit["source_type"], hit["chunk_label"]) == ("日本語/b.md", "report", "label")


@pytest.mark.parametrize("field", ["rebuilt_at", "model"])
def test_control_stats_normal_values_unchanged(tmp_path, capsys, monkeypatch, field):
    """対照: 通常の rebuilt_at・model は stats の人間向け出力でそのまま出る。"""
    monkeypatch.setenv("NO_COLOR", "1")
    repo = _stats_repo(tmp_path)
    _write_meta(repo, **{field: "normal-value-1"})
    cli_recall.handle(argparse.Namespace(recall_command="stats", json=False, target=repo))
    assert "normal-value-1" in capsys.readouterr().out


def test_control_stats_json_normal_values_unchanged(tmp_path, capsys):
    """対照: 通常の meta の値は stats --json でそのまま出る。"""
    repo = _stats_repo(tmp_path)
    _write_meta(repo, model="日本語モデル")
    cli_recall.handle(argparse.Namespace(recall_command="stats", json=True, target=repo))
    assert json.loads(capsys.readouterr().out)["model"] == "日本語モデル"
