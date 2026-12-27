"""Job scraping: Duunitori, Jobly, LinkedIn, career pages, specific links.

Every scraper reports its outcome to a notification board: how many jobs
it returned, and any problem that stopped or degraded it (network error,
blocked site, empty results). The notifications are returned together
with the jobs so the GUI and reports can display them.
"""

from __future__ import annotations

import re
import sys
import time
from urllib.parse import urljoin, urlparse, parse_qsl, urlencode, urlunparse

import requests
from bs4 import BeautifulSoup

from .models import Job, Notification, ScraperConfig

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)
REQUEST_TIMEOUT = 20
PAUSE_BETWEEN_CALLS = 1.0

DUUNITORI_API = "https://duunitori.fi/api/v1/jobentries"
JOBLY_SEARCH = "https://www.jobly.fi/tyopaikat"
LINKEDIN_SEARCH = "https://www.linkedin.com/jobs/search/"

# Search queries sent to the job boards. Keep this list moderate: each
# query is paged and sites are asked politely (pauses between calls).
SEARCH_QUERIES = [
    "engineer", "insinööri", "developer", "automation", "energy",
    "project manager", "specialist", "tekninen asiantuntija",
]

LINK_HREF_RE = re.compile(
    r"(job|jobs|career|position|vacanc|vacan|open|role|ledig|paikka|tehtav)",
    re.I,
)

NAV_TITLES = {"jobs", "careers", "open positions", "vacancies", "job openings"}


def _log(message: str) -> None:
    print(message, file=sys.stderr)


def _session() -> requests.Session:
    session = requests.Session()
    session.headers.update({
        "User-Agent": USER_AGENT,
        "Accept-Language": "en,sv,fi;q=0.8",
    })
    return session


def in_region(location: str, municipalities: list[str]) -> bool:
    loc = (location or "").lower()
    return any(m.lower() in loc for m in municipalities)


def is_focus_employer(company: str, focus_employers: list[str]) -> bool:
    name = (company or "").lower()
    return any(e.lower() in name for e in focus_employers)


def _clean_linkedin_url(url: str) -> str:
    """Strip tracking parameters from a LinkedIn job URL."""
    parsed = urlparse(url)
    clean_query = urlencode([
        (k, v) for k, v in parse_qsl(parsed.query)
        if k in {"currentJobId", "jobId"}
    ])
    return urlunparse(
        (parsed.scheme, parsed.netloc, parsed.path, "", clean_query, "")
    )


# ---------------------------------------------------------------------------
# Duunitori
# ---------------------------------------------------------------------------

def fetch_duunitori(
    config: ScraperConfig, notify, progress
) -> list[Job]:
    """Fetch listings from the Duunitori public JSON API.

    With an empty search_area the API returns listings for all of Finland.
    """
    jobs: dict[str, Job] = {}
    session = _session()
    area = (config.search_area or "").strip()
    nationwide = not area or area.lower() == "finland"
    failures = 0

    for query in SEARCH_QUERIES:
        for page in range(1, config.max_pages_per_query + 1):
            params = {"search": query, "page": page}
            if not nationwide:
                params["area"] = area
            try:
                resp = session.get(
                    DUUNITORI_API, params=params, timeout=REQUEST_TIMEOUT
                )
                resp.raise_for_status()
                data = resp.json()
            except Exception as exc:  # noqa: BLE001
                failures += 1
                _log(f"  ! Duunitori '{query}' page {page} failed: {exc}")
                break

            for item in data.get("results", []):
                location = item.get("municipality_name") or ""
                company = (item.get("company_name") or "").strip()
                title = (item.get("heading") or "").strip()
                slug = item.get("slug") or ""
                link = (
                    f"https://duunitori.fi/tyopaikat/tyo/{slug}" if slug else ""
                )
                if not title or not link:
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

    if failures >= len(SEARCH_QUERIES):
        notify("error", "Duunitori",
               "all queries failed - no jobs were scraped from this source")
    elif failures:
        notify("warning", "Duunitori",
               f"{failures} of {len(SEARCH_QUERIES)} queries failed; "
               f"{len(jobs)} jobs were scraped from the remaining queries")
    elif not jobs:
        notify("warning", "Duunitori",
               "no jobs were scraped from this source (0 results)")
    else:
        notify("info", "Duunitori", f"{len(jobs)} jobs scraped")
    return list(jobs.values())


# ---------------------------------------------------------------------------
# LinkedIn (public HTML search pages)
# ---------------------------------------------------------------------------

