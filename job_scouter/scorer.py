"""CV matching and scoring.

Three dimensions, each scored 0-100:

- Technical fit: keyword/skill overlap between job and CV
- Seniority fit: match between CV seniority and job seniority signals
- Geographic fit: location match against preferred regions

The dimensions are combined with user-editable weights (normalized to
sum to 100%). Jobs in a user-defined focus region additionally receive
a user-editable score multiplier.

Every scored job also gets a human-readable breakdown (job.score_breakdown)
showing exactly how its total was computed, so a 100% score can always be
traced back to the matches that produced it.
"""

from __future__ import annotations

import re

from .config import NEGATIVE_KEYWORDS
from .models import CVProfile, Job, ScoringConfig

# A posting that matches every CV keyword still should not automatically
# score 100%. The ratio is computed against at least this many keywords,
# so a short keyword list cannot saturate the score.
MIN_KEYWORD_BASE = 8
# Penalty per avoid-keyword hit (user-defined and built-in lists).
AVOID_HIT_PENALTY = 25.0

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


def technical_fit(job: Job, cv: CVProfile) -> tuple[float, list[str], dict]:
    """Score technical keyword overlap between job and CV (0-100).

    Returns (score, matched keywords, details dict used for the breakdown).
    """
    job_text = f"{job.title} {job.company} {job.description}".lower()
    job_tokens = _tokenize(job_text)

    # Gather all CV keywords: explicit list + skills + tokens from CV text.
    cv_keywords = set(k.lower() for k in cv.keywords)
    cv_keywords.update(s.lower() for s in cv.skills)
    cv_tokens = _tokenize(cv.full_text)

    keyword_matches: list[str] = []
    for kw in sorted(cv_keywords):
        if not kw:
            continue
        if kw in job_text or kw in job_tokens:
            keyword_matches.append(kw)

    # Also match individual CV tokens that appear in the job posting,
    # but only meaningful ones (length >= 4, not generic stopwords).
    # Token matches are weaker evidence than explicit keywords and count
    # for half in the ratio below.
    stopwords = {
        "the", "and", "for", "with", "from", "that", "this", "have",
        "will", "you", "your", "our", "are", "was", "were", "been",
        "work", "working", "job", "jobs", "role", "new", "using",
    }
    token_matches: list[str] = []
    for token in sorted(cv_tokens):
        if len(token) >= 4 and token not in stopwords and token in job_tokens:
            token_matches.append(token)

    matched = sorted(set(keyword_matches) | set(token_matches))

    if not cv_keywords and not cv_tokens:
        return 0.0, [], {"keyword_matches": [], "token_matches": [], "base": 0}

    # Base: the explicit keyword list, but never fewer than
    # MIN_KEYWORD_BASE. This prevents a 3-keyword list from reaching 100%
    # just by matching all three words.
    base = max(len(cv_keywords), MIN_KEYWORD_BASE, 1)
    weighted = len(keyword_matches) + 0.5 * len(token_matches)
    ratio = min(weighted / base, 1.0)
    score = ratio * 100.0

    details = {
        "keyword_matches": keyword_matches,
        "token_matches": [t for t in token_matches if t not in keyword_matches],
        "base": base,
        "ratio": ratio,
        "thin_posting": not job.description.strip(),
    }
    return score, matched, details


