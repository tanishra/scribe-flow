# Week 13 — Content quality: editor, citations, budgets

## Decision

Keep the graph, but add a deterministic quality layer and an editor pass:

```text
plan → sequential writer (previous ending + next goal)
     → merge → editor (budgets, bullets, duplication, citations)
     → image strategist (reads the edited article)
     → finalizer (full-article SEO + JSON-LD)
```

`ENABLE_EDITOR_PASS` defaults to `true`. Disable it for a one-release rollback
without changing the graph schema.

## What changed

### Sequential writer context

- Added `WriteSections`, which writes plan tasks in order.
- Each `WorkerNode` call receives:
  - the previous section ending
  - the next section goal
  - the shared style guide and terminology
  - section type, target words, citation/code flags
- This replaces the parallel writer fanout. Quality wins over parallelism for
  this release; the writer node has its own timeout budget.

### Editor pass

Added `EditorNode` with:

- per-section word-budget evaluation (`target_words` ±15%)
- LLM repair loop up to `EDITOR_MAX_REPAIRS`
- deterministic trim when a repaired section is still too long
- bullet-coverage checks; missing bullets are appended
- cross-section duplicate-sentence removal
- introduction/conclusion structure checks
- transition and voice guidance in the repair prompt
- readability score and lightweight tone check
- citation audit and quality issue reporting

The editor emits `quality_ready` and returns `quality`, `sections`, and
`edited_md`.

### Citation registry and liveness

- Stable evidence IDs are derived from the evidence URL
  (`E` + SHA-256 prefix).
- The editor builds a citation registry per job.
- A structured citation judge maps claims to evidence IDs.
- A deterministic fallback extracts `[E…]` citations when the judge fails.
- Cited URLs are checked by the `url_checker` adapter with HEAD/GET and a
  configurable timeout.
- Unsupported claims are recorded in `quality.citation.unsupported`.
- `ENFORCE_CITATION_GATE` blocks publishing open-book/hybrid articles with
  unsupported claims or coverage below `CITATION_COVERAGE_TARGET`.
- Closed-book articles are not required to cite sources.

### Image strategist

- `DecideImages` now reads the edited article, not just the plan.
- Generated image prompts include a consistent editorial image style guide.
- Image filenames remain server-generated.

### SEO and schema

- `FinalizeSeo` sends the **full article** to the SEO prompt.
- `SEOData` now includes `slug`, `keyword_clusters`, and `schema_markup`.
- Slugs are normalized through the domain `Slug` value object.
- JSON-LD `Article` schema is generated deterministically from title,
  description, keywords, slug, and canonical URL.
- Public render includes the JSON-LD script.
- `Blog` stores `slug`, `seo_json`, and `quality_json`.
- Job status/history expose `slug` and quality for the UI/admin.

### Database

Migration `0012_quality_seo` adds:

- `blog.slug` with an index
- `blog.seo_json`
- `blog.quality_json`

### Prompts and style

- Added versioned `editor.md` and `seo.md` prompts.
- Added shared `STYLE_GUIDE`, `TERMINOLOGY`, and `IMAGE_STYLE_GUIDE`.
- Prompt/schema alignment tests now cover editor and SEO schemas.

## Verification

- **227 tests pass** on Python 3.11 and 3.13 with Redis enabled.
- `ruff` clean.
- `lint-imports`: 4 contracts kept.
- Targeted `mypy` check passes.
- Frontend build passes.
- Alembic upgrade/check passes on SQLite and Postgres, including `0012`.
- Docker image builds.
- Compose smoke test: `/healthz` and `/readyz` ready.
- Tests cover:
  - word budgets, trimming, bullet coverage, duplication removal
  - intro/conclusion structure checks
  - stable citation IDs and URL liveness
  - editor repair/fallback and unsupported-claim reporting
  - closed-book citation exemption
  - previous-ending/next-goal writer context
  - image strategist reading the final article
  - full-article SEO, slug, and JSON-LD
  - quality/SEO persistence
  - publishing citation gate
  - public JSON-LD render and job-status quality exposure

## Deployment notes

1. Back up the database, then run `alembic upgrade head` to apply `0012`.
2. Deploy API and worker from the same commit.
3. Keep `PROMPT_VERSION=v1` for this release; future prompt edits go in a new
   version directory.
4. `ENABLE_EDITOR_PASS=true` by default. Set `false` to roll back to the plain
   merge path.
5. Set `EDITOR_MAX_REPAIRS`, `EDITOR_WORD_TOLERANCE`, and
   `QUALITY_DUPLICATION_THRESHOLD` from staging measurements.
6. `ENABLE_URL_LIVENESS_CHECK=true` requires outbound HTTPS from the worker.
   Keep `URL_CHECK_TIMEOUT_SECONDS` short and monitor timeout rates.
7. `ENFORCE_CITATION_GATE=true` blocks publishing open-book/hybrid articles
   with unsupported claims. Use `false` only for a deliberate hotfix.
8. Monitor editor latency and token/cost budgets; the editor adds one repair
   call only for failing sections and one citation judge call per job.
9. Confirm public render includes valid `application/ld+json`.
10. Confirm a copied blog has `slug`, `seo_json`, and `quality_json` after a
    completed generation.
11. Roll back by setting `ENABLE_EDITOR_PASS=false` and redeploying the previous
    image. Migration `0012` is additive; the old image ignores the new columns.

## Deferred

- Full rewrite of unsupported claims (Week 14 evals/moderation can add a repair
  gate).
- Citation coverage dashboard and human review queue.
- Per-section judge model separate from the writer model.
- Scheduled revalidation of published URLs.
