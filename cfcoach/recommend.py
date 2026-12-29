"""Pick the next problems worth solving, from the whole Codeforces problemset."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from .profile import Profile, problem_key


@dataclass
class Recommendation:
    name: str
    contest_id: int | None
    index: str
    rating: int
    tags: list[str]
    score: float
    url: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "contest_id": self.contest_id,
            "index": self.index,
            "rating": self.rating,
            "tags": self.tags,
            "score": round(self.score, 3),
            "url": self.url,
        }


def problem_url(contest_id: int | None, index: str) -> str:
    if contest_id is None:
        return ""
    return f"https://codeforces.com/problemset/problem/{contest_id}/{index}"


def score_problem(problem: dict[str, Any], profile: Profile, rating_low: int, rating_high: int) -> float | None:
    """Score one unsolved problem, or return None when it is out of scope.

    The score rewards:
      * tags the solver is weak in (few solves, some failed attempts),
      * a rating close to the target band,
      * problems from the last two years' contests a little less (older ones are
        still fine, but fresh problems are more likely to be discussed widely).
    """
    key = problem_key(problem)
    if key in profile.solved_ids:
        return None
    rating = int(problem.get("rating") or 0)
    if rating == 0 or rating < rating_low or rating > rating_high:
        return None

    tags = problem.get("tags") or []
    if not tags:
        return None

    solved_total = max(profile.solved_total, 1)
    weakness = 0.0
    for tag in tags:
        stat = profile.by_tag.get(tag)
        if stat is None:
            weakness += 1.0  # never touched: the biggest gap there is
        else:
            share = stat.solved / solved_total
            weakness += max(0.0, 1.0 - share * 3.0)
            if stat.unsolved:
                weakness += 0.2 * min(stat.unsolved, 5)
    weakness /= len(tags)

    distance = abs(rating - profile.target_rating)
    band = max(100.0, (rating_high - rating_low) / 2.0)
    closeness = max(0.0, 1.0 - distance / band)

    return round(weakness * 0.65 + closeness * 0.35, 4)


def recommend(
    problems: Iterable[dict[str, Any]],
    profile: Profile,
    count: int = 10,
    rating_window: tuple[int, int] = (-200, 300),
    exclude_tags: Iterable[str] = (),
) -> list[Recommendation]:
    low = max(800, profile.target_rating + rating_window[0])
    high = profile.target_rating + rating_window[1]
    excluded = set(exclude_tags)

    scored: list[Recommendation] = []
    for problem in problems:
        tags = set(problem.get("tags") or [])
        if excluded & tags:
            continue
        score = score_problem(problem, profile, low, high)
        if score is None:
            continue
        contest_id = problem.get("contestId")
        index = problem.get("index", "")
        scored.append(
            Recommendation(
                name=problem.get("name", ""),
                contest_id=contest_id,
                index=index,
                rating=int(problem.get("rating") or 0),
                tags=sorted(tags),
                score=score,
                url=problem_url(contest_id, index),
            )
        )

    # Highest score first; break ties by lower rating so the plan starts easy.
    scored.sort(key=lambda r: (-r.score, r.rating, r.name))
    return scored[:count]
