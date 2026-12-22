# Recall

**Know what's likely to come. Study what matters.**

Students upload past university exam papers (scanned PDFs or phone photos). The app reads the
questions with OCR, lets a student check them, groups similar questions into topics, and ranks
the topics and units most likely to appear in the next exam. Every prediction comes with
plain-English reasons and the label **"Likely, not guaranteed"**. The app also shows how well the
method did on past exams.

> **Live demo:** not deployed yet. See [Deploy](#deploy) for the steps.

---

## Why this exists

Before an exam, students skim years of old papers to guess what matters. That guessing is
slow and uneven. This project turns it into a measured process:

1. Read every past paper.
2. Group repeated questions into topics.
3. Rank topics by their chance of appearing.
4. Test that ranking honestly on exams whose answers we already know.

## Screenshots

The approved design mock-ups are in [`design/screens/`](design/screens/) (made in Stitch; the
design system is in [`design/DESIGN.md`](design/DESIGN.md)).

These screenshots show the running app. They use **synthetic demo data** (subject "DEMO1
synthetic"); the numbers in them are **not results**.

| Subject page: ranked topics + topic inspector | Unit heatmap with the predicted column |
|---|---|
| ![Subject page](docs/screenshots/subject-topic-view-demo.png) | ![Unit heatmap](docs/screenshots/unit-heatmap-demo.png) |

| Topic detail | Mobile: topic bottom sheet |
|---|---|
| ![Topic detail](docs/screenshots/topic-detail-demo.png) | ![Mobile sheet](docs/screenshots/mobile-topic-sheet-demo.png) |

## Architecture

```mermaid
flowchart LR
  B[Browser<br/>phone or laptop] -->|HTTPS| W[Next.js web<br/>Vercel]
  W -->|/api/* proxy<br/>same-site cookie| A[FastAPI API]
  A --> P[(PostgreSQL<br/>+ pgvector + full-text)]
  A -->|enqueue jobs| R[(Redis)]
  R --> K[RQ worker]
  K -->|OCR, clustering,<br/>training, predictions| P
  A -->|Google sign-in<br/>college domain only| G[Google OAuth]
```

- **Web**: Next.js 16 + TypeScript + Tailwind + Recharts. The browser only talks to the web
  app; `/api/*` is forwarded to the API, so the session cookie is first-party and no CORS is
  needed.
- **API**: FastAPI with SQLAlchemy 2 and Alembic migrations, plus:
  - Google OAuth restricted to one college email domain, with student/admin roles;
  - upload checks (file type by magic bytes, size and page limits, duplicate detection by SHA-256);
  - full-text search, reports and moderation, Redis rate limits, JSON logs, `/health` and `/metrics`.
- **Worker**: RQ jobs with retries (OCR runs up to 3 attempts):
  - OCR → question splitting;
  - re-clustering → retraining → new predictions after every approved paper.
- **Database**: PostgreSQL with `pgvector` (question embeddings) and a generated `tsvector`
  column with a GIN index (search).

## The ML pipeline

```mermaid
flowchart TD
  U[Upload PDF/photos] --> O[OCR<br/>OpenCV clean-up + Tesseract]
  O --> S[Split into questions<br/>Part A 2-mark · Part B 13-mark a/b · Part C 15-mark]
  S --> H[Human review<br/>fix OCR, marks, unit]
  H --> E[Embed questions<br/>all-MiniLM-L6-v2]
  E --> C[Cluster into topics<br/>agglomerative, cosine]
  C --> F[Training table<br/>one row per topic × exam<br/>features from EARLIER exams only]
  F --> BT[Walk-forward backtest<br/>3 baselines + 2 models]
  BT --> CH{Best Precision@10?<br/>Enough evidence?}
  CH --> M[Fit on all rows<br/>versioned model file]
  M --> PR[Predict next exam<br/>+ SHAP reasons]
  F --> UL[Unit level<br/>expected marks share, MAE]
```

1. **OCR.** PDF pages are rendered at 300 DPI. OpenCV then converts to grayscale, upscales,
   straightens the page (projection-profile deskew), removes noise and applies an adaptive
   threshold. Tesseract reads the lines, with a confidence score for each. Low-confidence or
   garbled questions are flagged for review.
2. **Splitting.** A small state machine follows the paper's format: part headers, question
   numbers in sequence, "(a) OR (b)" choices and trailing marks such as "(13)" or "(7+6)".
3. **Human review.** Nothing counts until a person compares the questions with the scan and
   approves them.
4. **Topics.** Before embedding, the text is stripped of exam boilerplate ("Explain with a neat
   diagram", marks), so that questions group by meaning, not wording. Questions are then
   clustered by cosine distance. The topic label is the most central question. Admins can
   rename, merge or split topics, and their edits survive re-clustering. The distance threshold
   is chosen with evidence: `python -m app.ml.sample_pairs` writes question pairs to label by
   hand, and `python -m app.ml.eval_clustering` reports precision, recall and F1 for each
   threshold.
5. **Features** ([`api/app/ml/features.py`](api/app/ml/features.py)):
   - how often the topic was asked, and its ask rate;
   - exams since it was last asked, and the average gap between appearances;
   - whether it was asked in the last 1, 2 and 3 exams;
   - its typical marks, and its unit's share of marks;
   - the number of question variants, the trend, and a recency-weighted rate.

   For exam *T*, every feature is computed from exams **before** *T* only. A test changes the
   future and checks that past rows don't move.
6. **Baselines first**:
   - random order;
   - "most asked so far" (frequency);
   - "most asked recently" (recency-weighted).
7. **Models**: logistic regression (standardised features) and a small LightGBM. Both use
   balanced class weights, followed by a **prior correction** that restores honest
   probabilities.
8. **Choosing what to serve.** The best method by Precision@10 is served; on a tie, the simpler
   one wins. **If no model beats the baselines, the baseline is served.** If fewer than 4 exams
   could be tested, or nothing beats random order, the app says so and leads with the unit view.
9. **Explanations.** SHAP values (TreeExplainer for LightGBM; exact linear SHAP for logistic
   regression, checked against `shap.LinearExplainer`) are added up into reason groups. Each
   group becomes a sentence built from the topic's own numbers, for example "Not asked in the
   last 2 exams" or "Usually a 13-mark question".
10. **Serving.** Each training run saves a versioned model file and an active `ModelRun` row.
    Predictions are precomputed by the worker, so API reads are plain database queries.

## How the model is evaluated (plain English)

We pretend each past exam is the "next" exam:

1. Hide the exam, say Nov/Dec 2023.
2. Learn only from the exams before it.
3. Rank the topics for the hidden exam.
4. Check what it really asked.
5. Repeat for every past exam and average the results.

This is a **walk-forward backtest**. It puts the method in exactly the student's position, so the
scores can't cheat by peeking at the future.

| Metric | Meaning |
|---|---|
| **Precision@10** | Of our top 10 topics, the share that was really asked |
| **Topics caught in top 10** (Recall@10) | Of the topics really asked, the share that was in our top 10 (brand-new topics count as misses) |
| **Hit rate** | The share of the exam's marks that were on our top 10 topics |
| **ROC-AUC** | How well the scores separate asked from not-asked topics (0.5 = random) |
| **Brier score** | How close the % chances were to what happened (lower is better) |
| **Unit MAE** | The average gap between predicted and real marks share per unit (lower is better) |

Every metric is reported per subject and overall, always next to the baselines.
`python -m app.ml.train` writes [`api/ml/reports/evaluation.md`](api/ml/reports/) (tables and
Mermaid charts) plus a JSON file, and the app's *Model performance* page shows the same numbers.

## Results

**No real results yet.** The model has not been run on a real set of reviewed exam papers. This
project never invents numbers, so this table stays empty until it is filled from
`api/ml/reports/evaluation.md` after training on real data.

| Method | Precision@10 | Topics caught (Recall@10) | Hit rate | ROC-AUC | Brier | Exams tested |
|---|---|---|---|---|---|---|
| Random order | – | – | – | – | – | – |
| Most asked so far | – | – | – | – | – | – |
| Most asked recently | – | – | – | – | – | – |
| Logistic regression | – | – | – | – | – | – |
| LightGBM | – | – | – | – | – | – |

To produce it:
1. Upload and review at least 3 papers per subject (8 or more is much better).
2. The worker retrains automatically after each approval. An admin can also press
   **Retrain now** (Admin or Model performance page), or run
   `docker compose exec api python -m app.ml.train`.
3. Download the report with **Download full report (.md)** on the Model performance page.

## Design decisions and trade-offs

- **A model must beat simple rules to be used.** The choice is automatic and recorded in each
  model version, so a fancy model never wins just by existing.
- **Honest probabilities.** Class weighting helps ranking but inflates percentages, so a prior
  correction restores them. Baseline rates are smoothed toward the base rate, so "asked 1 of 1
  exams" doesn't show as 100%.
- **Topic level only when the evidence supports it.** Otherwise the app says so and leads with
  units, which are much more stable with little data.
- **No regulation-change flag.** Each regulation is stored as its own subject, so inside one
  subject the flag would always be 0.
- **Gaps are counted in exams, not years.** Some subjects have one paper a year, others two.
- **Precomputed predictions.** Training runs in the worker after new data arrives. API reads
  stay fast and simple.
- **Monolith + one worker**, no microservices. One codebase serves the API, the jobs and the ML.
- **Storage switch.** Locally, uploads live on a Docker volume. On Render, the API and worker
  can't share a disk, so `STORAGE_BACKEND=database` keeps file bytes in Postgres. That is fine
  at this size; at scale this would be object storage.
- **Tests use a real Postgres** (pgvector, full-text search and constraints can't be faked
  well). Each test runs inside a rolled-back transaction.

## What broke and how I fixed it

- **OCR read "IPv6" as "IPvé6" with 83.6% confidence.** It was not flagged as low confidence.
  This is exactly why human review is required before a question counts; the review screen
  shows the scan next to the editable text.
- **My first real upload produced 2 garbled questions from 6 pages.** Three causes:
  1. The PDF held three different exams (one session label for all of them).
  2. My college prints questions in a table (`11.a | … | (13) | CO1`), which the splitter
     didn't know.
  3. Straightening a tilted page cut off its corners, where the question numbers are.

  Fixes:
  - The splitter now reads the table layout and uses the CO column as the unit guess.
  - It tolerates up to two lost question numbers.
  - Rotation grows the canvas, and OCR gets a white margin.

  Photos of a bound book are still hard (curved lines, shadows), so the upload guide asks
  for flat scans, one exam per file.
- **One past paper gave every topic 100% "High chance".** "Most asked so far" divided 1 by 1.
  Fixed by smoothing rates toward the base rate (as if we had seen 2 extra exams); "1 of 1"
  is now about 67%. The app also shows a "too few papers" warning.
- **Class-weighted models over-promised.** Balanced weights act as if half of all topics are
  asked. Fixed with a prior correction on the logit, and checked with the Brier score.
- **The API and the worker couldn't share uploads on Render.** Separate services can't share
  a disk, so I added a database storage backend behind the same `save`/`read` functions.
- **A security test started failing after a dependency upgrade.** The tampered-cookie test
  passed for the wrong reason: the test client kept the real cookie next to the forged one.
  The test now clears the cookie jar first, so it really proves forged cookies are rejected.
- **Styles silently ignored.** A global `h2 { font-family }` rule outside a CSS layer beat
  Tailwind's utility classes. Fixed by moving base styles into `@layer base`.
- **Every code edit re-downloaded all Python packages in Docker.** The code was copied before
  `pip install`. The dependency layer now builds from `pyproject.toml` alone.
- **`dict(db.execute(...))` crashed.** SQLAlchemy's `Result` has a `keys()` method, so
  `dict()` treated it as a mapping. Fixed by calling `.all()` first.

## Known limitations

- **Small data.** A subject has maybe 8–16 past papers, so every metric is noisy. The app shows
  how many exams were tested and refuses to call topic predictions reliable below 4.
- **OCR errors.** Messy scans, handwriting and formulas still need human correction. Phone
  photos of a bound book (angled, curved lines, the next page visible) read poorly; a scanner
  app that flattens the page (Google Drive scan, Microsoft Lens, Adobe Scan) works far better.
- **Syllabus changes.** A new regulation is a new subject, so its history starts again.
- **Missing papers.** If a year's paper is missing, gaps look shorter than they really were.
- **Topic boundaries use all reviewed papers.** Clustering sees every exam, including the
  "future" ones in a backtest. The features never do, but topic definitions are slightly
  informed by later papers.
- **Unit guess.** The first guess for a question's unit comes from its question number (Anna
  University R2021 layout). Reviewers correct it.
- **Chance labels.** The High ≥ 65%, Medium 40–64%, Low < 40% cut-offs are product choices, not
  model results.
- **Metrics scope.** API latency in `/metrics` covers one process since it started.

## Setup (5 commands)

Needs Docker. Then:

```bash
cp .env.example .env            # set SECRET_KEY and POSTGRES_PASSWORD (instructions inside)
docker compose up --build -d    # web :3000, api :8000, worker, Postgres, Redis
docker compose exec api python -m app.seed   # two sample subjects with their units
docker compose exec api pytest -q            # run the test suite
# open http://localhost:3000 (local sign-in works while DEV_LOGIN_ENABLED=true)
```

If ports 8000 or 3000 are already in use on your machine, set `API_PORT` or `WEB_PORT` in `.env`.

### Useful commands

| What | Command |
|---|---|
| Train + evaluate + write report | **Retrain now** button (admins), or `docker compose exec api python -m app.ml.train` |
| Pairs to label for clustering | `docker compose exec api python -m app.ml.sample_pairs --help` |
| Clustering threshold report | `docker compose exec api python -m app.ml.eval_clustering --help` |
| Web lint + build | `cd web && npm run lint && npm run build` |

## Deploy

- **API, worker, Postgres, Redis → Render.** Use [`render.yaml`](render.yaml) as a Blueprint,
  then type the secrets into the dashboard: the Google client ID and secret, the college domain,
  the admin emails, `WEB_URL`, and `OAUTH_REDIRECT_URL` = `https://<web-domain>/api/auth/callback`.
  Background workers need a paid Render plan.
- **Web → Vercel.** Set the root directory to `web` and `API_INTERNAL_URL` = the Render API URL.
- **Google Cloud Console.** Add `https://<web-domain>/api/auth/callback` as an authorised
  redirect URI.

## Project layout

```
api/            FastAPI app, worker, ML (app/ml), Alembic migrations, tests
  app/ml/       features, scorers, backtest, units, explain, train, predict, report
web/            Next.js app (src/app = pages, src/components = design system)
design/         DESIGN.md + approved Stitch screens
docs/           README screenshots (synthetic demo data)
render.yaml     Render blueprint
```
