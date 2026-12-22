"""CSV and console report generation."""

from __future__ import annotations

import csv
import os
from datetime import date

from .models import Job
from .scorer import generate_overall_recommendation

TOP_N = 5


def filter_eligible(jobs: list[Job], threshold: int) -> list[Job]:
    """Return jobs scoring at or above the threshold, sorted by score."""
    eligible = [j for j in jobs if j.total_score >= threshold]
    return sorted(eligible, key=lambda j: (-j.total_score, j.title.lower()))


def write_csv(jobs: list[Job], path: str, threshold: int) -> str:
    """Write a structured CSV report.

    Sections:
      1. Top 5 jobs with full details
      2. Recommendation summary
      3. Other jobs considered (score >= threshold)
    """
    eligible = filter_eligible(jobs, threshold)
    top5 = eligible[:TOP_N]
    rest = eligible[TOP_N:]
    overall = generate_overall_recommendation(jobs, threshold)

    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)

        # Header
        writer.writerow(["Job Scout Report"])
        writer.writerow(["Date", date.today().isoformat()])
        writer.writerow([])

        # Section 1: Top 5
        writer.writerow(["TOP 5 RECOMMENDED JOBS"])
        writer.writerow([
            "Rank", "Title", "Company", "Location", "Posted", "Source",
            "URL", "Total Score %", "Technical Fit %", "Seniority Fit %",
            "Geographic Fit %", "Detected Seniority", "Matched Keywords",
            "Recommendation",
        ])
        for i, job in enumerate(top5, 1):
            writer.writerow([
                i, job.title, job.company, job.location, job.posted or "n/a",
                job.source, job.url, job.score_percent,
                int(job.technical_fit), int(job.seniority_fit),
                int(job.geographic_fit), job.seniority_detected,
                "; ".join(job.matched_keywords), job.recommendation,
            ])
        writer.writerow([])

        # Section 2: Recommendation summary
        writer.writerow(["RECOMMENDATION SUMMARY"])
        writer.writerow([overall])
        writer.writerow([])

        # Section 3: Other jobs considered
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

    return path


def default_csv_path() -> str:
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(
        base_dir, f"job_matches_{date.today().isoformat()}.csv"
    )


def print_report(jobs: list[Job], threshold: int) -> None:
    """Print a formatted report to stdout."""
    eligible = filter_eligible(jobs, threshold)
    top5 = eligible[:TOP_N]
    rest = eligible[TOP_N:]

    print(f"\nFound {len(jobs)} listings, {len(eligible)} with score >= {threshold}%.\n")

    print("=" * 70)
    print("TOP 5 RECOMMENDED JOBS")
    print("=" * 70)
    for i, job in enumerate(top5, 1):
        print(f"\n[{i}] [{job.score_percent}%] {job.title}")
        print(f"     {job.company} | {job.location} | {job.posted or 'n/a'} | {job.source}")
        print(f"     {job.url}")
        print(
            f"     Technical: {int(job.technical_fit)}% | "
            f"Seniority: {int(job.seniority_fit)}% ({job.seniority_detected}) | "
            f"Geographic: {int(job.geographic_fit)}%"
        )
        if job.matched_keywords:
            print(f"     Matched: {', '.join(job.matched_keywords)}")
        print(f"     -> {job.recommendation}")

    print("\n" + "=" * 70)
    print("RECOMMENDATION SUMMARY")
    print("=" * 70)
    print(generate_overall_recommendation(jobs, threshold))

    if rest:
        print("\n" + "=" * 70)
        print(f"OTHER JOBS CONSIDERED (score >= {threshold}%)")
        print("=" * 70)
        for job in rest:
            print(f"  [{job.score_percent}%] {job.title} - {job.company} ({job.location})")
