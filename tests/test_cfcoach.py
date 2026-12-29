"""Unit tests. They never touch the network: fixtures and a fake fetcher only."""

from __future__ import annotations

import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from cfcoach.api import CodeforcesClient, CodeforcesError
from cfcoach.cli import main as cli_main
from cfcoach.profile import build_profile, problem_key
from cfcoach.recommend import recommend, score_problem
from cfcoach.report import render_full_markdown, render_profile_text, to_json

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def demo_profile():
    return build_profile(load("user_info.json")["result"][0], load("user_status.json")["result"])


class ProfileTests(unittest.TestCase):
    def test_counts_only_accepted_as_solved(self):
        profile = demo_profile()
        self.assertEqual(profile.solved_total, 18)
        self.assertIn("189A", profile.attempted_ids)
        self.assertNotIn("189A", profile.solved_ids)

    def test_tag_statistics(self):
        profile = demo_profile()
        dp = profile.by_tag["dp"]
        self.assertEqual(dp.solved, 0)
        self.assertEqual(dp.unsolved, 2)  # 189A and 580A never passed
        self.assertEqual(profile.by_tag["implementation"].solved, 10)
        self.assertEqual(profile.by_tag["math"].hardest_solved, 1000)

    def test_target_rating_is_a_step_above_max(self):
        self.assertEqual(demo_profile().target_rating, 964)

    def test_weakest_tags_start_with_unpractised_ones(self):
        weakest = [s.tag for s in demo_profile().weakest_tags()]
        self.assertIn("dp", weakest[:3])

    def test_problem_key_falls_back_to_name(self):
        self.assertEqual(problem_key({"contestId": 4, "index": "A"}), "4A")
        self.assertEqual(problem_key({"name": "No contest id"}), "No contest id")

    def test_profile_json_round_trip(self):
        payload = json.loads(to_json(demo_profile()))
        self.assertEqual(payload["profile"]["handle"], "demo")
        self.assertEqual(payload["profile"]["solved_total"], 18)


class RecommendTests(unittest.TestCase):
    def setUp(self):
        self.profile = demo_profile()
        self.problems = load("problemset.json")["result"]["problems"]

    def test_never_recommends_a_solved_problem(self):
        recs = recommend(self.problems, self.profile, count=10, rating_window=(-400, 900))
        recommended_ids = {f"{r.contest_id}{r.index}" for r in recs}
        self.assertFalse(recommended_ids & self.profile.solved_ids)

    def test_respects_the_rating_window(self):
        recs = recommend(self.problems, self.profile, count=10, rating_window=(-200, 300))
        for rec in recs:
            self.assertGreaterEqual(rec.rating, 800)
            self.assertLessEqual(rec.rating, 1264)

    def test_excluded_tags_are_dropped(self):
        recs = recommend(self.problems, self.profile, count=10, exclude_tags=["dp"])
        for rec in recs:
            self.assertNotIn("dp", rec.tags)

    def test_weak_tags_score_higher_than_strong_ones(self):
        window = (800, 1300)
        dp_problem = {"contestId": 1, "index": "B", "name": "dp", "rating": 1000, "tags": ["dp"]}
        impl_problem = {"contestId": 2, "index": "B", "name": "impl", "rating": 1000, "tags": ["implementation"]}
        dp_score = score_problem(dp_problem, self.profile, *window)
        impl_score = score_problem(impl_problem, self.profile, *window)
        self.assertIsNotNone(dp_score)
        self.assertIsNotNone(impl_score)
        self.assertGreater(dp_score, impl_score)

    def test_results_are_ordered_by_score(self):
        recs = recommend(self.problems, self.profile, count=5, rating_window=(-400, 900))
        scores = [r.score for r in recs]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_unrated_problems_are_skipped(self):
        problem = {"contestId": 9, "index": "Z", "name": "unrated", "tags": ["dp"]}
        self.assertIsNone(score_problem(problem, self.profile, 800, 1200))


