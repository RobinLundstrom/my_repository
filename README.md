# Job Scout

A Python desktop application that scrapes job listings for a user-defined
region, scores them against your CV, and exports a structured CSV report.

## Features

- **Region-based scraping** via the Duunitori public API plus company
  career pages (Wärtsilä, ABB, Hitachi Energy, VEO, Arctial, ...).
- **Three-dimension scoring** (each 0-100%, weighted):
  - **Technical fit (40%)** – keyword/skill overlap between job and CV
  - **Seniority fit (30%)** – match between your level and the job's level
  - **Geographic fit (30%)** – location match against your preferred regions
- **Simple GUI** (tkinter) with Settings, Scan, and Results tabs.
- **CSV report** dated with today's date containing:
  1. Top 5 recommended jobs with links and full scoring breakdown
  2. A recommendation summary (worth applying? next steps)
  3. All other jobs scoring at or above your threshold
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
  models.py      # Data classes (Job, CVProfile, ScraperConfig)
  config.py      # Settings load/save, defaults
  scraper.py     # Duunitori API + HTML career page scraping
  scorer.py      # Technical / seniority / geographic scoring
  report.py      # CSV + console report generation
  gui.py         # Tkinter GUI
settings.json      # Your data (gitignored, created on first save)
build_exe.py       # PyInstaller build script
requirements.txt
```

## Privacy

`settings.json` and `job_matches_*.csv` are listed in `.gitignore` so
your CV and results are never committed. Keep it that way if you push
this repository.