def avoid_keyword_hits(job: Job, cv: CVProfile) -> list[str]:
    """Return avoid-keywords found in the posting title or description."""
    text = f"{job.title} {job.description}".lower()
    hits = []
    for kw in list(cv.avoid_keywords) + list(NEGATIVE_KEYWORDS):
        kw = (kw or "").lower().strip()
        if kw and kw in text and kw not in hits:
            hits.append(kw)
    return hits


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
    tech, matched, details = technical_fit(job, cv)
    geo = geographic_fit(job, cv, municipalities)

    job_text = f"{job.title} {job.description}"
    job_seniority = detect_job_seniority(job_text)
    sen = seniority_fit(cv.seniority_level, job_seniority)

    wt, ws, wg = normalized_weights(scoring)
    total = tech * wt + sen * ws + geo * wg

    avoid_hits = avoid_keyword_hits(job, cv)
    if avoid_hits:
        total -= AVOID_HIT_PENALTY * len(avoid_hits)

    focus = in_focus_region(job, cv, municipalities)
    multiplier_applied = False
    if focus and scoring.region_multiplier > 0:
        if scoring.region_multiplier != 1.0:
            multiplier_applied = True
        total *= scoring.region_multiplier
    total = max(0.0, min(total, 100.0))

    job.technical_fit = round(tech, 1)
    job.seniority_fit = round(sen, 1)
    job.geographic_fit = round(geo, 1)
    job.total_score = round(total, 1)
    job.matched_keywords = matched
    job.seniority_detected = job_seniority
    job.in_focus_region = focus
    job.avoid_hits = avoid_hits

    # Human-readable breakdown of every step above.
    pct = lambda w: f"{w * 100:.0f}%"  # noqa: E731
    breakdown = [
        (
            f"Technical: {tech:.0f}% x weight {pct(wt)} = {tech * wt:.1f} pts. "
            f"Matched {len(details['keyword_matches'])} explicit keyword(s) "
            f"({', '.join(details['keyword_matches']) or 'none'}) and "
            f"{len(details['token_matches'])} weak CV-word match(es) "
            f"({', '.join(details['token_matches'][:10]) or 'none'}) out of a "
            f"base of {details['base']} (explicit keywords, minimum "
            f"{MIN_KEYWORD_BASE})."
        )
    ]
    if details.get("thin_posting"):
        breakdown.append(
            "Note: this posting has no description text, so the technical "
            "match is based on the title only - open the link to verify."
        )
    breakdown.append(
        f"Seniority: {sen:.0f}% x weight {pct(ws)} = {sen * ws:.1f} pts. "
        f"CV level '{cv.seniority_level}' vs detected level "
        f"'{job_seniority}' (exact 100, adjacent 60, two off 25)."
    )
    if geo == 100.0:
        geo_note = "location contains a preferred region"
    elif geo == 40.0:
        geo_note = "location mentions a known nearby municipality"
    elif geo == 50.0:
        geo_note = "no preferred regions configured, neutral score"
    else:
        geo_note = "location outside preferred regions"
    breakdown.append(
        f"Geographic: {geo:.0f}% x weight {pct(wg)} = {geo * wg:.1f} pts "
        f"({geo_note}: '{job.location or 'unknown'}')."
    )
    if avoid_hits:
        breakdown.append(
            f"Avoid-keyword penalty: -{AVOID_HIT_PENALTY:.0f} x "
            f"{len(avoid_hits)} for hit(s): {', '.join(avoid_hits)}."
        )
    if multiplier_applied:
        breakdown.append(
            f"Focus-region multiplier: x{scoring.region_multiplier} applied."
        )
    breakdown.append(f"TOTAL: {total:.1f} -> {job.score_percent}%.")
    job.score_breakdown = breakdown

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


def scoring_explanation() -> str:
    """A short explanation of how the scoring works, for reports and GUI."""
    return (
        "HOW THE SCORING WORKS\n"
        "Each job gets three 0-100 dimension scores:\n"
        "1. Technical fit - how many of your CV keywords appear in the\n"
        "   posting (title + description). Explicit keywords from the\n"
        "   Keywords setting count fully; other words from your CV text\n"
        "   count half. The ratio is computed against at least\n"
        f"   {MIN_KEYWORD_BASE} keywords, so a short keyword list cannot\n"
        "   reach 100% just by matching everything.\n"
        "2. Seniority fit - the posting's detected level (junior/middle/\n"
        "   senior/lead) is compared to your configured level: exact match\n"
        "   100, one level off 60, two off 25, three off 0.\n"
        "3. Geographic fit - 100 if the location contains a preferred\n"
        "   region, 40 if it mentions a known nearby municipality,\n"
        "   otherwise 0 (50 if no regions are configured).\n"
        "Total = weighted average (default 40% technical, 30% seniority,\n"
        "30% geographic), then minus "
        f"{AVOID_HIT_PENALTY:.0f} points per avoid-keyword hit, then the\n"
        "focus-region multiplier, capped at 0-100. Every job's Results\n"
        "entry shows this calculation line by line."
    )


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