class FilterTests(unittest.TestCase):
    def setUp(self):
        self.profile = demo_profile()
        self.problems = load("problemset.json")["result"]["problems"]

    def test_rating_window_accepts_the_documented_flag_form(self):
        # The README example must survive argparse: --rating-window=-200,200
        with tempfile.TemporaryDirectory() as tmp:
            client = mock.Mock()
            client.user_info.return_value = load("user_info.json")["result"][0]
            client.user_status.return_value = load("user_status.json")["result"]
            client.problemset_problems.return_value = load("problemset.json")["result"]
            with mock.patch("cfcoach.cli.CodeforcesClient", return_value=client):
                buffer = io.StringIO()
                with redirect_stdout(buffer):
                    code = cli_main([
                        "--handle", "demo", "--cache-dir", tmp, "recommend",
                        "--count", "3", "--rating-window=-200,200", "--exclude-tag", "dp",
                    ])
        self.assertEqual(code, 0)
        output = buffer.getvalue()
        self.assertIn("next 3 problems", output)
        self.assertNotIn("dp", output)

    def test_report_uses_the_same_filters_as_recommend(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "report.md"
            client = mock.Mock()
            client.user_info.return_value = load("user_info.json")["result"][0]
            client.user_status.return_value = load("user_status.json")["result"]
            client.problemset_problems.return_value = load("problemset.json")["result"]
            with mock.patch("cfcoach.cli.CodeforcesClient", return_value=client):
                with redirect_stdout(io.StringIO()):
                    cli_main([
                        "--handle", "demo", "--cache-dir", tmp, "report",
                        "--out", str(out), "--count", "2",
                        "--rating-window=-400,400", "--exclude-tag", "graphs",
                    ])
            text = out.read_text(encoding="utf-8")
        self.assertIn("Recommended next problems", text)
        self.assertNotIn("graphs", text)

    def test_zero_count_is_rejected(self):
        with mock.patch("cfcoach.cli.CodeforcesClient"):
            with redirect_stdout(io.StringIO()):
                code = cli_main(["--handle", "demo", "recommend", "--count", "0"])
        self.assertEqual(code, 2)

    def test_json_includes_contest_and_index(self):
        payload = json.loads(to_json(self.profile, recommend(self.problems, self.profile, count=1)))
        rec = payload["recommendations"][0]
        self.assertIn("contest_id", rec)
        self.assertIn("index", rec)
        self.assertTrue(rec["url"].startswith("https://codeforces.com/problemset/problem/"))


class ApiTests(unittest.TestCase):
    def test_cache_prevents_a_second_network_call(self):
        calls = []

        def fake_fetch(method, params):
            calls.append((method, params))
            return {"status": "OK", "result": [{"handle": "demo"}]}

        with tempfile.TemporaryDirectory() as tmp:
            client = CodeforcesClient(cache_dir=tmp, fetch=fake_fetch)
            client.user_info("demo")
            client.user_info("demo")
            self.assertEqual(len(calls), 1)
            self.assertEqual(client.cache_hits, 1)

    def test_stale_cache_is_ignored(self):
        calls = []

        def fake_fetch(method, params):
            calls.append(method)
            return {"status": "OK", "result": [{"handle": "demo"}]}

        with tempfile.TemporaryDirectory() as tmp:
            client = CodeforcesClient(cache_dir=tmp, ttl_seconds=0, fetch=fake_fetch)
            client.user_info("demo")
            time.sleep(0.01)
            client.user_info("demo")
            self.assertEqual(len(calls), 2)

    def test_failed_status_raises(self):
        def fake_fetch(method, params):
            return {"status": "FAILED", "comment": "handle: User with handle x not found"}

        with tempfile.TemporaryDirectory() as tmp:
            client = CodeforcesClient(cache_dir=tmp, fetch=fake_fetch)
            with self.assertRaises(CodeforcesError) as ctx:
                client.user_info("x")
            self.assertIn("not found", str(ctx.exception))

    def test_paging_parameter_is_sent_as_from(self):
        seen = {}

        def fake_fetch(method, params):
            seen.update(params)
            return {"status": "OK", "result": []}

        with tempfile.TemporaryDirectory() as tmp:
            client = CodeforcesClient(cache_dir=tmp, fetch=fake_fetch)
            client.user_status("demo", count=50000)
            self.assertIn("from", seen)
            self.assertNotIn("from_", seen)
            self.assertEqual(seen["count"], "10000")  # the API page cap

    def test_failed_answers_are_not_cached(self):
        calls = []

        def fake_fetch(method, params):
            calls.append(method)
            return {"status": "FAILED", "comment": "Call limit exceeded"}

        with tempfile.TemporaryDirectory() as tmp:
            client = CodeforcesClient(cache_dir=tmp, fetch=fake_fetch)
            for _ in range(2):
                with self.assertRaises(CodeforcesError):
                    client.user_info("demo")
            self.assertEqual(len(calls), 2)  # a transient error is retried, not cached

    def test_unknown_handle_raises(self):
        def fake_fetch(method, params):
            return {"status": "OK", "result": []}

        with tempfile.TemporaryDirectory() as tmp:
            client = CodeforcesClient(cache_dir=tmp, fetch=fake_fetch)
            with self.assertRaises(CodeforcesError):
                client.user_info("nobody")


class ReportTests(unittest.TestCase):
    def test_text_report_mentions_handle_and_target(self):
        text = render_profile_text(demo_profile())
        self.assertIn("demo", text)
        self.assertIn("next target", text)

    def test_markdown_report_has_tables(self):
        profile = demo_profile()
        problems = load("problemset.json")["result"]["problems"]
        md = render_full_markdown(profile, recommend(problems, profile, count=3))
        self.assertIn("| tag | solved | tried |", md)
        self.assertIn("## Recommended next problems", md)


class CliTests(unittest.TestCase):
    def test_profile_command_prints_a_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = mock.Mock()
            client.user_info.return_value = load("user_info.json")["result"][0]
            client.user_status.return_value = load("user_status.json")["result"]
            with mock.patch("cfcoach.cli.CodeforcesClient", return_value=client):
                buffer = io.StringIO()
                with redirect_stdout(buffer):
                    code = cli_main(["--handle", "demo", "--cache-dir", tmp, "profile"])
        self.assertEqual(code, 0)
        self.assertIn("solved", buffer.getvalue())

    def test_bad_rating_window_is_a_clear_error(self):
        client = mock.Mock()
        client.user_info.return_value = load("user_info.json")["result"][0]
        client.user_status.return_value = load("user_status.json")["result"]
        with mock.patch("cfcoach.cli.CodeforcesClient", return_value=client):
            with self.assertRaises(SystemExit):
                cli_main(["--handle", "demo", "recommend", "--rating-window", "300,-200"])


if __name__ == "__main__":
    unittest.main()
