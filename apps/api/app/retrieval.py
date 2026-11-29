import re
from functools import lru_cache
from fastembed import TextEmbedding
from psycopg.types.json import Jsonb
from .config import settings
from .models import Guide, State
from .graph import matches
from .knowledge import ACCESS_SQL, access_params

MODEL = "BAAI/bge-small-en-v1.5"
CORPUS = "synthetic-2026-10-v1"


def corpus_version():
    return settings().corpus_version


@lru_cache
def embedder():
    cfg = settings()
    return TextEmbedding(
        model_name=MODEL,
        cache_dir=cfg.embed_cache,
        threads=2,
        specific_model_path=cfg.embed_model_path or None,
        local_files_only=bool(cfg.embed_model_path),
    )


def vector_literal(vector):
    return "[" + ",".join(str(float(x)) for x in vector) + "]"


TITLE_OS = [(r"\bPCs?\b|\bwindows\b", "Windows"), (r"\bmac(s|os|book)?\b", "macOS")]


def scope(row):
    """A TechSpot title like "... on a PC" says which system the article is for, even if untagged."""
    scope = dict(row["applicability"])
    if not row["is_synthetic"] and "os" not in scope:
        found = {name for pattern, name in TITLE_OS if re.search(pattern, row["title"], re.I)}
        if len(found) == 1:
            scope["os"] = found.pop()
    return scope


def row_guide(row):
    return Guide(
        content_kind=row.get("content_kind", "procedure"),
        audiences=row.get("audiences", ["campus"]),
        content_owner=row.get("content_owner", ""),
        reviewed_at=str(row.get("reviewed_at") or ""),
        review_due=str(row.get("review_due") or ""),
        id=row["id"],
        source_id=row["article_id"],
        title=row["title"],
        category=row["category"],
        source_url=row["source_url"],
        corpus_version=row["corpus_version"],
        is_synthetic=row["is_synthetic"],
        heading=row["heading"],
        section_text=row["section_text"],
        steps=row["steps"],
        step_images=row.get("step_images") or [],
        images=row.get("images") or [],
        applicability=scope(row),
        request_types=row["request_types"],
        references=row["reference_links"],
        workflow=row["workflow"],
        workflow_version=row["workflow_version"],
        intake=row["intake"],
        routing=row["routing"],
        score=float(row.get("score", 0)),
    )


def retrieve(conn, text: str, state: State, *, ranking=None, query_override=None) -> list[Guide]:
    facts = " ".join(v for v in state.details.model_dump().values() if v)
    query = (query_override or f"{state.problem_text} {text} {facts}")[:2500]
    if settings().dialogue_mode == "conversational":
        query = f"{state.request_type} {query}"
    vector = vector_literal(next(embedder().query_embed(query)))
    pilot = settings().app_mode == "pilot"
    # Real TechSpot articles are too many for an unfiltered top 5, so they use the same
    # filtered ranking as the pilot, without the pilot's synthetic-only visibility rule.
    if pilot or not corpus_version().startswith("synthetic"):
        # Exclude inaccessible or contradicted candidates BEFORE ranking/top-k.
        # Missing facts remain eligible for source-backed intake, never guessed.
        rows = conn.execute(
            f"""
          SELECT s.*, a.title,a.category,a.source_url,a.is_synthetic,a.audiences,a.content_owner,a.reviewed_at,a.review_due,
                 1-(s.embedding <=> %(vector)s::vector) AS score,
                 ts_rank_cd(to_tsvector('simple',a.title || ' ' || s.section_text),
                            plainto_tsquery('simple',%(query)s)) AS lexical
          FROM sections s JOIN articles a ON a.id=s.article_id AND a.corpus_version=s.corpus_version
          JOIN corpora c ON c.version=s.corpus_version
          WHERE s.corpus_version=%(corpus)s AND {ACCESS_SQL}
            AND (%(grounded)s OR %(category)s::text IS NULL OR a.category=%(category)s)
            AND s.request_types ? %(request)s
            AND NOT EXISTS (SELECT 1 FROM jsonb_each_text(s.applicability) p
                WHERE p.value <> 'any' AND %(facts)s::jsonb ->> p.key IS NOT NULL
                  AND %(facts)s::jsonb ->> p.key <> p.value)
          ORDER BY s.embedding <=> %(vector)s::vector,s.id
        """,
            dict(
                **access_params(state.knowledge_audiences),
                vector=vector,
                query=query,
                corpus=corpus_version(),
                category=state.category,
                request=state.request_type,
                facts=Jsonb(state.details.model_dump()),
            ),
        ).fetchall()
        # Exact scan is bounded by the reviewed corpus. Hybrid ranking is opt-in
        # until evaluated; cosine remains a similarity, never a probability.
        if (ranking or settings().retrieval_ranking) == "hybrid":
            dense_rank = {r["id"]: i + 1 for i, r in enumerate(rows)}
            lexical_rank = {
                r["id"]: i + 1
                for i, r in enumerate(
                    sorted((r for r in rows if r["lexical"] > 0), key=lambda r: (-r["lexical"], r["id"]))
                )
            }
            rows.sort(
                key=lambda r: (
                    -(
                        1 / (60 + dense_rank[r["id"]])
                        + (1 / (60 + lexical_rank[r["id"]]) if r["id"] in lexical_rank else 0)
                    ),
                    r["id"],
                )
            )
        rows = [
            r
            for r in rows
            if r["article_id"] not in state.attempted_guides + state.completed_guides
            and matches(row_guide(r), state)
        ]
        if settings().agent_mode == "grounded":
            rows = [r for r in rows if r["score"] >= settings().low_score]
            if rows:
                # Use the strongest eligible topic even if the interpreter guessed
                # the wrong category. Unrelated topics cannot supply follow-up steps.
                topic = rows[0]["category"]
                rows = [r for r in rows if r["category"] == topic]
        # Ready-to-use evidence should not be crowded out by five guides that
        # still need a discriminator. Preserve the ranking within each group.
        rows.sort(
            key=lambda r: any(
                v != "any" and getattr(state.details, k) is None for k, v in r["applicability"].items()
            )
        )
        if not pilot:
            # One section per article, so five candidates are five different TechSpot articles.
            seen = set()
            rows = [r for r in rows if not (r["article_id"] in seen or seen.add(r["article_id"]))]
        rows = rows[:5]
    else:
        rows = conn.execute(
            f"""
          SELECT s.*,a.title,a.category,a.source_url,a.is_synthetic,a.audiences,a.content_owner,a.reviewed_at,a.review_due,
                 1-(s.embedding <=> %(vector)s::vector) AS score
          FROM sections s JOIN articles a ON a.id=s.article_id AND a.corpus_version=s.corpus_version
          JOIN corpora c ON c.version=s.corpus_version
          WHERE s.corpus_version=%(corpus)s AND {ACCESS_SQL}
            AND (%(classic)s OR s.request_types ? %(request)s)
          ORDER BY s.embedding <=> %(vector)s::vector,s.id LIMIT 5
        """,
            dict(
                **access_params(),
                vector=vector,
                corpus=corpus_version(),
                classic=settings().dialogue_mode == "classic",
                request=state.request_type,
            ),
        ).fetchall()
    return [row_guide(row) for row in rows]


