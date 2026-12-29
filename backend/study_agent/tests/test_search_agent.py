"""Tests for the Study Agent course-search planning, ranking and routing."""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from backend.study_agent.agents import course_search, routing, web_search
from backend.study_agent.agents.base import AgentContext


def result(title: str, url: str, snippet: str = "", provider: str = "tavily",
           score: float | None = 0.8) -> dict:
    return {"title": title, "url": url, "snippet": snippet,
            "provider": provider, "score": score}


class PlanTests(unittest.TestCase):
    def test_default_plan_prioritises_youtube_and_cleans_topic(self) -> None:
        plan = web_search.build_search_plan("Find me a free course about data structures please")
        self.assertEqual(plan.topic, "data structures")
        self.assertEqual(plan.platforms, ())
        self.assertTrue(plan.free_only)
        queries = web_search.plan_queries(plan)
        self.assertEqual(queries[0].purpose, "youtube")
        self.assertIn("youtube.com", queries[0].include_domains)
        self.assertIn("coursera.org", queries[1].include_domains)

    def test_explicit_platform_english_and_arabic(self) -> None:
        plan = web_search.build_search_plan("Search for machine learning courses on Coursera")
        self.assertEqual([p.id for p in plan.platforms], ["coursera"])
        self.assertEqual(plan.topic, "machine learning")
        queries = web_search.plan_queries(plan)
        self.assertEqual(len(queries), 1)
        self.assertEqual(queries[0].include_domains, ("coursera.org",))

        arabic = web_search.build_search_plan("ابحث لي عن دورات ذكاء اصطناعي على كورسيرا")
        self.assertEqual([p.id for p in arabic.platforms], ["coursera"])
        self.assertEqual(arabic.language, "ar")
        self.assertIn("ذكاء اصطناعي", arabic.topic)

        youtube_ar = web_search.build_search_plan("عايز شرح هياكل بيانات على اليوتيوب")
        self.assertEqual([p.id for p in youtube_ar.platforms], ["youtube"])
        self.assertIn("هياكل بيانات", youtube_ar.topic)

    def test_negation_and_generic_domain(self) -> None:
        plan = web_search.build_search_plan("Find algebra courses, not YouTube")
        self.assertEqual(plan.platforms, ())
        self.assertEqual([p.id for p in plan.exclude_platforms], ["youtube"])
        self.assertNotIn("youtube", [q.purpose for q in web_search.plan_queries(plan)])

        arabic = web_search.build_search_plan("ابحث عن دورات جبر بدون يوتيوب")
        self.assertEqual([p.id for p in arabic.exclude_platforms], ["youtube"])

        generic = web_search.build_search_plan("Find calculus tutorials on example.edu")
        self.assertEqual([p.id for p in generic.platforms], ["example.edu"])
        self.assertEqual(web_search.plan_queries(generic)[0].include_domains, ("example.edu",))

    def test_topic_fallback_uses_section_titles_only(self) -> None:
        plan = web_search.build_search_plan(
            "Find similar courses that explain this topic more deeply",
            section_titles=["Backpropagation", "Gradient Descent"],
        )
        self.assertIn("Backpropagation", plan.topic)
        self.assertNotIn("similar", plan.topic)

    def test_level_and_language_detection(self) -> None:
        plan = web_search.build_search_plan("عايز كورس بايثون للمبتدئين مجاني")
        self.assertEqual(plan.language, "ar")
        self.assertEqual(plan.level, "beginner")
        self.assertTrue(plan.free_only)
        self.assertIn("بايثون", plan.topic)


