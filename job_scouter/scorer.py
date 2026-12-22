"""CV matching and scoring.

Three dimensions, each scored 0-100:

- Technical fit: keyword/skill overlap between job and CV
- Seniority fit: match between CV seniority and job seniority signals
- Geographic fit: location match against preferred regions

The dimensions are combined with user-editable weights (normalized to
sum to 100%). Jobs in a user-defined focus region additionally receive
a user-editable score multiplier.
"""

from __future__ import annotations

import re

from .config import NEGATIVE_KEYWORDS
from .models import CVProfile, Job, ScoringConfig

# Seniority signal words mapped to levels. Explicit level words
# (senior, junior, lead...) carry more weight than role nouns.
SENIORITY_SIGNALS: dict[str, list[tuple[str, int]]] = {
    "junior": [
        ("junior", 3), ("trainee", 3), ("intern", 3), ("graduate", 2),
        ("entry level", 3), ("nuorempi", 3), ("yngre", 3),
    ],
    "middle": [
        ("engineer", 1), ("specialist", 1), ("asiantuntija", 1),
        ("insinööri", 1), ("ingenjör", 1),
    ],
    "senior": [
        ("senior", 3), ("principal", 3), ("erityisasiantuntija", 2),
        ("expert", 1),
    ],
    "lead": [
        ("lead", 3), ("manager", 2), ("päällikkö", 3), ("chef", 2),
        ("head of", 3), ("projektipäällikkö", 3), ("project manager", 3),
        ("projektledare", 3), ("team lead", 3), ("group manager", 3),
    ],
}

# Order for comparing seniority levels.
SENIORITY_ORDER = ["junior", "middle", "senior", "lead"]


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-zäöå0-9+.#]+", text.lower()))


def detect_job_seniority(text: str) -> str:
    """Guess the seniority level of a job posting from its text."""
    lowered = text.lower()
    scores = {level: 0 for level in SENIORITY_ORDER}
    for level, signals in SENIORITY_SIGNALS.items():
        for signal, weight in signals:
            count = lowered.count(signal)
            scores[level] += count * weight
    best = max(scores, key=lambda k: scores[k])
    if scores[best] == 0:
        return "middle"
    return best


def seniority_fit(cv_level: str, job_level: str) -> float:
    """Score how well the CV seniority matches the job seniority (0-100).

    Exact match = 100. Adjacent level = 60. Two levels off = 25.
    Three+ levels off = 0.
    """
    try:
        cv_idx = SENIORITY_ORDER.index(cv_level)
        job_idx = SENIORITY_ORDER.index(job_level)
    except ValueError:
        return 50.0
    diff = abs(cv_idx - job_idx)
    if diff == 0:
        return 100.0
    if diff == 1:
        return 60.0
    if diff == 2:
        return 25.0
    return 0.0


def technical_fit(job: Job, cv: CVProfile) -> tuple[float, list[str]]:
    """Score technical keyword overlap between job and CV (0-100)."""
    job_text = f"{job.title} {job.company} {job.description}".lower()
    job_tokens = _tokenize(job_text)

    # Gather all CV keywords: explicit list + skills + tokens from CV text.
    cv_keywords = set(k.lower() for k in cv.keywords)
    cv_keywords.update(s.lower() for s in cv.skills)
    cv_tokens = _tokenize(cv.full_text)

    matched: list[str] = []
    for kw in cv_keywords:
        if not kw:
            continue
        if kw in job_text or kw in job_tokens:
            matched.append(kw)

    # Also match individual CV tokens that appear in the job posting,
    # but only meaningful ones (length >= 4, not generic stopwords).
    stopwords = {
        "the", "and", "for", "with", "from", "that", "this", "have",
        "will", "you", "your", "our", "are", "was", "were", "been",
        "work", "working", "job", "jobs", "role", "new", "using",
    }
    for token in cv_tokens:
        if len(token) >= 4 and token not in stopwords and token in job_tokens:
            matched.append(token)

    matched = sorted(set(matched))

    # Negative keywords penalize the score.
    negative_hits = [n for n in NEGATIVE_KEYWORDS if n in job_text]

    if not cv_keywords and not cv_tokens:
        return 0.0, []

    # Score: ratio of matched keywords relative to CV keyword count,
    # scaled to 0-100. Cap at 100.
    base = len(cv_keywords) if cv_keywords else max(len(cv_tokens), 1)
    ratio = min(len(matched) / base, 1.0)
    score = ratio * 100.0
    if negative_hits:
        score = max(0.0, score - 20.0 * len(negative_hits))
    return score, matched


