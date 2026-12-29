"""Command line interface: cfcoach profile | recommend | report."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .api import CodeforcesClient, CodeforcesError
from .profile import build_profile
from .recommend import recommend
from .report import (
    render_full_markdown,
    render_profile_markdown,
    render_profile_text,
    render_recommendations_text,
    to_json,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cfcoach",
        description="Read a Codeforces profile and get a practice plan from it.",
    )
    parser.add_argument("--handle", required=True, help="Codeforces handle, e.g. Youssef_CS")
    parser.add_argument("--cache-dir", default=None, help="where to cache API answers")
    parser.add_argument("--ttl", type=int, default=6 * 60 * 60, help="cache lifetime in seconds")
    parser.add_argument("--no-cache", action="store_true", help="ignore the disk cache")

    sub = parser.add_subparsers(dest="command", required=True)

    profile_cmd = sub.add_parser("profile", help="show the skill profile")
    profile_cmd.add_argument("--tags", type=int, default=15, help="how many tags to print")
    profile_cmd.add_argument("--json", action="store_true", help="print JSON")

    recommend_cmd = sub.add_parser("recommend", help="suggest the next problems to solve")
    recommend_cmd.add_argument("--count", type=int, default=10)
    recommend_cmd.add_argument(
        "--rating-window",
        default="-200,300",
        help="min,max offset from the target rating, e.g. -200,300",
    )
    recommend_cmd.add_argument("--exclude-tag", action="append", default=[])
    recommend_cmd.add_argument("--json", action="store_true")

    report_cmd = sub.add_parser("report", help="write a Markdown report")
    report_cmd.add_argument("--out", default="report.md", help="output file, or - for stdout")
    report_cmd.add_argument("--count", type=int, default=10)
    report_cmd.add_argument(
        "--rating-window",
        default="-200,300",
        help="same filter as recommend, so a saved report matches the terminal output",
    )
    report_cmd.add_argument("--exclude-tag", action="append", default=[])
    return parser


def parse_window(text: str) -> tuple[int, int]:
    try:
        low, high = (int(part.strip()) for part in text.split(",", 1))
    except ValueError as exc:
        raise SystemExit(f"--rating-window needs two numbers like -200,300 (got {text!r})") from exc
    if low > high:
        raise SystemExit("--rating-window low must be <= high")
    return low, high


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if getattr(args, "count", 1) < 1:
        print("error: --count must be 1 or more", file=sys.stderr)
        return 2
    client = CodeforcesClient(
        cache_dir=args.cache_dir,
        ttl_seconds=args.ttl,
        use_cache=not args.no_cache,
    )

    try:
        info = client.user_info(args.handle)
        submissions = client.user_status(args.handle)
    except CodeforcesError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    profile = build_profile(info, submissions)

    if args.command == "profile":
        print(to_json(profile) if args.json else render_profile_text(profile, args.tags))
        return 0

    if args.command == "recommend":
        window = parse_window(args.rating_window)
        problemset = client.problemset_problems().get("problems", [])
        recs = recommend(
            problemset,
            profile,
            count=args.count,
            rating_window=window,
            exclude_tags=args.exclude_tag,
        )
        print(to_json(profile, recs) if args.json else render_recommendations_text(recs, profile))
        return 0

    if args.command == "report":
        problemset = client.problemset_problems().get("problems", [])
        window = parse_window(args.rating_window)
        recs = recommend(
            problemset,
            profile,
            count=args.count,
            rating_window=window,
            exclude_tags=args.exclude_tag,
        )
        text = render_full_markdown(profile, recs)
        if args.out == "-":
            print(text)
        else:
            Path(args.out).write_text(text, encoding="utf-8")
            print(f"wrote {args.out}")
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
