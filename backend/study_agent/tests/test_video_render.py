"""Video renderer tests: audio-first timing, sync states, checkpoints.

TTS is mocked with generated tone audio so no network is needed; the encode
smoke test uses the real ffmpeg from imageio-ffmpeg when available.
"""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.study_agent import video_render
from backend.study_agent.agents import video as video_agent


def _ffmpeg_available() -> bool:
    try:
        video_render._ffmpeg_exe()
        return True
    except Exception:
        return False


def _tone_wav(path: Path, seconds: float = 1.2) -> Path:
    subprocess.run(
        [
            video_render._ffmpeg_exe(), "-y", "-f", "lavfi",
            "-i", f"sine=frequency=440:sample_rate=48000",
            "-t", str(seconds), "-ac", "1", "-c:a", "pcm_s16le", str(path),
        ],
        check=True, capture_output=True,
    )
    return path


class SpokenTextTests(unittest.TestCase):
    def test_clean_spoken_text_strips_markdown_urls_and_citations(self) -> None:
        cleaned = video_render.clean_spoken_text(
            "## **Gradient descent**, e.g. see [the docs](https://example.com/x) [1]. "
            "Loss = 50% & lr -> 0.01"
        )
        self.assertNotIn("http", cleaned)
        self.assertNotIn("[1]", cleaned)
        self.assertNotIn("**", cleaned)
        self.assertIn("for example", cleaned)
        self.assertIn("50 percent", cleaned)
        self.assertIn("equals", cleaned)

    def test_long_narration_is_chunked_not_truncated(self) -> None:
        sentences = [f"Sentence number {i} explains one small idea clearly." for i in range(80)]
        chunks = video_render.chunk_sentences(sentences)
        flattened = [sentence for group in chunks for sentence in group]
        self.assertEqual(flattened, sentences)
        self.assertGreater(len(chunks), 3)

    def test_duration_is_clamped(self) -> None:
        self.assertEqual(video_render.clamp_duration_minutes(90), 15)
        self.assertEqual(video_render.clamp_duration_minutes(0), 1)
        self.assertEqual(video_render.clamp_duration_minutes("bad", default=7), 7)
        self.assertEqual(video_render.clamp_duration_minutes(7), 7)

    def test_empty_narration_falls_back_to_title_and_items(self) -> None:
        scene = {"title": "Chain rule", "narration": "", "on_screen_text": ["Gradients flow backwards"]}
        parts = video_render.scene_spoken_parts(scene, "en")
        self.assertTrue(parts)
        self.assertIn("Chain rule", parts[0][0])
        self.assertIn("Gradients flow backwards", parts[0][0])


class NormalizeScenesTests(unittest.TestCase):
    def test_structured_visual_and_checkpoint_survive_normalization(self) -> None:
        scenes = video_agent._normalize_scenes([
            {
                "title": "Flow", "kind": "flow", "spoken_text": "First A, then B.",
                "visual": {"type": "flow", "items": ["A", "B"]},
            },
            {
                "title": "Check", "kind": "checkpoint",
                "checkpoint": {
                    "question": "Which is right?", "options": ["A", "B"],
                    "answer": "B", "explanation": "Because B.", "pause_seconds": 99,
                },
            },
            {"title": "Legacy", "narration": "Old style.", "visual": "Input -> Hidden -> Output"},
        ])
        self.assertEqual(scenes[0]["kind"], "flow")
        self.assertEqual(scenes[0]["on_screen_text"], ["A", "B"])
        self.assertEqual(scenes[1]["checkpoint"]["pause_seconds"], 10.0)
        self.assertEqual(scenes[2]["kind"], "flow")
        self.assertEqual(scenes[2]["visual_data"]["items"], ["Input", "Hidden", "Output"])
        # The web UI renders `visual` directly: it must stay a string.
        for scene in scenes:
            self.assertIsInstance(scene["visual"], str)


