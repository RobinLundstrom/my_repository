"""CSV and console report generation with four ranked lists."""

from __future__ import annotations

import csv
import os
from datetime import date

from .models import Job, Notification
from .scorer import generate_overall_recommendation, scoring_explanation

TOP_N = 5


def filter_eligible(jobs: list[Job], threshold: int) -> list[Job]:
    """Return jobs scoring at or above the threshold, sorted by score."""
    eligible = [j for j in jobs if j.total_score >= threshold]
    return sorted(eligible, key=lambda j: (-j.total_score, j.title.lower()))


def top_by(jobs: list[Job], attr: str, n: int = TOP_N) -> list[Job]:
    """Return the top n jobs by a score attribute."""
    return sorted(
        jobs, key=lambda j: (-getattr(j, attr), j.title.lower())
    )[:n]


def ranked_lists(jobs: list[Job]) -> dict[str, list[Job]]:
    """Build the four ranked lists shown in reports."""
    return {
        "overall": top_by(jobs, "total_score"),
        "technical": top_by(jobs, "technical_fit"),
        "seniority": top_by(jobs, "seniority_fit"),
        "geographic": top_by(jobs, "geographic_fit"),
    }


def write_csv(jobs: list[Job], path: str, threshold: int,
              notifications: list[Notification] | None = None) -> str:
    """Write a structured CSV report.

    Sections:
      1. Overall best score (top 5, full details)
      2. Best technical fit (top 5)
      3. Best seniority fit (top 5)
      4. Best geographic fit (top 5)
      5. Recommendation summary
      6. Other jobs considered (score >= threshold)
      7. Scoring breakdown for the overall top 5
      8. Notifications (source problems and other events)
    """
    eligible = filter_eligible(jobs, threshold)
    lists = ranked_lists(eligible)
    overall = lists["overall"]
    overall_urls = {j.url for j in overall}
    rest = [j for j in eligible if j.url not in overall_urls]
    summary = generate_overall_recommendation(jobs, threshold)

    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)

        writer.writerow(["Job Scout Report"])
        writer.writerow(["Date", date.today().isoformat()])
        writer.writerow([])

        # Section 1: Overall best score
        writer.writerow(["OVERALL BEST SCORE - TOP 5"])
        writer.writerow([
            "Rank", "Title", "Company", "Location", "Posted", "Source",
            "URL", "Total Score %", "Technical Fit %", "Seniority Fit %",
            "Geographic Fit %", "Focus Region", "Detected Seniority",
            "Matched Keywords", "Recommendation",
        ])
        for i, job in enumerate(overall, 1):
            writer.writerow([
                i, job.title, job.company, job.location, job.posted or "n/a",
                job.source, job.url, job.score_percent,
                int(job.technical_fit), int(job.seniority_fit),
                int(job.geographic_fit),
                "yes" if job.in_focus_region else "no",
                job.seniority_detected,
                "; ".join(job.matched_keywords), job.recommendation,
            ])
        writer.writerow([])

        # Sections 2-4: dimension-specific top lists
        dimension_sections = [
            ("BEST TECHNICAL FIT - TOP 5", "technical", "Technical Fit %",
             "technical_fit"),
            ("BEST SENIORITY FIT - TOP 5", "seniority", "Seniority Fit %",
             "seniority_fit"),
            ("BEST GEOGRAPHIC FIT - TOP 5", "geographic", "Geographic Fit %",
             "geographic_fit"),
        ]
        for heading, key, score_label, attr in dimension_sections:
            writer.writerow([heading])
            writer.writerow([
                "Rank", "Title", "Company", "Location", "URL", score_label,
                "Total Score %",
            ])
            for i, job in enumerate(lists[key], 1):
                writer.writerow([
                    i, job.title, job.company, job.location, job.url,
                    int(getattr(job, attr)), job.score_percent,
                ])
            writer.writerow([])

        # Section 5: Recommendation summary
        writer.writerow(["RECOMMENDATION SUMMARY"])
        writer.writerow([summary])
        writer.writerow([])

        # Section 6: Other jobs considered
        writer.writerow([f"OTHER JOBS CONSIDERED (score >= {threshold}%)"])
        writer.writerow([
            "Title", "Company", "Location", "Posted", "Source", "URL",
            "Total Score %", "Technical Fit %", "Seniority Fit %",
            "Geographic Fit %", "Matched Keywords",
        ])
        for job in rest:
            writer.writerow([
                job.title, job.company, job.location, job.posted or "n/a",
                job.source, job.url, job.score_percent,
                int(job.technical_fit), int(job.seniority_fit),
                int(job.geographic_fit), "; ".join(job.matched_keywords),
            ])
        if not rest:
            writer.writerow(["(no additional jobs above threshold)"])
        writer.writerow([])

        # Section 7: Scoring breakdown for the overall top 5
        writer.writerow(["SCORING BREAKDOWN - OVERALL TOP 5"])
        for job in overall:
            writer.writerow([
                f"{job.title} - {job.company} ({job.score_percent}%)"
            ])
            for line in job.score_breakdown:
                writer.writerow([line])
            writer.writerow([])

        # Section 8: Notifications (source problems and other events)
        writer.writerow(["NOTIFICATIONS"])
        if notifications:
            for n in notifications:
                writer.writerow([n.format()])
        else:
            writer.writerow(["(no notifications from this scan)"])

    return path