class ProviderTests(unittest.TestCase):
    def test_tavily_payload_domains_score_and_snippet_cap(self) -> None:
        payload = {}

        def fake_post(url, body, headers, timeout=25.0):
            payload.update(body)
            payload["_headers"] = headers
            return {"results": [{
                "title": "ML Course", "url": "https://www.coursera.org/learn/ml",
                "content": "x" * 900, "score": 0.91,
            }]}

        with patch.dict(os.environ, {"TAVILY_API_KEY": " test-key "}), \
                patch.object(web_search, "_post_json", side_effect=fake_post):
            results = web_search._search_tavily(
                "machine learning course", 12,
                include_domains=("coursera.org",), exclude_domains=("youtube.com",))
        self.assertEqual(payload["include_domains"], ["coursera.org"])
        self.assertEqual(payload["exclude_domains"], ["youtube.com"])
        self.assertEqual(payload["max_results"], 12)
        self.assertEqual(payload["_headers"]["Authorization"], "Bearer test-key")
        self.assertEqual(results[0]["score"], 0.91)
        self.assertEqual(len(results[0]["snippet"]), 600)

    def test_whitespace_key_is_not_configured(self) -> None:
        with patch.dict(os.environ, {"TAVILY_API_KEY": "   ", "EXA_API_KEY": ""}):
            self.assertEqual(web_search.configured_provider(), "keyless")

    def test_tavily_failure_falls_back_to_keyless(self) -> None:
        keyless = [result("DS Playlist", "https://www.youtube.com/playlist?list=PL1",
                          provider="duckduckgo", score=None)]
        with patch.dict(os.environ, {"TAVILY_API_KEY": "key", "EXA_API_KEY": ""}), \
                patch.object(web_search, "_search_tavily",
                             side_effect=web_search.WebSearchError("tavily down")), \
                patch.object(web_search, "_search_keyless", return_value=keyless):
            results = web_search.search_web("data structures", courses_only=True)
        self.assertEqual(results[0]["provider"], "duckduckgo")

    def test_tavily_empty_falls_back_too(self) -> None:
        keyless = [result("DS", "https://www.youtube.com/watch?v=abc",
                          provider="duckduckgo", score=None)]
        with patch.dict(os.environ, {"TAVILY_API_KEY": "key", "EXA_API_KEY": ""}), \
                patch.object(web_search, "_search_tavily", return_value=[]), \
                patch.object(web_search, "_search_keyless", return_value=keyless):
            self.assertEqual(web_search.search_web("ds")[0]["provider"], "duckduckgo")


class RankingTests(unittest.TestCase):
    def test_youtube_first_mix_and_dedupe(self) -> None:
        plan = web_search.build_search_plan("Find data structures courses")
        raw = [
            result("Data Structures Course", "https://www.coursera.org/learn/data-structures"),
            result("Data Structures Full Course",
                   "https://youtu.be/abc123?si=tracking&utm_source=x"),
            result("Data Structures Full Course",
                   "https://www.youtube.com/watch?v=abc123&feature=share"),
            result("Data Structures Playlist",
                   "https://www.youtube.com/playlist?list=PL9"),
            result("Data Structures Specialization",
                   "https://www.coursera.org/specializations/data-structures"),
            result("Top 10 Best Data Structures Courses",
                   "https://random-blog.example/top-data-structures-courses"),
            result("Data Structures", "https://www.pinterest.com/pin/123"),
            result("Data Structures Short", "https://www.youtube.com/shorts/xyz"),
        ]
        ranked = web_search.rank_results(raw, plan, limit=5)
        urls = [item["url"] for item in ranked]
        self.assertEqual(len(urls), len(set(urls)))
        self.assertIn("https://www.youtube.com/watch?v=abc123", urls)
        self.assertNotIn("https://www.youtube.com/watch?v=abc123&feature=share", urls)
        self.assertTrue(all("pinterest" not in url for url in urls))
        youtube_first = [item["platform"] for item in ranked]
        self.assertEqual(youtube_first[0], "youtube")
        self.assertGreaterEqual(youtube_first.count("youtube"), 2)
        self.assertTrue(all(item["kind"] for item in ranked))

    def test_explicit_coursera_only(self) -> None:
        plan = web_search.build_search_plan("Machine learning courses on Coursera")
        raw = [
            result("Machine Learning", "https://www.youtube.com/watch?v=ml1"),
            result("Machine Learning Specialization",
                   "https://www.coursera.org/specializations/machine-learning"),
            result("Machine Learning Course", "https://www.udemy.com/course/ml/"),
        ]
        ranked = web_search.rank_results(raw, plan)
        self.assertEqual([item["platform"] for item in ranked], ["coursera"])

    def test_canonical_url_validation(self) -> None:
        self.assertIsNone(web_search.canonical_url("javascript:alert(1)"))
        self.assertIsNone(web_search.canonical_url("https://nodot/path"))
        self.assertEqual(
            web_search.canonical_url("https://youtu.be/abc?si=x"),
            "https://www.youtube.com/watch?v=abc",
        )


