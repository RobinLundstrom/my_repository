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
    total_score: float = 0.0  # 0-100 weighted + region multiplier
    matched_keywords: list[str] = field(default_factory=list)
    seniority_detected: str = ""
    recommendation: str = ""
    in_focus_region: bool = False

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

    # Empty or "finland" = search all of Finland. Otherwise a Duunitori
    # area slug such as "vaasa" narrows the search.
    search_area: str = ""
    region_municipalities: list[str] = field(default_factory=list)
    max_pages_per_query: int = 2
    # Source toggles
    source_duunitori: bool = True
    source_jobly: bool = True
    source_linkedin: bool = True
    source_career_sites: bool = True
    source_specific_links: bool = False
    # Explicit job URLs to fetch and score directly.
    specific_links: list[str] = field(default_factory=list)
    # Employer career pages (HTML scraping).
    html_sources: list[dict] = field(default_factory=list)


@dataclass
class ScoringConfig:
    """Editable scoring weights and region multiplier."""

    w_technical: float = 40.0
    w_seniority: float = 30.0
    w_geographic: float = 30.0
    # Applied to the total score when the job is in a focus region.
    # 1.0 = no effect, 1.2 = +20%.
    region_multiplier: float = 1.0