def in_focus_region(job: Job, cv: CVProfile, municipalities: list[str]) -> bool:
    """Check whether the job location matches a focus region string.

    Focus regions are free-text (e.g. "vaasa", "mustasaari"), so users
    can list both regions and individual municipalities.
    """
    location = (job.location or "").lower()
    if not location:
        return False
    for region in cv.preferred_regions:
        region = region.lower().strip()
        if region and region in location:
            return True
    return False


def geographic_fit(job: Job, cv: CVProfile, municipalities: list[str]) -> float:
    """Score geographic match (0-100)."""
    location = (job.location or "").lower()
    preferred = [r.lower().strip() for r in cv.preferred_regions if r.strip()]

    if not preferred:
        # No preference stated: neutral score.
        return 50.0

    for region in preferred:
        if region in location:
            return 100.0

    # Partial credit: job location mentions a known municipality of a
    # focus region's area but not the exact region name.
    known = [m for m in municipalities if m.lower() in location]
    if known:
        return 40.0

    return 0.0


def normalized_weights(scoring: ScoringConfig) -> tuple[float, float, float]:
    """Return weights normalized to sum to 1.0 (equal thirds if all zero)."""
    wt = max(scoring.w_technical, 0.0)
    ws = max(scoring.w_seniority, 0.0)
    wg = max(scoring.w_geographic, 0.0)
    total = wt + ws + wg
    if total <= 0:
        return 1 / 3, 1 / 3, 1 / 3
    return wt / total, ws / total, wg / total


def score_job(
    job: Job,
    cv: CVProfile,
    municipalities: list[str],
    scoring: ScoringConfig,
) -> Job:
    """Score a single job against the CV profile. Modifies and returns job."""
    tech, matched = technical_fit(job, cv)
    geo = geographic_fit(job, cv, municipalities)

    job_text = f"{job.title} {job.description}"
    job_seniority = detect_job_seniority(job_text)
    sen = seniority_fit(cv.seniority_level, job_seniority)

    wt, ws, wg = normalized_weights(scoring)
    total = tech * wt + sen * ws + geo * wg

    focus = in_focus_region(job, cv, municipalities)
    if focus and scoring.region_multiplier > 0:
        total *= scoring.region_multiplier
    total = min(total, 100.0)

    job.technical_fit = round(tech, 1)
    job.seniority_fit = round(sen, 1)
    job.geographic_fit = round(geo, 1)
    job.total_score = round(total, 1)
    job.matched_keywords = matched
    job.seniority_detected = job_seniority
    job.in_focus_region = focus

    # Per-job recommendation.
    if job.total_score >= 70:
        job.recommendation = "Strong match - worth applying"
    elif job.total_score >= 50:
        job.recommendation = "Good match - consider applying"
    elif job.total_score >= 30:
        job.recommendation = "Partial match - maybe worth a look"
    else:
        job.recommendation = "Weak match - low priority"

    return job


def score_jobs(
    jobs: list[Job],
    cv: CVProfile,
    municipalities: list[str],
    scoring: ScoringConfig,
) -> list[Job]:
    return [score_job(j, cv, municipalities, scoring) for j in jobs]


def generate_overall_recommendation(scored_jobs: list[Job], threshold: int) -> str:
    """Generate a summary recommendation based on all scored jobs."""
    eligible = [j for j in scored_jobs if j.total_score >= threshold]
    if not eligible:
        return (
            "No jobs met the minimum score threshold. "
            "Consider broadening your search region or keywords."
        )

    strong = [j for j in eligible if j.total_score >= 70]
    good = [j for j in eligible if 50 <= j.total_score < 70]

    lines = []
    if strong:
        lines.append(
            f"{len(strong)} strong match(es) found. "
            "These are worth applying for - prioritize them."
        )
    if good:
        lines.append(
            f"{len(good)} good match(es) found. "
            "Worth reviewing and applying if time permits."
        )
    if not strong and not good:
        lines.append(
            f"{len(eligible)} partial match(es) found. "
            "Scores are moderate - consider updating your CV keywords "
            "to improve matching."
        )

    top = max(eligible, key=lambda j: j.total_score)
    lines.append(
        f"Top recommendation: {top.title} at {top.company} "
        f"(score {top.score_percent}%)."
    )
    return " ".join(lines)
