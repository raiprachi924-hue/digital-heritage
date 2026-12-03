from collections import Counter

from ..models import Site, Favorite

GENERIC_WORDS = {
    "century", "dynasty", "empire", "ancient", "annual", "festival", "tradition",
    "origins", "folk", "held", "month", "codified", "era", "with",
}


def _period_words(text):
    if not text:
        return set()
    cleaned = "".join(c.lower() if c.isalpha() else " " for c in text)
    return {w for w in cleaned.split() if len(w) > 3 and w not in GENERIC_WORDS}


def _popularity(site):
    # A tiny tie-breaker so popular entries rank slightly higher
    return min(site.view_count or 0, 100) / 1000


def similar_sites(site, limit=3):
    """Content-based similarity: same category, same state, shared period words."""
    base_words = _period_words(site.period)
    others = Site.query.filter(Site.site_id != site.site_id).all()

    def score(s):
        points = 0
        if s.category_id == site.category_id:
            points += 3
        if s.state and s.state == site.state:
            points += 2
        if base_words & _period_words(s.period):
            points += 1
        return points + _popularity(s)

    return sorted(others, key=score, reverse=True)[:limit]


def recommend_for_user(user_id, limit=6):
    """Returns (sites, personalised). Learns from the user's favorites."""
    favs = (
        Site.query.join(Favorite, Favorite.site_id == Site.site_id)
        .filter(Favorite.user_id == user_id)
        .all()
    )

    if not favs:
        popular = Site.query.order_by(Site.view_count.desc(), Site.is_featured.desc()).limit(limit).all()
        return popular, False

    category_weight = Counter(s.category_id for s in favs)
    state_weight = Counter(s.state for s in favs if s.state)
    period_words = set()
    for s in favs:
        period_words |= _period_words(s.period)
    fav_ids = {s.site_id for s in favs}

    candidates = Site.query.filter(~Site.site_id.in_(fav_ids)).all()

    def score(s):
        points = 2 * category_weight[s.category_id]
        points += state_weight[s.state] if s.state else 0
        if period_words & _period_words(s.period):
            points += 1
        return points + _popularity(s)

    return sorted(candidates, key=score, reverse=True)[:limit], True