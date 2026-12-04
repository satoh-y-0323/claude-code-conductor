"""``c3 recall`` - semantic memory search across sessions, reports, and patterns.

Subcommands:

* ``c3 recall search <query>`` — query the numpy cosine index for relevant chunks.
* ``c3 recall rebuild`` — re-embed every source file and rewrite the index.
* ``c3 recall stats`` — report what's in the index.

The heavy dependency (``fastembed``) is imported lazily inside the handlers
so that ``c3 --help`` and unrelated subcommands stay fast even when the
embedding model has not yet been downloaded. ``numpy`` is imported eagerly
at module level (``import numpy as np`` in ``recall_index.py``) and is
always available when this module is loaded.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, Sequence

if TYPE_CHECKING:
    from c3.embedding import Embedder

from c3._terminal import (
    dumps_terminal_json,
    sanitize_terminal_line,
    sanitize_terminal_text,
    supports_color,
)
from c3.paths import claude_root_for
from c3.recall_index import (
    ChunkRecord,
    RecallIndex,
    SourceChunk,
    collect_sources,
    content_hash,
    default_index_paths,
    snippet_of,
    warn_if_stale,
)

_SOURCE_CHOICES = ("all", "sessions", "agent-memory", "reports", "patterns")
_DEFAULT_TOP = 5
# Practical threshold determined by E2E testing on the C3 distribution
# repository: 0.3 surfaces useful matches (e.g. similar incident reports
# with score ~0.43-0.63) without producing noise. Users can raise it
# with ``--min-score 0.5`` when they only want strong matches.
_DEFAULT_MIN_SCORE = 0.3

# ANSI SGR — guarded with supports_color()
_ANSI_BOLD = "\033[1m"
_ANSI_DIM = "\033[2m"
_ANSI_RESET = "\033[0m"


def _add_target_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--target",
        type=Path,
        default=None,
        help="Project root containing .claude/ (default: walk up from cwd)",
    )


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "recall",
        help="Search semantic memory across sessions, reports, and patterns",
        description=(
            "Semantic search over .claude/memory/sessions, .claude/agent-memory, "
            ".claude/reports/archive, and .claude/memory/patterns.json. "
            "Run `c3 recall rebuild` once before the first search."
        ),
    )
    recall_sub = parser.add_subparsers(dest="recall_command", metavar="<subcommand>")
    recall_sub.required = True

    p_search = recall_sub.add_parser("search", help="Run a semantic search")
    p_search.add_argument("query", help="The natural-language query (Japanese OK)")
    p_search.add_argument(
        "--top",
        type=int,
        default=_DEFAULT_TOP,
        help=f"Maximum number of hits to return (default: {_DEFAULT_TOP})",
    )
    p_search.add_argument(
        "--source",
        choices=_SOURCE_CHOICES,
        default="all",
        help="Restrict to a single source kind (default: all)",
    )
    p_search.add_argument(
        "--min-score",
        type=float,
        default=_DEFAULT_MIN_SCORE,
        help=(
            "Drop hits with similarity below this threshold "
            f"(default: {_DEFAULT_MIN_SCORE}). Raise to 0.5 to only see "
            "strong matches; pass 0 to disable."
        ),
    )
    p_search.add_argument(
        "--json",
        action="store_true",
        help="Print results as machine-readable JSON",
    )
    _add_target_arg(p_search)

    p_rebuild = recall_sub.add_parser("rebuild", help="Rebuild the index from disk")
    p_rebuild.add_argument(
        "--force",
        action="store_true",
        # CR-M-06: clarify that rebuild always processes all sources in the
        # current implementation (no incremental / partial update support).
        help=(
            "Force overwrite of the existing index files "
            "(rebuild always processes all sources in the current implementation)"
        ),
    )
    p_rebuild.add_argument(
        "--source",
        choices=_SOURCE_CHOICES,
        default="all",
        help="Restrict rebuild to a single source kind (default: all)",
    )
    _add_target_arg(p_rebuild)

    p_stats = recall_sub.add_parser("stats", help="Show index statistics")
    p_stats.add_argument(
        "--json",
        action="store_true",
        help="Print stats as machine-readable JSON",
    )
    _add_target_arg(p_stats)

    parser.set_defaults(handler=handle, kind="recall")


def handle(args: argparse.Namespace) -> int:
    if args.recall_command == "search":
        return _handle_search(args)
    if args.recall_command == "rebuild":
        return _handle_rebuild(args)
    if args.recall_command == "stats":
        return _handle_stats(args)
    print(f"c3 recall: unknown subcommand {args.recall_command!r}", file=sys.stderr)
    return 2


# ----- handlers -----


def _handle_search(args: argparse.Namespace) -> int:
    repo_root = _resolve_repo_root(getattr(args, "target", None))
    if repo_root is None:
        print(
            "c3 recall: no .claude/ found in this directory or its ancestors",
            file=sys.stderr,
        )
        return 1

    index_path, meta_path = default_index_paths(repo_root)
    if not meta_path.exists() or not index_path.exists():
        print(
            "c3 recall: index not found. Run `c3 recall rebuild` first.",
            file=sys.stderr,
        )
        return 1

    embedder = _build_embedder_or_report_error()
    if embedder is None:
        return 1

    index = RecallIndex(
        index_path=index_path,
        meta_path=meta_path,
        model_name=embedder.model_name,
        dim=embedder.dim,
    )
    try:
        if not index.load():
            print("c3 recall: failed to load index", file=sys.stderr)
            return 1
    except RuntimeError as exc:
        print(f"c3 recall: {sanitize_terminal_line(str(exc))}", file=sys.stderr)
        return 1

    warn_if_stale(repo_root, index_path)

    query_vec = embedder.embed_query(args.query)
    raw_hits = index.search(query_vec, top_k=max(args.top, 1) * 3)

    selected = _filter_hits(
        raw_hits,
        source_filter=args.source,
        min_score=args.min_score,
        top=args.top,
    )

    if args.json:
        _print_search_json(args.query, selected)
    else:
        _print_search_human(args.query, selected)
    return 0


def _partition_chunks_for_reuse(
    chunks: list[SourceChunk],
    old_index: RecallIndex,
) -> tuple[list[int], dict[int, list[float]], int]:
    """Partition *chunks* into embed targets and reusable vectors from *old_index*.

    Returns a triple ``(to_embed_indices, reuse_map, reused_count)`` where:

    - ``to_embed_indices``: positions in *chunks* that need fresh embedding
      (new or content-changed chunks).
    - ``reuse_map``: ``{chunk_position: vector}`` for unchanged chunks whose
      vector was successfully retrieved from *old_index*.
    - ``reused_count``: number of chunks successfully reused.

    The caller is responsible for embedding ``to_embed_indices`` and then
    assembling the final ``items`` list in original *chunks* order to keep
    ``build()`` ID assignment consistent with a full rebuild.
    """
    # Build a lookup: (source_type, path, chunk_id) -> (source_hash, int_id)
    old_key_map: dict[tuple[str, str, str], tuple[str, int]] = {}
    for id_str, rec in old_index.meta.chunks.items():
        key = (rec.source_type, rec.path, rec.chunk_id)
        old_key_map[key] = (rec.source_hash, int(id_str))

    # Partition chunks into those that need embedding and those that can be reused.
    # We fill reuse_map for unchanged slots so the final items list preserves the
    # original order — this ensures build() assigns sequential IDs identically to
    # a full rebuild (same order → same IDs → same search results).
    to_embed_indices: list[int] = []  # indices into chunks that need embedding
    reuse_map: dict[int, list[float]] = {}  # chunk index → reused vector
    reused_count = 0

    for i, src in enumerate(chunks):
        key = (src.source_type, src.path, src.chunk_id)
        new_hash = content_hash(src.content)
        if key in old_key_map:
            old_hash, old_id = old_key_map[key]
            if old_hash == new_hash:
                # Unchanged: reuse the stored vector.
                try:
                    vec = old_index.get_vector(old_id)
                    reuse_map[i] = vec
                    reused_count += 1
                    continue
                except Exception:
                    pass  # Vector retrieval failed; fall through to embed
        # New or changed chunk: needs embedding.
        to_embed_indices.append(i)

    return to_embed_indices, reuse_map, reused_count


def _handle_rebuild(args: argparse.Namespace) -> int:
    repo_root = _resolve_repo_root(getattr(args, "target", None))
    if repo_root is None:
        print(
            "c3 recall: no .claude/ found in this directory or its ancestors",
            file=sys.stderr,
        )
        return 1

    embedder = _build_embedder_or_report_error()
    if embedder is None:
        return 1

    sources = None if args.source == "all" else [args.source]
    chunks = list(collect_sources(repo_root, sources=sources))

    if not chunks:
        # CR-H-03: abort early — writing an empty index is not useful and
        # can mask misconfigured source paths.
        print(
            "c3 recall: no source files found to index. Aborting.",
            file=sys.stderr,
        )
        return 1

    index_path, meta_path = default_index_paths(repo_root)

    # ----- incremental path -----
    # Attempt to load the existing index and reuse vectors for unchanged chunks.
    # Falls back to full embed when:
    #   - --force is requested
    #   - no existing index files
    #   - load() raises RuntimeError (model/dim mismatch or corrupt meta)
    #   - any other unexpected error during load

    old_index: RecallIndex | None = None
    if not args.force and index_path.exists() and meta_path.exists():
        candidate = RecallIndex(
            index_path=index_path,
            meta_path=meta_path,
            model_name=embedder.model_name,
            dim=embedder.dim,
        )
        try:
            # [M-01] load() の戻り値を確認し、False なら増分不可として全再構築する。
            loaded = candidate.load()
            if loaded:
                old_index = candidate
            else:
                print(
                    "[recall] 既存 index を読めず増分不可・全再構築にフォールバック:"
                    " load() returned False",
                    file=sys.stderr,
                )
                old_index = None
        except Exception as exc:
            # CR-E-002/SR-R-004: log the failure reason so operators can diagnose
            # corrupt or mismatched index files. Exception message is intentionally
            # omitted (type name only) to avoid leaking internal state — consistent
            # with the SR-R-001 policy used in RecallIndex.load().
            print(
                f"[recall] 既存 index を読めず増分不可・全再構築にフォールバック: {type(exc).__name__}",
                file=sys.stderr,
            )
            old_index = None

    items: list[tuple[ChunkRecord, list[float]]] = []

    if old_index is not None:
        to_embed_indices, reuse_map, reused_count = _partition_chunks_for_reuse(
            chunks, old_index
        )

        # Embed only the changed/new chunks.
        embed_count = len(to_embed_indices)
        to_embed_contents = [chunks[i].content for i in to_embed_indices]
        if to_embed_contents:
            new_vectors = embedder.embed_passages(to_embed_contents)
        else:
            new_vectors = []

        # i is always present in embed_vec_map because it was added to
        # to_embed_indices during _partition_chunks_for_reuse — every chunk
        # not in reuse_map is guaranteed to have an entry here.
        embed_vec_map: dict[int, list[float]] = {
            idx: vec for idx, vec in zip(to_embed_indices, new_vectors)
        }

        # Build items in original chunks order to preserve ID assignment consistency.
        for i, src in enumerate(chunks):
            if i in reuse_map:
                vec = reuse_map[i]
            else:
                # Invariant: i is in to_embed_indices, so it is always present in
                # embed_vec_map. Every chunk not placed in reuse_map during
                # _partition_chunks_for_reuse was added to to_embed_indices and
                # therefore has a corresponding entry in embed_vec_map.
                vec = embed_vec_map[i]
            record = ChunkRecord(
                source_type=src.source_type,
                path=src.path,
                chunk_id=src.chunk_id,
                snippet=snippet_of(src.content),
                mtime=src.mtime,
                source_hash=content_hash(src.content),
            )
            items.append((record, vec))

        print(f"[recall] embedded {embed_count} / reused {reused_count} chunks")
    else:
        # Full embed path (--force, no prior index, or load failure).
        print(f"[recall] embedding {len(chunks)} chunks...")
        vectors = embedder.embed_passages([c.content for c in chunks]) if chunks else []
        for src, vec in zip(chunks, vectors):
            # CR-M-04 / SR-L-5: compute source_hash from the full content so that
            # identical chunks in different files produce the same hash and changed
            # content is reliably detected across rebuilds.
            record = ChunkRecord(
                source_type=src.source_type,
                path=src.path,
                chunk_id=src.chunk_id,
                snippet=snippet_of(src.content),
                mtime=src.mtime,
                source_hash=content_hash(src.content),
            )
            items.append((record, vec))

    if args.force:
        for p in (index_path, meta_path):
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass

    index = RecallIndex(
        index_path=index_path,
        meta_path=meta_path,
        model_name=embedder.model_name,
        dim=embedder.dim,
    )
    index.build(items)
    index.save()

    print(
        f"[recall] wrote {len(items)} chunks to {index_path.relative_to(repo_root).as_posix()}"
    )
    return 0


def _handle_stats(args: argparse.Namespace) -> int:
    repo_root = _resolve_repo_root(getattr(args, "target", None))
    if repo_root is None:
        print(
            "c3 recall: no .claude/ found in this directory or its ancestors",
            file=sys.stderr,
        )
        return 1

    index_path, meta_path = default_index_paths(repo_root)
    if not meta_path.exists():
        print("c3 recall: index not built yet. Run `c3 recall rebuild`.", file=sys.stderr)
        return 1

    # Read meta directly so `stats` does not require fastembed to be importable.
    try:
        payload = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(
            f"c3 recall: cannot read {sanitize_terminal_line(str(meta_path))}:"
            f" {sanitize_terminal_line(str(exc))}",
            file=sys.stderr,
        )
        return 1

    chunks = payload.get("chunks", {})
    by_source: dict[str, int] = {}
    for rec in chunks.values():
        st = rec.get("source_type", "unknown")
        by_source[st] = by_source.get(st, 0) + 1

    stats = {
        "total_chunks": len(chunks),
        "by_source": by_source,
        "model": payload.get("model"),
        "dim": payload.get("dim"),
        "created_at": payload.get("created_at"),
        "rebuilt_at": payload.get("rebuilt_at"),
        "index_path": str(index_path),
        "index_size_bytes": (
            index_path.stat().st_size if index_path.exists() else 0
        ),
    }

    if args.json:
        print(dumps_terminal_json(stats, indent=2))
        return 0

    _print_stats_human(stats)
    return 0


# ----- helpers -----


def _resolve_repo_root(target: Path | None = None) -> Path | None:
    start = (target or Path.cwd()).resolve()
    return claude_root_for(start)


def _build_embedder_or_report_error() -> "Embedder | None":
    """Instantiate FastEmbedBackend, returning ``None`` on import failure.

    Two separate try/except blocks are intentional:

    - First block: catches ``ImportError`` from ``from c3.embedding import
      FastEmbedBackend``.  This covers environments where the c3 package
      itself is partially installed or the module has a syntax error.
    - Second block: catches ``ImportError`` from ``FastEmbedBackend()``
      constructor, which triggers the lazy ``import fastembed`` inside the
      backend.  This gives a user-friendly hint to run
      ``pip install fastembed`` instead of a raw ``ModuleNotFoundError``.
      Other exceptions (network errors, model download failures) are caught
      broadly and surfaced as-is.

    CR-M-01: return type annotation added.
    CR-L-03: docstring restructured to clarify the two-block design.
    """
    try:
        from c3.embedding import FastEmbedBackend  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover - defensive
        print(f"c3 recall: could not import embedding backend:"
            f" {sanitize_terminal_line(str(exc))}", file=sys.stderr)
        return None
    try:
        return FastEmbedBackend()
    except ImportError as exc:
        print(
            "c3 recall: missing dependency 'fastembed'. Install with"
            " `pip install fastembed`.",
            file=sys.stderr,
        )
        print(f"  detail: {sanitize_terminal_line(str(exc))}", file=sys.stderr)
        return None
    except Exception as exc:  # pragma: no cover - network / model errors
        print(f"c3 recall: failed to load embedding model:"
            f" {sanitize_terminal_line(str(exc))}",
            file=sys.stderr,
        )
        return None


def _source_matches(record: ChunkRecord, source_filter: str) -> bool:
    if source_filter == "all":
        return True
    plural_to_singular = {
        "sessions": "session",
        "reports": "report",
        "patterns": "pattern",
        "agent-memory": "agent-memory",
    }
    target = plural_to_singular.get(source_filter, source_filter)
    return record.source_type == target


def _filter_hits(
    raw_hits: Sequence[tuple[int, float, ChunkRecord]],
    *,
    source_filter: str,
    min_score: float,
    top: int,
) -> list[dict[str, Any]]:
    # CR-L-04: return type narrowed to list[dict[str, Any]].
    # Future: replace with a TypedDict (HitResult) once the schema stabilises.
    selected: list[dict[str, Any]] = []
    for chunk_id, distance, record in raw_hits:
        if not _source_matches(record, source_filter):
            continue
        score = 1.0 - distance
        if score < min_score:
            continue
        selected.append(
            {
                "chunk_id": chunk_id,
                "score": round(score, 4),
                "distance": round(distance, 4),
                # 値は生のまま保つ（path は recall SKILL が Read に使う）。
                # 無害化は端末への出口（人間向けの描画・JSON の直列化）で行う。
                "source_type": str(record.source_type),
                "path": str(record.path),
                "chunk_label": str(record.chunk_id or ""),
                "snippet": record.snippet,
            }
        )
        if len(selected) >= top:
            break
    return selected


def _print_search_human(query: str, hits: Sequence[dict]) -> None:
    color = supports_color()
    if not hits:
        print(f"No matches for {query!r}.")
        return
    print(f"Top {len(hits)} match(es) for {query!r}:\n")
    for i, hit in enumerate(hits, start=1):
        # hit の値は生のまま。端末へ出すこの描画で無害化する。
        source_type = sanitize_terminal_line(str(hit["source_type"]))
        path = sanitize_terminal_line(str(hit["path"]))
        header = f"[{i}] score={hit['score']:.3f}  {source_type}  {path}"
        if color:
            header = f"{_ANSI_BOLD}{header}{_ANSI_RESET}"
        print(header)
        label = sanitize_terminal_line(str(hit["chunk_label"] or ""))
        if label:
            label_line = f"    {label}"
            print(f"{_ANSI_DIM}{label_line}{_ANSI_RESET}" if color else label_line)
        snippet = sanitize_terminal_text(hit["snippet"] or "").replace("\n", "\n    ")
        print(f"    {snippet}\n")


def _print_search_json(query: str, hits: Sequence[dict]) -> None:
    print(dumps_terminal_json({"query": query, "hits": list(hits)}, indent=2))


_STATS_TITLE = "Recall Index Statistics"


def _print_stats_human(stats: dict) -> None:
    color = supports_color()
    # CR-M-07: derive separator length from the plain title so they stay
    # in sync if the title text is ever updated.
    title = _STATS_TITLE
    if color:
        title = f"{_ANSI_BOLD}{title}{_ANSI_RESET}"
    print(title)
    print("=" * len(_STATS_TITLE))
    print(f"Total chunks: {stats['total_chunks']}")
    print("By source:")
    for source in ("session", "agent-memory", "report", "pattern"):
        count = stats["by_source"].get(source, 0)
        pct = (
            f"{(count / stats['total_chunks']) * 100:.0f}%"
            if stats["total_chunks"]
            else "0%"
        )
        print(f"  {source:13s}: {count:5d} chunks ({pct})")
    size_mb = stats["index_size_bytes"] / (1024 * 1024) if stats["index_size_bytes"] else 0.0
    index_path = sanitize_terminal_line(str(stats["index_path"]))
    rebuilt_at = sanitize_terminal_line(str(stats.get("rebuilt_at") or "-"))
    model = sanitize_terminal_line(str(stats.get("model")))
    dim = sanitize_terminal_line(str(stats.get("dim")))
    print(f"Index file: {index_path} ({size_mb:.2f} MB)")
    print(f"Last rebuild: {rebuilt_at}")
    print(f"Embedding model: {model} ({dim}d)")
