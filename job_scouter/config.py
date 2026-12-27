"""Configuration management - load/save user settings to settings.json."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field

from .models import CVProfile, ScraperConfig, ScoringConfig

SETTINGS_FILENAME = "settings.json"

# Default municipalities for the Vaasa region (Finnish/Swedish names).
DEFAULT_VAASA_MUNICIPALITIES = [
    "vaasa", "mustasaari", "korsholm", "närpiö", "närpes", "korsnäs",
    "maalahti", "malax", "vöyri", "vörå", "isokyrö", "laihia",
    "uusikaarlepyy", "nykarleby", "luoto", "kronoby", "kruunupyy",
    "pietarsaari", "jakobstad", "pedersöre",
]

DEFAULT_HTML_SOURCES = [
    {
        "name": "VEO",
        "url": "https://veo.global/careers/",
        "link_hints": ("job", "career", "position", "vacan", "open", "role"),
    },
    {
        "name": "Arctial",
        "url": "https://www.arctial.com/careers/",
        "link_hints": ("job", "career", "position", "vacan", "open", "role"),
    },
    {
        "name": "Wärtsilä careers",
        "url": "https://careers.wartsila.com/search/jobs",
        "link_hints": ("job", "position", "search"),
    },
    {
        "name": "Hitachi Energy careers",
        "url": "https://careers.hitachienergy.com/search/jobs",
        "link_hints": ("job", "position", "search"),
    },
    {
        "name": "ABB careers",
        "url": "https://global.abb/group/en/careers",
        "link_hints": ("job", "career", "position", "vacan"),
    },
]

DEFAULT_KEYWORDS = [
    "engineer", "developer", "specialist", "automation", "energy",
    "project manager", "technical advisor", "battery", "materials",
    "r&d", "test engineer", "plc", "instrument", "marin", "robotics",
]

NEGATIVE_KEYWORDS = [
    "receptionist", "sales representative", "summer worker",
    "personligt assistent", "städare", "kassaspelare",
]

SENIORITY_LEVELS = ["junior", "middle", "senior", "lead"]

SOURCE_LABELS = {
    "source_duunitori": "Duunitori.fi",
    "source_jobly": "Jobly.fi",
    "source_linkedin": "LinkedIn",
    "source_career_sites": "Employer career sites",
    "source_specific_links": "Specific links",
}


@dataclass
class AppSettings:
    cv: CVProfile = field(default_factory=CVProfile)
    scraper: ScraperConfig = field(default_factory=ScraperConfig)
    scoring: ScoringConfig = field(default_factory=ScoringConfig)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "AppSettings":
        cv_data = data.get("cv", {})
        scraper_data = data.get("scraper", {})
        scoring_data = data.get("scoring", {})
        cv = CVProfile(
            full_text=cv_data.get("full_text", ""),
            keywords=cv_data.get("keywords", DEFAULT_KEYWORDS),
            seniority_level=cv_data.get("seniority_level", "middle"),
            years_experience=cv_data.get("years_experience", 5),
            skills=cv_data.get("skills", []),
            preferred_regions=cv_data.get("preferred_regions", []),
            focus_employers=cv_data.get("focus_employers", []),
            avoid_keywords=cv_data.get(
                "avoid_keywords", list(NEGATIVE_KEYWORDS)
            ),
            min_score_threshold=cv_data.get("min_score_threshold", 30),
        )
        scraper = ScraperConfig(
            search_area=scraper_data.get("search_area", ""),
            region_municipalities=scraper_data.get(
                "region_municipalities", DEFAULT_VAASA_MUNICIPALITIES
            ),
            max_pages_per_query=scraper_data.get("max_pages_per_query", 2),
            source_duunitori=scraper_data.get("source_duunitori", True),
            source_jobly=scraper_data.get("source_jobly", True),
            source_linkedin=scraper_data.get("source_linkedin", True),
            source_career_sites=scraper_data.get("source_career_sites", True),
            source_specific_links=scraper_data.get("source_specific_links", False),
            specific_links=scraper_data.get("specific_links", []),
            html_sources=scraper_data.get("html_sources", DEFAULT_HTML_SOURCES),
        )
        scoring = ScoringConfig(
            w_technical=scoring_data.get("w_technical", 40.0),
            w_seniority=scoring_data.get("w_seniority", 30.0),
            w_geographic=scoring_data.get("w_geographic", 30.0),
            region_multiplier=scoring_data.get("region_multiplier", 1.0),
        )
        return cls(cv=cv, scraper=scraper, scoring=scoring)


def settings_path() -> str:
    """Return the path to settings.json next to the package."""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_dir, SETTINGS_FILENAME)


def load_settings() -> AppSettings:
    path = settings_path()
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return AppSettings.from_dict(data)
        except (json.JSONDecodeError, OSError):
            pass
    return default_settings()


def save_settings(settings: AppSettings) -> None:
    path = settings_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(settings.to_dict(), f, indent=2, ensure_ascii=False)


def default_settings() -> AppSettings:
    cv = CVProfile(
        keywords=list(DEFAULT_KEYWORDS),
        seniority_level="middle",
        years_experience=5,
        preferred_regions=["vaasa"],
        focus_employers=[
            "wärtsilä", "wartsila", "abb", "arctial", "hitachi",
            "veo", "danfoss", "vexve", "enevo", "novia", "kongsberg",
            "wilo", "vaisala", "vaasan sähkö",
        ],
        avoid_keywords=list(NEGATIVE_KEYWORDS),
        min_score_threshold=30,
    )
    scraper = ScraperConfig(
        search_area="",
        region_municipalities=list(DEFAULT_VAASA_MUNICIPALITIES),
        html_sources=[dict(s) for s in DEFAULT_HTML_SOURCES],
    )
    scoring = ScoringConfig()
    return AppSettings(cv=cv, scraper=scraper, scoring=scoring)


__all__ = [
    "AppSettings",
    "load_settings",
    "save_settings",
    "default_settings",
    "DEFAULT_KEYWORDS",
    "NEGATIVE_KEYWORDS",
    "SENIORITY_LEVELS",
    "SOURCE_LABELS",
]
