"""Turn raw Codeforces submissions into a skill profile."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable


@dataclass
class TagStat:
    tag: str
    solved: int = 0
    attempted: int = 0
    hardest_solved: int = 0
    unsolved: int = 0  # attempted but never accepted

    @property
    def accuracy(self) -> float:
        return self.solved / self.attempted if self.attempted else 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "tag": self.tag,
            "solved": self.solved,
            "attempted": self.attempted,
            "hardest_solved": self.hardest_solved,
            "unsolved": self.unsolved,
            "accuracy": round(self.accuracy, 3),
        }


@dataclass
class Profile:
    handle: str
    rating: int | None
    max_rating: int | None
    rank: str
    solved_total: int
    solved_ids: set[str] = field(default_factory=set)
    attempted_ids: set[str] = field(default_factory=set)
    by_tag: dict[str, TagStat] = field(default_factory=dict)
    by_rating: dict[int, int] = field(default_factory=dict)

    @property
    def target_rating(self) -> int:
        """The rating band worth practising next: a step above the best solved."""
        base = self.max_rating or self.rating or 800
        return base + 100

    def weakest_tags(self, minimum_attempts: int = 1) -> list[TagStat]:
        stats = [s for s in self.by_tag.values() if s.attempted >= minimum_attempts]
        return sorted(stats, key=lambda s: (s.solved, -s.unsolved, s.tag))

    def strongest_tags(self, limit: int = 5) -> list[TagStat]:
        stats = [s for s in self.by_tag.values() if s.solved > 0]
        return sorted(stats, key=lambda s: (-s.solved, s.tag))[:limit]

    def as_dict(self) -> dict[str, Any]:
        return {
            "handle": self.handle,
            "rating": self.rating,
            "max_rating": self.max_rating,
            "rank": self.rank,
            "solved_total": self.solved_total,
            "target_rating": self.target_rating,
            "by_tag": [s.as_dict() for s in sorted(self.by_tag.values(), key=lambda s: (-s.solved, s.tag))],
            "by_rating": dict(sorted(self.by_rating.items())),
        }


def problem_key(problem: dict[str, Any]) -> str:
    """A stable id for a problem: contestId + index, or the problemset name."""
    contest = problem.get("contestId")
    index = problem.get("index", "")
    if contest is not None:
        return f"{contest}{index}"
    return str(problem.get("name", ""))


def _problem_rating(problem: dict[str, Any]) -> int:
    return int(problem.get("rating") or 0)


def build_profile(info: dict[str, Any], submissions: Iterable[dict[str, Any]]) -> Profile:
    """Build a Profile from one user.info record and a list of user.status rows.

    Only submissions with verdict OK count as solved. Tags and difficulty come
    from the problem object attached to each submission.
    """
    profile = Profile(
        handle=info.get("handle", ""),
        rating=info.get("rating"),
        max_rating=info.get("maxRating"),
        rank=info.get("rank", "unrated"),
        solved_total=0,
    )

    seen: set[str] = set()
    tag_attempted: dict[str, set[str]] = {}
    tag_solved: dict[str, set[str]] = {}
    tag_unsolved: dict[str, set[str]] = {}

    for submission in submissions:
        problem = submission.get("problem") or {}
        key = problem_key(problem)
        if not key:
            continue
        tags = problem.get("tags") or []
        rating = _problem_rating(problem)
        profile.attempted_ids.add(key)

        # Count distinct problems per tag, not submissions: ten attempts on one
        # problem is one problem tried, and the accuracy column says so.
        for tag in tags:
            stat = profile.by_tag.setdefault(tag, TagStat(tag=tag))
            tag_attempted.setdefault(tag, set()).add(key)
            if submission.get("verdict") == "OK":
                tag_solved.setdefault(tag, set()).add(key)
            else:
                tag_unsolved.setdefault(tag, set()).add(key)

        if submission.get("verdict") == "OK" and key not in profile.solved_ids:
            profile.solved_ids.add(key)
            profile.solved_total += 1
            if rating:
                profile.by_rating[rating] = profile.by_rating.get(rating, 0) + 1
            for tag in tags:
                stat = profile.by_tag.setdefault(tag, TagStat(tag=tag))
                stat.hardest_solved = max(stat.hardest_solved, rating)

    for tag, stat in profile.by_tag.items():
        solved = tag_solved.get(tag, set())
        unsolved = tag_unsolved.get(tag, set()) - solved
        stat.solved = len(solved)
        stat.attempted = len(solved | unsolved)
        stat.unsolved = len(unsolved)

    return profile