@unittest.skipUnless(_ffmpeg_available(), "ffmpeg unavailable")
class AudioFirstTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.tone = _tone_wav(self.root / "tone.wav", 1.2)
        self.voices: list[str] = []

        async def fake_tts(text, voice, fallback, rate, semaphore):
            self.voices.append(voice)
            words = [
                {"text": word, "start": i * 0.3, "duration": 0.25}
                for i, word in enumerate(text.split()[:4])
            ]
            return {"path": self.tone, "words": words, "voice": voice, "cached": False}

        self.tts_patch = patch.object(video_render, "_tts_chunk_cached", side_effect=fake_tts)
        self.tts_patch.start()

    def tearDown(self) -> None:
        self.tts_patch.stop()
        self.tmp.cleanup()

    def test_scene_duration_never_trims_speech_and_voice_is_consistent(self) -> None:
        scenes = [
            {"title": "Intro", "narration": "Welcome to the lesson. Today we learn gradients.",
             "on_screen_text": ["Welcome", "Gradients"]},
            {"title": "Arabic term", "narration": "المشتقة تقيس معدل التغير. وهي أساس التعلم.",
             "on_screen_text": ["Derivative"]},
        ]
        language = video_render.detect_language([scene["narration"] for scene in scenes])
        prepared = video_render.prepare_scene_audio(scenes, language, self.root)
        self.assertEqual(len(set(self.voices)), 1, "one voice for the whole lesson")
        for item in prepared:
            self.assertGreaterEqual(item["duration"], item["audio_duration"])
            self.assertAlmostEqual(
                item["duration"],
                video_render.INTRO_PAD_SECONDS + item["audio_duration"] + video_render.OUTRO_PAD_SECONDS,
                places=2,
            )
            self.assertTrue(item["narrated"])
            self.assertTrue(item["sentences"])

    def test_checkpoint_states_have_question_countdown_and_answer(self) -> None:
        scene = {
            "title": "Check yourself", "kind": "checkpoint",
            "checkpoint": {
                "question": "What flows backwards?", "options": ["Gradients", "Pixels"],
                "answer": "Gradients", "explanation": "Gradients update the weights.",
                "pause_seconds": 3,
            },
        }
        prepared = video_render.prepare_scene_audio([scene], "en", self.root)[0]
        self.assertIsNotNone(prepared["checkpoint_pause"])
        states = video_render.build_scene_states(scene, prepared)
        phases = [state["phase"] for state in states]
        self.assertIn("question", phases)
        self.assertIn("countdown", phases)
        self.assertEqual(phases[-1], "answer")
        countdowns = [state["countdown"] for state in states if state["phase"] == "countdown"]
        self.assertTrue(countdowns and max(countdowns) >= 2)
        # Frames for the three phases must actually differ.
        frames = []
        for phase in ("question", "countdown", "answer"):
            state = next(item for item in states if item["phase"] == phase)
            frame = self.root / f"{phase}.png"
            video_render.render_state_image(scene, state, 1, 1, "Lesson", frame)
            frames.append(frame.read_bytes())
        self.assertEqual(len(set(frames)), 3)

    def test_caption_timing_and_vtt(self) -> None:
        sentences = [
            {"text": "First sentence here.", "start": 0.0, "end": 2.0},
            {"text": "Second sentence follows now.", "start": 2.28, "end": 4.5},
        ]
        cues = video_render.build_captions(sentences, scene_start=10.0)
        self.assertEqual(len(cues), 2)
        self.assertAlmostEqual(cues[0]["start"], 10.0 + video_render.INTRO_PAD_SECONDS, places=2)
        self.assertLess(cues[0]["end"], cues[1]["start"])
        vtt = video_render.captions_to_vtt(cues)
        self.assertTrue(vtt.startswith("WEBVTT"))
        self.assertIn("00:00:10.450 -->", vtt)

    def test_real_encode_smoke_60fps_and_duration(self) -> None:
        scenes = [
            {"title": "Chain rule", "kind": "steps",
             "narration": "First we compute the gradient. Then we update each weight.",
             "on_screen_text": ["Compute gradient", "Update weights"],
             "visual": {"type": "steps", "items": ["Compute gradient", "Update weights"]}},
            {"title": "Check", "kind": "checkpoint",
             "checkpoint": {"question": "What updates?", "options": ["Weights", "Pixels"],
                            "answer": "Weights", "explanation": "Weights learn.",
                            "pause_seconds": 2.5}},
        ]
        prepared = video_render.prepare_scene_audio(scenes, "en", self.root)
        total = sum(item["duration"] for item in prepared)
        segments = []
        cursor = 0.0
        previous = None
        for index, (scene, audio) in enumerate(zip(scenes, prepared), start=1):
            animator = video_render.SceneAnimator(
                scene, audio, index, len(scenes), "Lesson",
                global_offset=cursor, total_duration=total,
                previous_frame=previous)
            segment = self.root / f"segment{index}.mp4"
            stats = video_render.encode_scene_video(
                animator, Path(audio["audio_path"]), segment,
                duration_seconds=float(audio["duration"]))
            self.assertEqual(stats["frames"], round(float(audio["duration"]) * 60))
            self.assertLess(stats["avg_frame_ms"], 16.7,
                            "frame render must fit the 60fps budget")
            previous = animator.render_frame(float(audio["duration"]) - 1 / 60)
            segments.append(segment)
            cursor += float(audio["duration"])
        cues = []
        offset = 0.0
        for audio in prepared:
            cues.extend(video_render.build_captions(audio["sentences"], offset))
            offset += float(audio["duration"])
        out = self.root / "lesson.mp4"
        embedded = video_render._concat_segments(
            segments, out, self.root,
            captions_vtt=video_render.captions_to_vtt(cues),
            chapters=[{"title": "One", "start": 0, "end": prepared[0]["duration"]}],
            language="en",
        )
        duration = video_render.probe_video(out, expected_duration=total)
        self.assertAlmostEqual(duration, total, delta=1.2)
        result = subprocess.run(
            [video_render._ffmpeg_exe(), "-hide_banner", "-i", str(out), "-f", "null", "-"],
            capture_output=True, text=True,
        )
        self.assertIn("60 fps", result.stderr)
        self.assertIn("1280x720", result.stderr)
        self.assertTrue(embedded, "captions/chapters mux should succeed with real ffmpeg")


