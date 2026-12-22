"""Data models for the job scouter application."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Job:
    """A single job listing."""

    title: str
    company: str
    location: str
    url: str
    source: str
    posted: str = ""
    description: str = ""
    # Scoring results (filled by scorer)
    technical_fit: float = 0.0  # 0-100
    seniority_fit: float = 0.0  # 0-100
    geographic_fit: float = 0.0  # 0-100
    total_score: float = 0.0  # 0-100 weighted
    matched_keywords: list[str] = field(default_factory=list)
    seniority_detected: str = ""
    recommendation: str = ""

    @property
    def score_percent(self) -> int:
        return int(round(self.total_score))


@dataclass
class CVProfile:
    """User's CV profile used for matching."""

    full_text: str = ""
    keywords: list[str] = field(default_factory=list)
    seniority_level: str = "middle"  # junior, middle, senior, lead
    years_experience: int = 5
    skills: list[str] = field(default_factory=list)
    preferred_regions: list[str] = field(default_factory=list)
    focus_employers: list[str] = field(default_factory=list)
    min_score_threshold: int = 30


@dataclass
class ScraperConfig:
    """Configuration for job scraping."""

    region: str = "vaasa"
    region_municipalities: list[str] = field(default_factory=list)
    max_pages_per_query: int = 2
    include_html_sources: bool = True
    html_sources: list[dict] = field(default_factory=list)