def source_sections(conn, source_id, *, version=None, section_id=None, audiences=None):
    return conn.execute(
        f"""SELECT s.*,a.title,a.category,a.source_url,a.is_synthetic,a.audiences,a.content_owner,a.reviewed_at,a.review_due
        FROM sections s JOIN articles a ON a.id=s.article_id AND a.corpus_version=s.corpus_version
        JOIN corpora c ON c.version=s.corpus_version
        WHERE s.article_id=%(source)s AND s.corpus_version=%(corpus)s
          AND (%(section)s::text IS NULL OR s.id=%(section)s) AND {ACCESS_SQL}
        ORDER BY s.chunk_index""",
        dict(
            **access_params(audiences),
            source=source_id,
            corpus=version or corpus_version(),
            section=section_id,
        ),
    ).fetchall()


def load_guide(conn, source_id, *, version=None, section_id=None, workflow_version=None, audiences=None):
    rows = source_sections(conn, source_id, version=version, section_id=section_id, audiences=audiences)
    row = next((r for r in rows if not workflow_version or r["workflow_version"] == workflow_version), None)
    return row_guide(row) if row else None


def load_active(conn, state):
    if not state.active_guide:
        return None
    if settings().app_mode == "pilot" and not all(
        (state.active_corpus, state.active_section, state.active_workflow_version)
    ):
        return None
    return load_guide(
        conn,
        state.active_guide,
        version=state.active_corpus,
        section_id=state.active_section,
        workflow_version=state.active_workflow_version,
        audiences=state.knowledge_audiences,
    )


def load_section(conn, section_id, move, *, version=None):
    """The first section of an article, or the one after `section_id`; None past the end."""
    article, _, index = section_id.rpartition(":")
    row = conn.execute(
        f"""
      SELECT s.*,a.title,a.category,a.source_url,a.is_synthetic
      FROM sections s JOIN articles a ON a.id=s.article_id AND a.corpus_version=s.corpus_version
      JOIN corpora c ON c.version=s.corpus_version
      WHERE s.article_id=%(article)s AND s.corpus_version=%(corpus)s AND s.chunk_index=%(index)s AND {ACCESS_SQL}
    """,
        dict(**access_params(), article=article, corpus=version or corpus_version(), index=0 if move == "first" else int(index) + 1),
    ).fetchone()
    return row_guide(row) if row else None


def load_procedure(conn, source_id, *, version=None):
    """The first step-by-step section of an article, if it has one."""
    row = conn.execute(
        f"""
      SELECT s.*,a.title,a.category,a.source_url,a.is_synthetic
      FROM sections s JOIN articles a ON a.id=s.article_id AND a.corpus_version=s.corpus_version
      JOIN corpora c ON c.version=s.corpus_version
      WHERE s.article_id=%(source)s AND s.corpus_version=%(corpus)s AND s.workflow <> '[]'::jsonb AND {ACCESS_SQL}
      ORDER BY s.chunk_index LIMIT 1
    """,
        dict(**access_params(), source=source_id, corpus=version or corpus_version()),
    ).fetchone()
    return row_guide(row) if row else None
