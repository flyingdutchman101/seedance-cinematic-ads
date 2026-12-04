"""Tests for lint_prompt.py, run through its command line.

    python test_lint_prompt.py
"""

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
LINTER = os.path.join(HERE, "lint_prompt.py")
WORKED_EXAMPLES = os.path.join(HERE, "..", "references", "clip-prompts.md")

GOOD = """A man waits at a bus shelter at dusk, a quiet observational film scene.

Audio policy: only the natural sounds described below. No music at any moment.

Look: 35mm film look, fine grain, shallow depth of field.
Light: one streetlamp above the shelter, hard and orange, the only source.

A man in his fifties in a brown coat with a missing button stands under the shelter roof.

One continuous shot, no cuts. Medium shot at eye level, 50mm, locked off.

0-5s: Rain blows under the roof and darkens one shoulder of his coat. He checks his wrist, finds no watch, and lowers his arm. A bus passes without stopping and its wake lifts the hem of his coat.
Final frame: he stands still, looking after the bus, the streetlamp buzzing above him.

Audio: steady rain on the shelter roof, one bus passing. No music.
No subtitles, no on-screen text, no logos.
"""


def run(text=None, path=None):
    """Lint one prompt given as text (via standard input) or a file path."""
    args = [sys.executable, LINTER, path if path else "-"]
    done = subprocess.run(args, input=text, capture_output=True, text=True, encoding="utf-8")
    return done.returncode, done.stdout


class LintPromptTest(unittest.TestCase):
    def assert_flags(self, text, level, code, exit_code):
        status, output = run(text)
        self.assertIn(f"{level} {code}", output)
        self.assertEqual(status, exit_code, output)

    def test_good_prompt_is_clean(self):
        status, output = run(GOOD)
        self.assertEqual(status, 0, output)
        self.assertNotIn("ERROR", output)
        self.assertNotIn("WARN", output)

    def test_worked_examples_in_the_skill_are_clean(self):
        status, output = run(path=WORKED_EXAMPLES)
        self.assertEqual(status, 0, output)
        self.assertEqual(output.count(": ok"), 3, output)

    def test_placeholder_word_is_an_error(self):
        self.assert_flags(GOOD.replace("a quiet observational", "a cinematic"), "ERROR", "placeholder-word", 1)

    def test_placeholder_word_inside_a_longer_word_is_not_flagged(self):
        status, output = run(GOOD.replace("stands still", "stands perfectly still"))
        self.assertEqual(status, 0, output)
        self.assertNotIn("placeholder-word", output)

    def test_reference_syntax_is_an_error(self):
        self.assert_flags(GOOD.replace("A man in his fifties", "The man from @Image 1"), "ERROR", "reference", 1)

    def test_missing_final_frame_is_an_error(self):
        self.assert_flags(GOOD.replace("Final frame: he", "He"), "ERROR", "no-final-frame", 1)

    def test_missing_subtitle_ban_is_an_error(self):
        self.assert_flags(GOOD.replace("No subtitles, no", "No"), "ERROR", "no-subtitle-ban", 1)

    def test_fractional_seconds_are_an_error(self):
        self.assert_flags(GOOD.replace("0-5s:", "0.0-1.6s: He waits.\n1.6-5.0s:"), "ERROR", "fractional-time", 1)

    def test_gap_in_the_timeline_is_an_error(self):
        self.assert_flags(GOOD.replace("0-5s:", "0-2s: He waits.\n3-5s:"), "ERROR", "timeline", 1)

    def test_timeline_that_stops_short_is_an_error(self):
        self.assert_flags(GOOD.replace("0-5s:", "0-4s:"), "ERROR", "timeline", 1)

    def test_two_joined_beats_pass(self):
        status, output = run(GOOD.replace("0-5s:", "0-3s: He waits.\n3-5s:"))
        self.assertEqual(status, 0, output)
        self.assertNotIn("timeline", output)
        self.assertNotIn("many-beats", output)

    def test_three_beats_warn_without_failing(self):
        text = GOOD.replace("0-5s:", "0-2s: He waits.\n2-3s: He turns.\n3-5s:")
        self.assert_flags(text, "WARN", "many-beats", 0)

    def test_two_camera_moves_in_one_shot_warn(self):
        text = GOOD.replace("locked off.", "slow push-in, then the camera orbits him.")
        self.assert_flags(text, "WARN", "camera-moves", 0)

    def test_requested_readable_text_warns(self):
        text = GOOD.replace("A bus passes", 'The shelter sign reads: "Route 9". A bus passes')
        self.assert_flags(text, "WARN", "generated-text", 0)

    def test_settings_in_the_prompt_warn(self):
        self.assert_flags(GOOD + "\n720p, 16:9, 24fps.", "WARN", "settings", 0)

    def test_too_much_action_for_one_clip_warns(self):
        action = "He checks his wrist, finds no watch, and lowers his arm. "
        self.assert_flags(GOOD.replace(action, action * 30), "WARN", "overloaded", 0)

    def test_a_bare_one_line_idea_warns_as_thin(self):
        text = "A man waits for a bus in the rain. Final frame: the bus leaves. No subtitles."
        self.assert_flags(text, "WARN", "thin", 0)

    def test_file_with_several_fenced_prompts_reports_each(self):
        body = "# Two clips\n\n```text\n" + GOOD + "```\n\nNotes.\n\n```text\n" + GOOD.replace("quiet", "epic") + "```\n"
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "prompts.md")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(body)
            status, output = run(path=path)
        self.assertEqual(status, 1, output)
        self.assertIn("prompt 1/2: ok", output)
        self.assertIn("prompt 2/2: ERROR placeholder-word", output)


if __name__ == "__main__":
    unittest.main()
