# Job Discovery — AI-Powered Job Scraper

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![SQLite](https://img.shields.io/badge/SQLite-07405E?style=for-the-badge&logo=sqlite&logoColor=white)
![AWS](https://img.shields.io/badge/AWS-FF9900?style=for-the-badge&logo=amazonaws&logoColor=white)

> Automated job discovery platform that scrapes **7 job boards** every 15 minutes, classifies roles using custom AI scoring, and surfaces the most relevant contract opportunities in a clean real-time dashboard.

---

## Features

- **Multi-source scraping** — LinkedIn, Dice, Kforce, TEKsystems, Apex, Insight, Judge
- **AI classification engine** — scores each job 0–1 based on title, stack keywords, location, recency, and pay rate
- **Real-time dashboard** — React UI with live WebSocket updates as new jobs arrive
- **Smart keyword expansion** — auto-expands low-yield searches to related terms
- **Source health monitoring** — auto-disables failing scrapers, tracks per-source yield
- **Age-tiered results** — fresh (< 2h), recent (< 24h), old — keeps results clean
- **24-hour auto-purge** — stale jobs removed automatically every midnight

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | React 19, Chart.js |
| Backend API | FastAPI, Uvicorn |
| Agent | Python, Playwright, httpx, BeautifulSoup |
| Database | SQLite |
| Scheduler | APScheduler |
| Infra | AWS-ready, Docker-compatible |

---

## Search Profiles

One codebase covers three job searches. Pick one with `JOB_PROFILE` in `.env`, or pass it to the start script.

| Profile | Roles |
|---------|-------|
| `general` (default) | Full stack, backend, cloud and AI engineering |
| `mobile` | Android, iOS, React Native, Flutter |
| `fde` | Forward deployment, solutions and implementation engineering |

Keywords and scoring lists live in `agent/profiles/`. Each profile keeps its own SQLite file.

---

## Getting Started

```bash
# Clone the repo
git clone https://github.com/veeragandhamraghava12-boop/job-discovery
cd job-discovery

# Setup (installs all dependencies)
./setup.sh

# Run (general by default)
./start.sh
./start.sh mobile
```

Open **http://localhost:3000**

---

## Architecture

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│   Agent     │────▶│   FastAPI    │────▶│  React UI   │
│  (Scraper)  │     │   (Port 8000)│     │ (Port 3000) │
│  15min cron │     │  + WebSocket │     │  Dashboard  │
└─────────────┘     └──────┬───────┘     └─────────────┘
                           │
                    ┌──────▼───────┐
                    │   SQLite DB  │
                    └──────────────┘
```

---

## Job Sources

| Source | Type |
|--------|------|
| LinkedIn | httpx |
| Dice | Playwright |
| Kforce | httpx |
| TEKsystems | httpx |
| Apex | httpx |
| Insight | httpx |
| Judge | Playwright |

---

*Built by [Raghava Veeragandham](https://github.com/veeragandhamraghava12-boop)*