def fetch_linkedin(config: ScraperConfig, notify, progress) -> list[Job]:
    """Scrape public LinkedIn job search pages (no login required).

    Uses the server-rendered results HTML. Location is Finland unless a
    search area is configured.
    """
    jobs: dict[str, Job] = {}
    session = _session()
    location = "Finland"
    failures = 0
    got_results = False

    for query in SEARCH_QUERIES:
        for page in range(config.max_pages_per_query):
            start = page * 25
            try:
                resp = session.get(
                    LINKEDIN_SEARCH,
                    params={
                        "keywords": query,
                        "location": location,
                        "start": start,
                    },
                    timeout=REQUEST_TIMEOUT,
                )
                resp.raise_for_status()
            except Exception as exc:  # noqa: BLE001
                failures += 1
                _log(f"  ! LinkedIn '{query}' start {start} failed: {exc}")
                break

            soup = BeautifulSoup(resp.text, "html.parser")
            cards = soup.select("div.base-search-card")
            if not cards:
                break
            got_results = True
            for card in cards:
                title_el = card.select_one("h3.base-search-card__title")
                link_el = card.select_one("a.base-card__full-link[href]")
                company_el = card.select_one("h4.base-search-card__subtitle")
                if not title_el or not link_el:
                    continue
                title = title_el.get_text(" ", strip=True)
                company = (
                    company_el.get_text(" ", strip=True)
                    if company_el else "(company not stated)"
                )
                url = _clean_linkedin_url(link_el["href"])
                if not title or url in jobs:
                    continue
                jobs[url] = Job(
                    title=title,
                    company=company,
                    location=location,
                    url=url,
                    source="LinkedIn",
                )
            time.sleep(PAUSE_BETWEEN_CALLS)
        time.sleep(PAUSE_BETWEEN_CALLS)

    if failures and not got_results:
        notify("error", "LinkedIn",
               "could not be reached - no jobs were scraped from this "
               f"source ({failures} failed request(s))")
    elif failures:
        notify("warning", "LinkedIn",
               f"{failures} request(s) failed; {len(jobs)} jobs were "
               "scraped from the rest")
    elif not jobs:
        notify("warning", "LinkedIn",
               "no jobs were scraped from this source (0 results)")
    else:
        notify("info", "LinkedIn", f"{len(jobs)} jobs scraped")
    return list(jobs.values())


# ---------------------------------------------------------------------------
# Jobly (best effort - the site may block automated requests)
# ---------------------------------------------------------------------------

def fetch_jobly(config: ScraperConfig, notify, progress) -> list[Job]:
    """Best-effort scrape of Jobly.fi search pages.

    Jobly uses bot protection; if requests are blocked the source is
    skipped with a notification and the other sources still run.
    """
    jobs: dict[str, Job] = {}
    session = _session()

    for query in SEARCH_QUERIES[:4]:
        try:
            resp = session.get(
                JOBLY_SEARCH,
                params={"search": query},
                timeout=REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
        except Exception as exc:  # noqa: BLE001
            detail = "blocked or unreachable"
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status:
                detail = f"HTTP {status}"
            notify("error", "Jobly",
                   f"could not be reached ({detail}) - no jobs were scraped "
                   "from this source; the other sources still ran")
            _log(f"  ! Jobly '{query}' failed: {exc} (source skipped)")
            return list(jobs.values())

        soup = BeautifulSoup(resp.text, "html.parser")
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if not LINK_HREF_RE.search(href):
                continue
            title = " ".join(a.get_text(" ", strip=True).split())
            if not title or len(title) < 4 or title.lower() in NAV_TITLES:
                continue
            if href.startswith("/"):
                href = urljoin(JOBLY_SEARCH, href)
            if href in jobs:
                continue
            jobs[href] = Job(
                title=title,
                company="Jobly listing",
                location="Finland (check listing)",
                url=href,
                source="Jobly",
            )
        time.sleep(PAUSE_BETWEEN_CALLS)

    if not jobs:
        notify("warning", "Jobly",
               "no jobs were scraped from this source (0 results)")
    else:
        notify("info", "Jobly", f"{len(jobs)} jobs scraped")
    return list(jobs.values())


# ---------------------------------------------------------------------------
# Employer career pages
# ---------------------------------------------------------------------------

def fetch_html_sources(config: ScraperConfig, notify, progress) -> list[Job]:
    """Scrape job links from configured company career pages."""
    jobs: list[Job] = []
    session = _session()
    for src in config.html_sources:
        name = src.get("name", src.get("url", "career page"))
        try:
            resp = session.get(src["url"], timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
        except Exception as exc:  # noqa: BLE001
            notify(
                "error", name,
                f"could not be reached ({exc}) - no jobs were scraped "
                "from this source",
            )
            _log(f"  ! {name} failed: {exc}")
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
                    company=name,
                    location=f"{config.search_area or 'Finland'} (check listing)",
                    url=href,
                    source=name,
                )
            )
        if seen:
            notify("info", name, f"{len(seen)} job link(s) scraped")
        else:
            notify(
                "warning", name,
                "reached the site but found no job links (the page may "
                "render its listings with JavaScript) - treat as empty",
            )
        time.sleep(PAUSE_BETWEEN_CALLS)
    return jobs