def default_csv_path() -> str:
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(
        base_dir, f"job_matches_{date.today().isoformat()}.csv"
    )


def _print_job_line(job: Job, score_label: str, score_value: int) -> None:
    focus = " [FOCUS REGION]" if job.in_focus_region else ""
    print(
        f"  [{score_value:>3}%] {job.title} - {job.company} "
        f"({job.location}){focus}"
    )
    print(f"         {job.url}")


def print_report(jobs: list[Job], threshold: int,
                 notifications: list[Notification] | None = None) -> None:
    """Print a formatted report to stdout with the four ranked lists."""
    eligible = filter_eligible(jobs, threshold)
    lists = ranked_lists(eligible)

    print(f"\nFound {len(jobs)} listings, {len(eligible)} with score >= {threshold}%.\n")

    sections = [
        ("OVERALL BEST SCORE - TOP 5", "overall", "total_score",
         lambda j: j.score_percent),
        ("BEST TECHNICAL FIT - TOP 5", "technical", "technical_fit",
         lambda j: int(j.technical_fit)),
        ("BEST SENIORITY FIT - TOP 5", "seniority", "seniority_fit",
         lambda j: int(j.seniority_fit)),
        ("BEST GEOGRAPHIC FIT - TOP 5", "geographic", "geographic_fit",
         lambda j: int(j.geographic_fit)),
    ]
    for heading, key, _attr, value_fn in sections:
        print("=" * 70)
        print(heading)
        print("=" * 70)
        entries = lists[key]
        if not entries:
            print("  (no jobs above threshold)")
        for job in entries:
            _print_job_line(job, "", value_fn(job))
        print()

    print("=" * 70)
    print("SCORING BREAKDOWN - OVERALL TOP 5")
    print("=" * 70)
    for job in lists["overall"]:
        print(f"  {job.title} - {job.company} ({job.score_percent}%)")
        for line in job.score_breakdown:
            print(f"    - {line}")
        print()

    print("=" * 70)
    print("RECOMMENDATION SUMMARY")
    print("=" * 70)
    print(generate_overall_recommendation(jobs, threshold))

    print("\n" + "=" * 70)
    print("NOTIFICATIONS")
    print("=" * 70)
    if notifications:
        for n in notifications:
            print("  " + n.format())
    else:
        print("  (no notifications from this scan)")

    overall_urls = {j.url for j in lists["overall"]}
    rest = [j for j in eligible if j.url not in overall_urls]
    if rest:
        print("\n" + "=" * 70)
        print(f"OTHER JOBS CONSIDERED (score >= {threshold}%)")
        print("=" * 70)
        for job in rest:
            print(f"  [{job.score_percent}%] {job.title} - {job.company} ({job.location})")
