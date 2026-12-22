"""Job scraping: Duunitori API + generic HTML career pages."""

from __future__ import annotations

import re
import sys
import time
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from .models import Job, ScraperConfig

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
REQUEST_TIMEOUT = 20
PAUSE_BETWEEN_CALLS = 1.0

DUUNITORI_API = "https://duunitori.fi/api/v1/jobentries"

# Search queries sent to the Duunitori API. The {region} placeholder is
# replaced with the configured region slug.
DUUNITORI_QUERIES = [
    "insinööri", "ingenjör", "engineer", "projektipäällikkö",
    "projektledare", "project manager", "tekninen asiantuntija",
    "battery", "batteri", "lärare", "opettaja", "gymnasie", "lukio",
    "matematik", "developer", "automation", "energy", "specialist",
]

LINK_HREF_RE = re.compile(
    r"(job|jobs|career|position|vacanc|vacan|open|role|ledig|paikka|tehtav)",
    re.I,
)

NAV_TITLES = {"jobs", "careers", "open positions", "vacancies", "job openings"}


def _log(message: str) -> None:
    print(message, file=sys.stderr)


def in_region(location: str, municipalities: list[str]) -> bool:
    loc = (location or "").lower()
    return any(m.lower() in loc for m in municipalities)


def is_focus_employer(company: str, focus_employers: list[str]) -> bool:
    name = (company or "").lower()
    return any(e.lower() in name for e in focus_employers)


def fetch_duunitori(
    config: ScraperConfig,
    focus_employers: list[str],
) -> list[Job]:
    """Fetch job listings from the Duunitori public JSON API."""
    jobs: dict[str, Job] = {}
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    region = config.region

    for query in DUUNITORI_QUERIES:
        for page in range(1, config.max_pages_per_query + 1):
            url = (
                f"{DUUNITORI_API}/?search={requests.utils.quote(query)}"
                f"&area={region}&page={page}"
            )
            try:
                resp = session.get(url, timeout=REQUEST_TIMEOUT)
                resp.raise_for_status()
                data = resp.json()
            except Exception as exc:  # noqa: BLE001
                _log(f"  ! Duunitori '{query}' page {page} failed: {exc}")
                break

            results = data.get("results", [])
            for item in results:
                location = item.get("municipality_name") or ""
                company = (item.get("company_name") or "").strip()
                title = (item.get("heading") or "").strip()
                slug = item.get("slug") or ""
                link = (
                    f"https://duunitori.fi/tyopaikat/tyo/{slug}" if slug else ""
                )
                if not title or not link:
                    continue
                if not in_region(location, config.region_municipalities) and not is_focus_employer(
                    company, focus_employers
                ):
                    continue
                snippet = re.sub(r"<[^>]+>", " ", item.get("descr") or "")[:800]
                jobs[link] = Job(
                    title=title,
                    company=company or "(company not stated)",
                    location=location,
                    url=link,
                    source="Duunitori",
                    posted=(item.get("date_posted") or "")[:10],
                    description=snippet.strip(),
                )

            if not data.get("next"):
                break
            time.sleep(PAUSE_BETWEEN_CALLS)
        time.sleep(PAUSE_BETWEEN_CALLS)

    return list(jobs.values())


def fetch_html_sources(
    config: ScraperConfig,
    focus_employers: list[str],
) -> list[Job]:
    """Scrape job links from configured company career pages."""
    jobs: list[Job] = []
    for src in config.html_sources:
        try:
            resp = requests.get(
                src["url"],
                headers={"User-Agent": USER_AGENT},
                timeout=REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
        except Exception as exc:  # noqa: BLE001
            _log(f"  ! {src['name']} failed: {exc}")
            continue

        soup = BeautifulSoup(resp.text, "html.parser")
        seen: set[str] = set()
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if not LINK_HREF_RE.search(href):
                continue
            title = " ".join(a.get_text(" ", strip=True).split())
            if not title or len(title) < 4 or href in seen:
                continue
            if title.lower() in NAV_TITLES:
                continue
            seen.add(href)
            if href.startswith("/"):
                href = urljoin(src["url"], href)
            jobs.append(
                Job(
                    title=title,
                    company=src["name"],
                    location=f"{config.region} (check listing)",
                    url=href,
                    source=src["name"],
                )
            )
        time.sleep(PAUSE_BETWEEN_CALLS)
    return jobs


def dedupe(jobs: list[Job]) -> list[Job]:
    seen: set[str] = set()
    out: list[Job] = []
    for job in jobs:
        key = job.url.rstrip("/").lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(job)
    return out


def scrape_all(
    config: ScraperConfig,
    focus_employers: list[str],
    progress_callback=None,
) -> list[Job]:
    """Run all scrapers and return deduplicated jobs."""
    all_jobs: list[Job] = []

    if progress_callback:
        progress_callback("Fetching Duunitori listings...")
    duunitori_jobs = fetch_duunitori(config, focus_employers)
    _log(f"  {len(duunitori_jobs)} unique listings from Duunitori.")
    all_jobs.extend(duunitori_jobs)

    if config.include_html_sources and config.html_sources:
        if progress_callback:
            progress_callback("Scraping career pages...")
        html_jobs = fetch_html_sources(config, focus_employers)
        _log(f"  {len(html_jobs)} links from career pages.")
        all_jobs.extend(html_jobs)

    return dedupe(all_jobs)
