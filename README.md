# Job Scout

A Python desktop application that scrapes job listings, scores them against
your CV, and exports a structured CSV report.

## Features

- **Nationwide screening** — searches all of Finland by default (optionally
  narrowed to a single area). Jobs in your **focus regions** receive an
  editable **score multiplier**.
- **Multiple job sources with toggle buttons**:
  - Duunitori.fi (public JSON API)
  - LinkedIn (public search pages)
  - Jobly.fi (best effort — the site may block automated access)
  - Employer career sites (Wärtsilä, ABB, Hitachi Energy, VEO, Arctial, ...)
  - **Specific links** — paste individual job URLs to fetch and score directly
- **Three-dimension scoring** (each 0-100%, weights editable):
  - **Technical fit** – keyword/skill overlap between job and CV
  - **Seniority fit** – match between your level and the job's level
  - **Geographic fit** – location match against your focus regions
- **Simple GUI** (tkinter) with Settings, Scan, and Results tabs. Every
  input has explanatory text.
- **Four ranked lists** in the results and CSV:
  1. Overall best score (top 5)
  2. Best technical fit (top 5)
  3. Best seniority fit (top 5)
  4. Best geographic fit (top 5)
- **CSV report** dated with today's date, including the four lists, a
  recommendation summary (worth applying? next steps), and all other jobs
  scoring at or above your threshold.
- **Settings persistence** in `settings.json` (gitignored – your CV
  never leaves your machine).

## Setup

```bash
pip install -r requirements.txt
python -m job_scouter
```

## Building an .exe (Windows)

```bash
python build_exe.py
```

The executable is written to `dist/JobScout.exe`. All your settings and
CV data stay in `settings.json` next to the executable.

## Project structure

```
job_scouter/
  __init__.py
  __main__.py    # python -m job_scouter entry point
  models.py      # Data classes (Job, CVProfile, ScraperConfig, ScoringConfig)
  config.py      # Settings load/save, defaults
  scraper.py     # Duunitori, LinkedIn, Jobly, career pages, specific links
  scorer.py      # Technical / seniority / geographic scoring + multiplier
  report.py      # CSV + console reports with four ranked lists
  gui.py         # Tkinter GUI
settings.json      # Your data (gitignored, created on first save)
build_exe.py       # PyInstaller build script
requirements.txt
```

## Privacy

`settings.json` and `job_matches_*.csv` are listed in `.gitignore` so
your CV and results are never committed. Keep it that way if you push
this repository.
