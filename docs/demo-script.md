# Demo script (60–90 seconds)

Use this script for screen recording and the brag launch video.

## Setup

For a real generation run, copy `.env.example` to `.env` and set at least:

```env
OPENAI_API_KEY=...
GOOGLE_API_KEY=...
TAVILY_API_KEY=...
GOOGLE_CLIENT_ID=...
VITE_GOOGLE_CLIENT_ID=...
SECRET_KEY=<32+ random chars>
ENCRYPTION_KEY=<valid Fernet key>
```

Then run locally:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env                 # fill in the keys you have
alembic upgrade head
python scripts/seed_dev.py           # optional seeded history/articles
uvicorn app.api:app --reload --port 8000
# second terminal
cd frontend-react && npm install && npm run dev
```

Open `http://localhost:3000`. Sign in with Google or email OTP. For a UI-only
screenshot pass without provider keys, sign in by creating a local session and
setting the `ag_access` cookie (see the README screenshot section).

## Recording beats

1. **Hook (0–5s):** Dashboard, type a topic such as “Designing idempotent AI
   publishing pipelines” and click **Generate Article**.
2. **Live pipeline (5–20s):** Show the progress stream, plan, writer sections,
   editor pass, images, and SEO completion.
3. **Article result (20–35s):** Preview the finished article, open the SEO tab,
   show quality metadata, download the ZIP, and share the public link.
4. **Publishing (35–50s):** Open the Publishing Hub, show platform status and
   idempotent publish/retry, and open the public render.
5. **Profile & security (50–65s):** Show the profile, integration vault status,
   and session revocation card.
6. **Admin & operations (65–80s):** Show System Control (users, revenue, global
   feed), then briefly show `/readyz`, `/metrics`, and the Grafana/Prometheus
   stack if running.
7. **Outro (80–90s):** Cut to the architecture diagram and the line: “AuthoGraph
   — a production-grade AI content system, built end to end.”

## Recording notes

- Use a clean browser profile at 1440×900 or 1920×1080, zoom 100%.
- Keep real API keys and personal data out of frame.
- If using seeded data, the demo account is `demo@example.com` with
  `scripts/seed_dev.py`.
- The brag video can reuse the screenshots in `docs/assets/screenshots/` and run
  with `/brag --tone polished --format landscape --no-voice` (or `--voice` if a
  narration pass is desired).