class VideoV3Tests(unittest.TestCase):
    def test_enumeration_guard_adds_missing_items(self) -> None:
        narration = ("Computational linguistics is an interdisciplinary field "
                      "that combines linguistics, computer science, "
                      "mathematics, and statistics.")
        self.assertEqual(
            video_render.enumeration_items(narration),
            ["Linguistics", "Computer science", "Mathematics", "Statistics"])
        items = video_render.scene_items({
            "kind": "bullets", "narration": narration,
            "visual_data": {"type": "bullets",
                            "items": ["Linguistics", "Computer Science"]}})
        self.assertEqual(items, ["Linguistics", "Computer Science",
                                 "Mathematics", "Statistics"])
        scenes = video_agent._normalize_scenes([{
            "title": "CL", "kind": "bullets", "spoken_text": narration,
            "visual": {"type": "bullets", "items": ["Linguistics"]}}])
        self.assertIn("Mathematics", scenes[0]["on_screen_text"])
        self.assertIn("Statistics", scenes[0]["on_screen_text"])

    def test_item_reveal_syncs_to_spoken_word(self) -> None:
        words = [{"text": w, "start": i * 0.4, "duration": 0.35}
                 for i, w in enumerate(
                     "it combines linguistics computer science mathematics "
                     "and statistics today".split())]
        reveals = video_render.item_reveal_times(
            ["Linguistics", "Computer Science", "Mathematics", "Statistics"],
            [], words, 4.0)
        # Reveal == intro pad + start of the mentioning word.
        self.assertAlmostEqual(reveals[0], video_render.INTRO_PAD_SECONDS + 0.8)
        self.assertAlmostEqual(reveals[2], video_render.INTRO_PAD_SECONDS + 2.0)
        self.assertEqual(reveals, sorted(reveals))

    def test_karaoke_word_timings(self) -> None:
        words = [{"text": w, "start": i * 0.4, "duration": 0.35}
                 for i, w in enumerate("hello brave new world".split())]
        karaoke = video_render.karaoke_words(
            [{"text": "hello brave new world", "start": 0.0, "end": 1.6}], words)
        timed = karaoke[0]["words"]
        self.assertEqual([w["text"] for w in timed],
                         ["hello", "brave", "new", "world"])
        self.assertAlmostEqual(timed[1]["start"],
                               video_render.INTRO_PAD_SECONDS + 0.4)
        # Fallback interpolation without word boundaries still times words.
        fallback = video_render.karaoke_words(
            [{"text": "one two three", "start": 0.0, "end": 3.0}], [])
        self.assertEqual(len(fallback[0]["words"]), 3)
        self.assertLess(fallback[0]["words"][0]["end"],
                        fallback[0]["words"][2]["start"])

    def test_no_ghost_boxes_future_items_not_drawn(self) -> None:
        scene = {"title": "CL", "kind": "bullets",
                 "narration": "Linguistics first. Computer science next. "
                              "Mathematics then. Statistics last.",
                 "visual_data": {"type": "bullets", "items": [
                     "Linguistics", "Computer Science", "Mathematics", "Statistics"]}}
        words = [{"text": w, "start": i * 0.4, "duration": 0.35}
                 for i, w in enumerate(scene["narration"].split())]
        prepared = {"duration": 8.0, "audio_duration": 6.9,
                    "sentences": [{"text": scene["narration"], "start": 0, "end": 6.5}],
                    "words": words}
        animator = video_render.SceneAnimator(scene, prepared, 1, 1, "NLP")
        early = animator.render_frame(animator.reveals[0] + 0.8)
        late = animator.render_frame(animator.reveals[-1] + 0.8)
        # Frames differ and the early frame has far fewer white card pixels
        # (future items absent, not empty outlined boxes).
        def card_pixels(image):
            return sum(1 for px in image.resize((320, 180)).getdata()
                       if px[0] > 235 and px[1] > 235 and px[2] > 235)
        self.assertLess(card_pixels(early), card_pixels(late) * 0.75)
        # Animation: consecutive frames during a reveal all differ.
        frames = {animator.render_frame(animator.reveals[1] + i / 60).tobytes()
                  for i in range(10)}
        self.assertEqual(len(frames), 10)

    def test_voice_choice_is_natural_primary(self) -> None:
        self.assertEqual(video_render.voice_for_language("en"), "en-US-AvaNeural")
        self.assertEqual(video_render.voice_for_language("ar"), "ar-EG-SalmaNeural")
        self.assertEqual(video_render.FPS, 60)

    @unittest.skipUnless(_ffmpeg_available(), "ffmpeg unavailable")
    def test_checkpoint_metadata_for_interactive_player(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tone = _tone_wav(root / "tone.wav", 1.2)

            async def fake_tts(text, voice, fallback, rate, semaphore):
                words = [{"text": w, "start": i * 0.3, "duration": 0.25}
                         for i, w in enumerate(text.split())]
                return {"path": tone, "words": words, "voice": voice, "cached": False}

            artifact = {"id": "art1", "title": "Lesson", "metadata": {
                "title": "Lesson", "duration_minutes": 1,
                "scenes": [{"index": 1, "title": "Check", "kind": "checkpoint",
                            "narration": "Think now.",
                            "checkpoint": {"question": "What updates?",
                                           "options": ["Weights", "Pixels"],
                                           "answer": "Weights",
                                           "explanation": "Weights learn.",
                                           "pause_seconds": 2.5}}]}}
            saved = {}

            def fake_update_artifact(owner, artifact_id, **kwargs):
                saved.update(kwargs)
                return artifact

            with patch.object(video_render, "_tts_chunk_cached", side_effect=fake_tts), \
                 patch.object(video_render, "STUDY_ARTIFACTS_DIR", root), \
                 patch.object(video_render.store, "get_job",
                              return_value={"id": "job1", "status": "QUEUED",
                                            "artifact_id": "art1"}), \
                 patch.object(video_render.store, "get_artifact", return_value=artifact), \
                 patch.object(video_render.store, "update_artifact",
                              side_effect=fake_update_artifact), \
                 patch.object(video_render.store, "update_job", return_value=None):
                video_render.process_job("student:1", "job1", "art1")
            metadata = saved["metadata"]
            self.assertEqual(metadata["video"]["fps"], 60)
            self.assertEqual(metadata["render_stats"]["fps"], 60)
            checkpoint = metadata["checkpoints"][0]
            self.assertEqual(checkpoint["answer_index"], 0)
            self.assertEqual(checkpoint["explanation"], "Weights learn.")
            self.assertGreater(checkpoint["time"], 0)
            self.assertLess(checkpoint["time"], checkpoint["pause_end"])
            self.assertTrue(metadata["chapters"])


if __name__ == "__main__":
    unittest.main()


class TableSceneRegressionTests(unittest.TestCase):
    def test_table_header_only_frame_does_not_crash(self) -> None:
        # Regression: "max() iterable argument is empty" when a table scene
        # starts with only its always-visible header revealed.
        scene = {"title": "Compare", "kind": "table",
                 "narration": "Here is a comparison table of the two models.",
                 "visual_data": {"type": "table", "rows": [
                     ["Model", "Accuracy"], ["A", "90%"], ["B", "85%"]]}}
        prepared = {"duration": 6.0, "audio_duration": 4.9,
                    "sentences": [{"text": scene["narration"], "start": 0, "end": 4.5}],
                    "words": []}
        animator = video_render.SceneAnimator(scene, prepared, 1, 1, "NLP")
        for t in (0.0, 0.2, 0.5, 1.0, 3.0, 5.5):
            frame = animator.render_frame(t)
            self.assertEqual(frame.size, (video_render.WIDTH, video_render.HEIGHT))