class ListingAndRoutingTests(unittest.TestCase):
    def test_arabic_listing_and_markdown_escaping(self) -> None:
        plan = web_search.build_search_plan("ابحث عن دورات هياكل بيانات")
        results = web_search.rank_results(
            [result("شرح [هياكل] بيانات", "https://www.youtube.com/playlist?list=PL1",
                    "شرح كامل")],
            plan,
        )
        listing = course_search.format_listing(results, plan)
        self.assertIn("يوتيوب", listing)
        self.assertIn(r"\[هياكل\]", listing)
        self.assertIn("https://www.youtube.com/playlist?list=PL1", listing)

    def test_model_notes_with_links_are_discarded(self) -> None:
        ctx = AgentContext(owner_id="s1", message="Find data structures courses",
                           history=[], file_ids=[], files=[])
        plan = web_search.build_search_plan(ctx.message)
        results = web_search.rank_results(
            [result("Data Structures", "https://www.youtube.com/watch?v=abc")], plan)
        with patch.object(course_search, "call_model",
                          return_value='{"notes": {"1": "see https://evil.example/x"}}'):
            self.assertEqual(course_search._model_notes(ctx, results, plan), {})
        with patch.object(course_search, "call_model",
                          return_value='{"notes": {"1": "Covers the core structures."}}'):
            self.assertEqual(course_search._model_notes(ctx, results, plan),
                             {1: "Covers the core structures."})

    def test_routing_search_beats_video_generation(self) -> None:
        self.assertEqual(routing.classify_intent("Find a YouTube video course about graphs"),
                         "course_search")
        self.assertEqual(routing.classify_intent("YouTube videos about backpropagation"),
                         "course_search")
        self.assertEqual(routing.classify_intent("دورات على اليوتيوب عن هياكل البيانات"),
                         "course_search")
        self.assertEqual(routing.classify_intent("ابحث لي عن شرح على كورسيرا"),
                         "course_search")
        self.assertEqual(routing.classify_intent("Turn this lecture into a 7-minute video"),
                         "video")
        self.assertEqual(routing.classify_intent("اصنع فيديو شرح"), "video")
        self.assertEqual(routing.classify_intent("Explain backpropagation to me"), "tutor")


if __name__ == "__main__":
    unittest.main()


class CleanSnippetTests(unittest.TestCase):
    def test_strips_page_markdown_boilerplate_and_title_repeat(self) -> None:
        from backend.study_agent.agents.web_search import clean_snippet

        raw = ("# Data Structures and Algorithms with Visualizations – Full Course (Java) "
               "## Channel: Dinesh Varyani (verified) ### Description Watch all my "
               "playlist here: Data Structures and Algorithms Course playlist")
        cleaned = clean_snippet(
            raw, "Data Structures and Algorithms with Visualizations – Full Course (Java)")
        self.assertNotIn("#", cleaned)
        self.assertNotIn("Channel:", cleaned)
        self.assertTrue(cleaned.startswith("Dinesh Varyani") or "Watch all" in cleaned)

    def test_truncates_on_word_boundary(self) -> None:
        from backend.study_agent.agents.web_search import clean_snippet

        cleaned = clean_snippet("word " * 100, limit=50)
        self.assertLessEqual(len(cleaned), 51)
        self.assertTrue(cleaned.endswith("…"))

    def test_arabic_topic_not_mangled_by_overlapping_platform_spans(self) -> None:
        from backend.study_agent.agents.web_search import build_search_plan

        plan = build_search_plan("دورات على اليوتيوب عن هياكل البيانات")
        self.assertEqual(plan.topic, "هياكل البيانات")
        self.assertEqual([p.id for p in plan.platforms], ["youtube"])