# ---------------------------------------------------------------------------
# Specific links
# ---------------------------------------------------------------------------

def fetch_specific_links(links: list[str], notify) -> list[Job]:
    """Fetch individual job posting URLs and extract basic metadata."""
    jobs: list[Job] = []
    session = _session()
    for url in links:
        url = url.strip()
        if not url:
            continue
        try:
            resp = session.get(url, timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
        except Exception as exc:  # noqa: BLE001
            notify("error", "Specific link",
                   f"could not be reached: {url} ({exc})")
            _log(f"  ! Specific link failed: {url}: {exc}")
            continue

        soup = BeautifulSoup(resp.text, "html.parser")
        title = ""
        og_title = soup.find("meta", property="og:title")
        if og_title and og_title.get("content"):
            title = og_title["content"].strip()
        if not title and soup.title and soup.title.string:
            title = soup.title.string.strip()
        if not title:
            notify("warning", "Specific link",
                   f"no title found, skipped: {url}")
            _log(f"  ! Specific link has no title, skipped: {url}")
            continue

        company = ""
        og_site = soup.find("meta", property="og:site_name")
        if og_site and og_site.get("content"):
            company = og_site["content"].strip()

        description = ""
        og_desc = soup.find("meta", attrs={"name": "description"}) or soup.find(
            "meta", property="og:description"
        )
        if og_desc and og_desc.get("content"):
            description = og_desc["content"].strip()[:800]

        jobs.append(
            Job(
                title=title,
                company=company or "(company not stated)",
                location="(see link)",
                url=url,
                source="Specific links",
                description=description,
            )
        )
        time.sleep(PAUSE_BETWEEN_CALLS)
    if links and jobs:
        notify("info", "Specific links", f"{len(jobs)} listing(s) fetched")
    return jobs


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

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
    progress_callback=None,
) -> tuple[list[Job], list[Notification]]:
    """Run all enabled scrapers.

    Returns (deduplicated jobs, notifications). Every source reports its
    outcome - job count, failures, or empty results - as a Notification.
    """
    all_jobs: list[Job] = []
    notifications: list[Notification] = []

    def progress(message: str) -> None:
        if progress_callback:
            progress_callback(message)
        _log(message)

    def notify(level: str, source: str, message: str) -> None:
        notifications.append(Notification(level=level, source=source,
                                          message=message))
        _log(f"  [{level}] {source}: {message}")

    if config.source_duunitori:
        progress("Fetching Duunitori listings...")
        duunitori_jobs = fetch_duunitori(config, notify, progress)
        all_jobs.extend(duunitori_jobs)

    if config.source_linkedin:
        progress("Scraping LinkedIn search pages...")
        linkedin_jobs = fetch_linkedin(config, notify, progress)
        all_jobs.extend(linkedin_jobs)

    if config.source_jobly:
        progress("Trying Jobly.fi...")
        jobly_jobs = fetch_jobly(config, notify, progress)
        all_jobs.extend(jobly_jobs)

    if config.source_career_sites and config.html_sources:
        progress("Scraping employer career pages...")
        html_jobs = fetch_html_sources(config, notify, progress)
        all_jobs.extend(html_jobs)

    if config.source_specific_links and config.specific_links:
        progress("Fetching specific links...")
        specific_jobs = fetch_specific_links(config.specific_links, notify)
        all_jobs.extend(specific_jobs)

    errors = [n for n in notifications if n.level == "error"]
    if errors:
        progress(
            f"Finished with {len(errors)} source problem(s) - "
            "see the Notifications tab."
        )
    return dedupe(all_jobs), notifications
