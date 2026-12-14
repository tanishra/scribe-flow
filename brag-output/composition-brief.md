# Hyperframes Composition Brief: AuthoGraph AI

## Objective
Create a 20-second polished launch-style brag video for AuthoGraph AI from the real product screenshots and verified portfolio claims.

## Output
- Composition directory: `brag-output/composition/`
- Rendered video: `brag-output/brag.mp4`
- Format: landscape — 1920x1080
- Duration: 20 seconds

## Source Material
- Project root: `/Users/tanishrajput/Desktop/scribe-flow`
- Primary files read: `README.md`, `frontend-react/src/App.tsx`, `frontend-react/src/components/*`, `docs/assets/screenshots/*.jpeg`
- Product name: AuthoGraph AI
- Tagline / strongest claim: “A production-grade, multi-agent content pipeline that researches, writes, edits, evaluates, and publishes technical articles.”
- Key UI or visual moment to recreate: the real dashboard, article preview, history, publishing hub, profile, and admin screenshots in a dark glass browser frame.
- Copy that must appear verbatim:
  - “One topic.”
  - “A production-grade article.”
  - “Plan” / “Research” / “Write” / “Edit” / “SEO”
  - “Resumable graph. Citations. Budgets. Evals.”
  - “Durable jobs”
  - “Idempotent publishing”
  - “Exactly-once credits”
  - “308 tests”
  - “30/30 evals”
  - “OTLP traces”
  - “Prometheus SLOs”
  - “AuthoGraph AI”
  - “A production-grade AI content system.”
  - “FastAPI · LangGraph · Postgres · Redis”

## Creative Direction
- Tone preset: polished
- Creative direction: quiet premium product film for an engineering portfolio
- Interpretation: restrained motion, confident typography, dark observability-console palette, real UI as the hero.
- Angle: show the working product and the production spine behind it, not abstract AI hype.
- Hook: “One topic.” typing in, then the promise “A production-grade article.” over the real dashboard.
- Outro / punchline: AuthoGraph AI mark with the stack line.
- Avoid:
  - Generic SaaS language
  - Abstract filler visuals
  - Unrelated visual redesign
  - Fake claims or invented feature names

## Visual Identity
- Background: #05060f
- Surface: #0d1220 / rgba(15,23,42,0.78)
- Text: #f8fafc
- Muted: #94a3b8
- Accent: #3b82f6 / #60a5fa
- Display font: Inter
- Body font: Inter
- Mono font: JetBrains Mono
- Visual references from the project: real screenshots, glass cards, blue glow, rounded-3xl panels, uppercase tracking labels

## Storyboard
Use `brag-output/brag-plan.md` as the creative contract.

Scene summary:
1. Hook — 0–3.5s — typed “One topic.” then “A production-grade article.” with dashboard screenshot.
2. The flow — 3.5–8s — article screenshot in browser frame + sequential pipeline chips.
3. The production spine — 8–12s — history and publishing screenshots + three feature cards.
4. Observability — 12–16s — admin/profile layers + four proof chips.
5. Outro — 16–20s — AuthoGraph AI mark, tagline, stack line.

## Audio
- Audio role: warm professional bed with restrained accents
- Audio arc: enter on hook, tick along chips/cards, land a soft glass hit on the final mark, fade out
- Music: assets/music/bg.mp3 (happy-beats-business-moves-vol-1, 120 BPM)
- Music treatment: fade in 0–0.6s, hold around 0.9 gain, fade out 18.8–20s
- Music cue guidance: bundled preset; strong cues 17.02/17.52/18.52 for outro, beat grid around 4–6s for chips
- Audio-reactive treatment: subtle beat-timed blue glow breathing fallback (audio-data extraction helper unavailable in this environment)
- Audio-coupled moments: hook typing, pipeline chip clicks, final glass impact
- SFX selection guidance: `assets/sfx/type1.wav`, `type2.wav`, `click.ogg`, `impact.ogg`; sparse and low-volume, motion-matched.
- Exact SFX choice: Hyperframes may adjust density/timestamps to the final animation.
- Audio files: already copied into `brag-output/composition/assets/`.

## Hyperframes Instructions
Load the Hyperframes composition contract. Use 1920×1080, 30 fps, 20s root duration. Keep all text legible, use the real screenshots from `assets/screens/`, use native Hyperframes timing/GSAP conventions, and run `check` before rendering.
