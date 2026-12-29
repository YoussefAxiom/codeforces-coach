"""Render a profile and a practice plan as text, Markdown or JSON."""

from __future__ import annotations

import json
from typing import Iterable

from .profile import Profile
from .recommend import Recommendation


def _bar(value: int, peak: int, width: int = 24) -> str:
    if peak <= 0:
        return ""
    filled = round(width * value / peak)
    return "#" * filled


def render_profile_text(profile: Profile, top_tags: int = 15) -> str:
    lines: list[str] = []
    lines.append(f"handle      : {profile.handle}")
    lines.append(f"rank        : {profile.rank}")
    lines.append(f"rating      : {profile.rating if profile.rating is not None else 'unrated'}")
    lines.append(f"max rating  : {profile.max_rating if profile.max_rating is not None else '-'}")
    lines.append(f"solved      : {profile.solved_total} problems")
    lines.append(f"next target : {profile.target_rating}")
    lines.append("")

    stats = sorted(profile.by_tag.values(), key=lambda s: (-s.solved, s.tag))[:top_tags]
    if stats:
        width = max(len(s.tag) for s in stats)
        lines.append(f"{'tag'.ljust(width)}  solved  tried  acc   hardest")
        for stat in stats:
            acc = f"{stat.accuracy * 100:4.0f}%"
            hardest = str(stat.hardest_solved) if stat.hardest_solved else "-"
            lines.append(
                f"{stat.tag.ljust(width)}  {stat.solved:6d}  {stat.attempted:5d}  {acc}  {hardest:>7}"
            )
    else:
        lines.append("no submissions yet")

    if profile.by_rating:
        lines.append("")
        lines.append("solved by difficulty")
        peak = max(profile.by_rating.values())
        for rating, count in sorted(profile.by_rating.items()):
            lines.append(f"  {rating:5d}  {count:3d}  {_bar(count, peak)}")
    return "\n".join(lines)


def render_profile_markdown(profile: Profile, top_tags: int = 20) -> str:
    lines: list[str] = []
    lines.append(f"## {profile.handle}")
    lines.append("")
    lines.append("| metric | value |")
    lines.append("| --- | --- |")
    lines.append(f"| rank | {profile.rank} |")
    lines.append(f"| current rating | {profile.rating if profile.rating is not None else 'unrated'} |")
    lines.append(f"| max rating | {profile.max_rating if profile.max_rating is not None else '-'} |")
    lines.append(f"| solved | {profile.solved_total} |")
    lines.append(f"| next target rating | {profile.target_rating} |")
    lines.append("")
    lines.append("| tag | solved | tried | accuracy | hardest solved |")
    lines.append("| --- | ---: | ---: | ---: | ---: |")
    for stat in sorted(profile.by_tag.values(), key=lambda s: (-s.solved, s.tag))[:top_tags]:
        hardest = stat.hardest_solved if stat.hardest_solved else "-"
        lines.append(
            f"| {stat.tag} | {stat.solved} | {stat.attempted} | {stat.accuracy * 100:.0f}% | {hardest} |"
        )
    return "\n".join(lines)


def render_recommendations_text(recommendations: Iterable[Recommendation], profile: Profile) -> str:
    recs = list(recommendations)
    if not recs:
        return "no unsolved problems matched the filters - widen --rating-window or clear --exclude-tag"
    lines = [f"next {len(recs)} problems for {profile.handle} (target {profile.target_rating})", ""]
    for i, rec in enumerate(recs, 1):
        lines.append(f"{i:2d}. {rec.name}  [{rec.rating}]  {', '.join(rec.tags)}")
        lines.append(f"    {rec.url}")
    return "\n".join(lines)


def render_recommendations_markdown(recommendations: Iterable[Recommendation]) -> str:
    recs = list(recommendations)
    lines = ["| # | problem | rating | tags | link |", "| ---: | --- | ---: | --- | --- |"]
    for i, rec in enumerate(recs, 1):
        lines.append(f"| {i} | {rec.name} | {rec.rating} | {', '.join(rec.tags)} | [solve]({rec.url}) |")
    return "\n".join(lines)


def render_full_markdown(profile: Profile, recommendations: Iterable[Recommendation]) -> str:
    return "\n\n".join(
        [
            "# Codeforces practice report",
            render_profile_markdown(profile),
            "## Recommended next problems",
            render_recommendations_markdown(recommendations),
        ]
    ) + "\n"


def to_json(profile: Profile, recommendations: Iterable[Recommendation] | None = None) -> str:
    payload: dict[str, object] = {"profile": profile.as_dict()}
    if recommendations is not None:
        payload["recommendations"] = [r.as_dict() for r in recommendations]
    return json.dumps(payload, indent=2, ensure_ascii=False)
