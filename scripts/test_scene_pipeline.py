"""Tests for the scene side of the skill: the scene linter, the gates and the job driver.

    python test_scene_pipeline.py

Everything runs through the command lines, on a film built in a temporary
folder. The job driver talks to a stand-in for DSHProxy that records each
command it is given; no test uses the network, an account or a real file of
the user's. Needs ffmpeg, ffprobe and node.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
LOOK = "Shot as a film. Fine grain. One motivated light source per scene. Real-time motion, no slow motion."

SCENE = """MARA · kitchen · 8 s · 720p · 16:9 · Seedance 2.5 · no start image
@Image1 = mara_2.4x1.png · @Image2 = kitchen.png

SCENE CONTEXT
A short ad scene. A woman at a kitchen table asks her phone a question and reads the answer. Two segments with one hard cut, real time.

ACTIVE REFERENCES
@Image1 — Mara, about 40, short red hair, a scar through the left eyebrow, green wool jumper. Identity and wardrobe 100% match. Ignore the reference's grey background, pose and studio light.
@Image2 — location reference: a small kitchen with a pine table. Use it for layout, materials and light, 100% match. It does not control camera angle or framing.
Exactly one person in the scene.

LOCATION MAP
Mara sits at the table facing the camera. Her phone lies on the table with its screen facing her; the screen is never visible to the camera.

SEGMENT 1 · 0.0–4.0 s · 47° FOV, camera 1.1 m high, 1.5 m from her, locked
First frame: Mara stirring a mug, mouth closed. 0.0–1.0 she stirs. 1.0–3.0 she picks up the phone and says: "Is it done yet?" Her mouth stays closed until the first word. 3.0–4.0 she puts the mug down.

SEGMENT 2 · HARD CUT 4.0–8.0 s · 29° FOV close-up, same axis, locked
4.0–6.0 she reads, eyes moving. 6.0–8.0 she laughs through her nose and puts the phone down.

DIALOGUE
Mara: "Is it done yet?" — dry, quick.

ACTING TASK
Mara — motive: the oven timer went an hour ago. Goal: an answer. Obstacle: nobody replies. Tactic: asks the phone.
Gaze always engaged, natural blink cadence, she never looks into the lens.

PHYSICS
The spoon clinks on the mug.

LIGHTING
Soft daylight reaches Mara from frame left. The other side of her face is about two stops darker. The room behind is a stop and a half darker.

AUDIO
Quiet kitchen, the spoon, her short laugh. No music.

LOOK
""" + LOOK + """

POSITIVE CONSTRAINTS
One person. Two segments exactly, one hard cut at 4.0 s. The phone screen faces Mara and is never visible. No subtitles, no on-screen text.
"""

STUB = r"""
// A stand-in for DSHProxy's src/video/command.js. It knows the words: video upload krea
const fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..', '..');
exports.run = async (args, emit) => {
  fs.appendFileSync(path.join(root, 'calls.jsonl'), JSON.stringify(args[0] === 'upload' && args.includes('--sha256') ? args : args.map((a) => (a.length > 60 ? a.slice(0, 24) + '...' : a))) + '\n');
  const mode = fs.existsSync(path.join(root, 'mode.txt')) ? fs.readFileSync(path.join(root, 'mode.txt'), 'utf8').trim() : 'ok';
  if (args[0] === 'upload') return emit(JSON.stringify({ route: 'krea', assetUrl: 'https://app-uploads.krea.ai/test/' + path.basename(args[2]) }));
  const finish = args.includes('--finish');
  if (finish && (mode === 'no-finish' || !args.includes('--duration'))) throw Object.assign(new Error('unsupported option'), { code: 'KREA_BAD_REQUEST' });
  if (args[0] === 'quote') return emit(JSON.stringify({ model: args[1], route: 'krea', mode: 'preflight', compute_units: finish ? 4212 : 760.661, is_estimated: false, available_compute_units: 5000, affordable: mode !== 'poor' }));
  if (args[0] === 'submit') {
    if (mode === 'uncertain') throw Object.assign(new Error('outcome unknown'), { code: 'KREA_UNCERTAIN' });
    if (mode === 'refused') throw Object.assign(new Error('refused'), { code: 'KREA_REFUSED' });
    if (mode === 'crash') process.exit(3);
    if (mode === 'slow') await new Promise((done) => setTimeout(done, 2500));
    return emit(JSON.stringify({ model: args[1], route: 'krea', id: 'job-1', status: 'scheduled' }));
  }
  if (args[0] === 'status') return emit(JSON.stringify({ model: args[1], route: 'krea', id: args[3], status: 'completed', outputUrl: (mode === 'http' ? 'http' : 'https') + '://example.invalid/clip.mp4' }));
  throw new Error('unexpected command');
};
"""


def script(name, *args, text=None):
    done = subprocess.run([sys.executable, os.path.join(HERE, name), *args], input=text, capture_output=True, text=True, encoding="utf-8")
    return done.returncode, done.stdout + done.stderr


def image(path, size):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=gray:s={size}", "-frames:v", "1", path], check=True)


class Fixture(unittest.TestCase):
    """A complete small film in a temporary folder, with every gate passing and approved."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="film-test-")
        self.addCleanup(shutil.rmtree, self.root, True)
        for folder in ("cast", "characters", "sheets", "plates", "prompts"):
            os.makedirs(os.path.join(self.root, folder))
        for name in ("cast/mara_1.jpg", "cast/mara_2.jpg", "characters/mara.md", "brief.md", "creative.md"):
            self.write(name, "x")
        image(os.path.join(self.root, "sheets", "mara.png"), "3072x1024")
        image(os.path.join(self.root, "sheets", "mara_2.4x1.png"), "3072x1280")
        image(os.path.join(self.root, "plates", "kitchen.png"), "1920x1080")
        self.write("look.txt", LOOK)
        self.write("prompts/01_mara.txt", SCENE)
        self.manifest = {
            "title": "Test film", "code": "TST", "brief": "brief.md", "creative": "creative.md", "look": "look.txt", "style": "natural light",
            "keeper": {"mode": "new-take", "resolution": "720p", "asked": "owner in test: new at 720p"},
            "idea": "A woman asks her phone whether dinner is done and laughs at the answer.",
            "style_reason": "A daytime kitchen with one window: soft side light fits a small domestic worry.",
            "characters": [{"id": "mara", "name": "Mara", "role": "the cook, about 40", "photos": ["cast/mara_1.jpg", "cast/mara_2.jpg"], "rights": "team member, agreed in writing",
                            "bible": "characters/mara.md", "identifying_details": ["short red hair", "a scar through the left eyebrow"],
                            "sheet": "sheets/mara.png", "sheet_padded": "sheets/mara_2.4x1.png"}],
            "locations": [{"id": "kitchen", "description": "a small kitchen with a pine table", "plate": "plates/kitchen.png", "light": "window-side", "plate_matches_light": True}],
            "scenes": [{"id": "mara", "seconds": 8, "beat": "she asks her phone and reads the answer; the worry lets go", "cuts": [4.0],
                        "lines": [{"speaker": "Mara", "text": "Is it done yet?"}],
                        "prompt": "prompts/01_mara.txt", "references": ["character:mara", "location:kitchen"]}],
            "approvals": {gate: "the owner, in the test" for gate in ("brief", "creative", "casting", "sheets", "plates", "prompts")},
        }
        self.save()
        self.film = os.path.join(self.root, "film.json")
        # The stand-in for DSHProxy.
        self.proxy = os.path.join(self.root, "proxy")
        os.makedirs(os.path.join(self.proxy, "src", "video"))
        with open(os.path.join(self.proxy, "src", "video", "command.js"), "w", encoding="utf-8") as handle:
            handle.write(STUB)

    def write(self, name, text):
        with open(os.path.join(self.root, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)

    def save(self):
        """Write the manifest. A gate whose approval is a plain string in self.manifest is recorded the way
        `film.py approve` records it, against the film as it is at this moment; an empty string stays
        unapproved, and an approval that is already a record is kept as it is (so it can go stale)."""
        import film as gates
        self.write("film.json", json.dumps(self.manifest, indent=1))
        movie = gates.Film(os.path.join(self.root, "film.json"))
        written = json.loads(json.dumps(self.manifest))
        for gate, value in written.get("approvals", {}).items():
            if isinstance(value, str) and value.strip():
                written["approvals"][gate] = {"by": value, "at": "2026-01-01T00:00:00Z", "files": gates.files_fingerprint(movie, gate)}
        self.write("film.json", json.dumps(written, indent=1))

    def raw(self, change):
        """Change the manifest on disk without recording any approval again."""
        path = os.path.join(self.root, "film.json")
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        change(data)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, indent=1)

    def status(self, *args):
        return script("film.py", "status", os.path.join(self.root, "film.json"), *args)

    def job(self, *args):
        return script("scene_job.py", "--dshproxy", self.proxy, *args, "--film", self.film, "--scene", "mara")

    def calls(self, kind=None):
        path = os.path.join(self.proxy, "calls.jsonl")
        if not os.path.isfile(path):
            return []
        with open(path, encoding="utf-8") as handle:
            found = [json.loads(line) for line in handle if line.strip()]
        return [c for c in found if kind is None or c[0] == kind]

    def take(self, number, name):
        return os.path.join(self.root, "runs", "mara", f"take{number}", name)


class SceneLintTest(unittest.TestCase):
    def lint(self, text, *args):
        with tempfile.TemporaryDirectory() as folder:
            look = os.path.join(folder, "look.txt")
            with open(look, "w", encoding="utf-8") as handle:
                handle.write(LOOK)
            return script("lint_prompt.py", "--look", look, "--references", "2", *args, "-", text=text)

    def assert_flags(self, text, level, code, exit_code):
        status, output = self.lint(text)
        self.assertIn(f"{level} {code}", output)
        self.assertEqual(status, exit_code, output)

    def test_a_complete_scene_is_clean(self):
        status, output = self.lint(SCENE)
        self.assertEqual(status, 0, output)
        self.assertIn("scene: ok", output)

    def test_a_quoted_note_that_is_not_a_line_of_dialogue_is_an_error(self):
        self.assert_flags(SCENE.replace("she stirs.", 'she stirs, the word "done" hit hard.'), "ERROR", "quoted-fragment", 1)

    def test_a_line_of_dialogue_no_segment_speaks_is_an_error(self):
        self.assert_flags(SCENE.replace('says: "Is it done yet?"', "asks her question."), "ERROR", "dialogue-not-placed", 1)

    def test_a_look_block_that_differs_from_the_film_look_is_an_error(self):
        self.assert_flags(SCENE.replace("Fine grain.", "Heavy grain."), "ERROR", "look-mismatch", 1)

    def test_a_missing_block_and_a_block_out_of_order_are_errors(self):
        self.assert_flags(SCENE.replace("PHYSICS\nThe spoon clinks on the mug.\n\n", ""), "ERROR", "missing-block", 1)
        moved = SCENE.replace("AUDIO\nQuiet kitchen, the spoon, her short laugh. No music.\n\n", "")
        moved = moved.replace("PHYSICS\n", "AUDIO\nQuiet kitchen, the spoon, her short laugh. No music.\n\nPHYSICS\n")
        self.assert_flags(moved, "ERROR", "block-order", 1)

    def test_a_gap_in_the_segments_and_a_fractional_length_are_errors(self):
        self.assert_flags(SCENE.replace("HARD CUT 4.0–8.0 s", "HARD CUT 4.5–8.0 s"), "ERROR", "timeline", 1)
        self.assert_flags(SCENE.replace("HARD CUT 4.0–8.0 s", "HARD CUT 4.0–8.5 s"), "ERROR", "duration", 1)

    def test_references_must_be_declared_and_match_what_is_sent(self):
        self.assert_flags(SCENE.replace("Exactly one person", "As in @Image3, exactly one person"), "ERROR", "reference-undeclared", 1)
        status, output = self.lint(SCENE)
        self.assertEqual(status, 0, output)
        with tempfile.TemporaryDirectory() as folder:
            look = os.path.join(folder, "look.txt")
            with open(look, "w", encoding="utf-8") as handle:
                handle.write(LOOK)
            status, output = script("lint_prompt.py", "--look", look, "--references", "3", "-", text=SCENE)
        self.assertIn("ERROR reference-count", output)
        self.assertEqual(status, 1)

    def test_placeholder_words_and_an_open_claim_are_errors(self):
        self.assert_flags(SCENE.replace("A short ad scene.", "A cinematic ad scene."), "ERROR", "placeholder-word", 1)
        self.assert_flags(SCENE.replace("Quiet kitchen,", "Quiet kitchen [CLAIM — to supply],"), "ERROR", "open-claim", 1)

    def test_a_light_source_said_to_be_unseen_warns(self):
        text = SCENE.replace("Soft daylight reaches Mara from frame left.", "Soft daylight from a window out of frame at the left.")
        self.assert_flags(text, "WARN", "unseen-source", 0)

    def test_stall_words_a_rushed_line_and_a_short_segment_warn(self):
        self.assert_flags(SCENE.replace("she puts the mug down.", "she waits."), "WARN", "stall-word", 0)
        self.assert_flags(SCENE.replace("1.0–3.0 she picks up", "1.0–1.5 she picks up"), "WARN", "fast-line", 0)
        short = SCENE.replace("0.0–4.0 s", "0.0–1.0 s").replace("HARD CUT 4.0–8.0 s", "HARD CUT 1.0–8.0 s")
        self.assert_flags(short, "WARN", "short-segment", 0)

    def test_lighting_without_a_side_or_a_ratio_warns(self):
        text = SCENE.replace("Soft daylight reaches Mara from frame left. The other side of her face is about two stops darker. The room behind is a stop and a half darker.", "Soft daylight on Mara.")
        status, output = self.lint(text)
        self.assertIn("WARN light-no-side", output)
        self.assertIn("WARN light-no-ratio", output)
        self.assertEqual(status, 0)

    def test_a_screen_with_no_rule_and_a_missing_subtitle_ban_warn(self):
        text = SCENE.replace(" with its screen facing her; the screen is never visible to the camera", "").replace(" The phone screen faces Mara and is never visible.", "")
        self.assert_flags(text, "WARN", "screen-rule", 0)
        self.assert_flags(SCENE.replace(" No subtitles, no on-screen text.", ""), "WARN", "no-subtitle-ban", 0)

    def test_the_header_is_not_part_of_the_prompt(self):
        text = SCENE.replace("MARA · kitchen", 'MARA · a "cinematic" note to self · kitchen')
        status, output = self.lint(text)
        self.assertEqual(status, 0, output)


class GateTest(Fixture):
    def test_a_complete_approved_film_is_ready(self):
        status, output = self.status("--require", "prompts")
        self.assertEqual(status, 0, output)
        self.assertIn("READY", output)
        self.assertEqual(output.count("[PASS]"), 6, output)

    def test_a_gate_without_its_approval_blocks_everything_after_it(self):
        self.manifest["approvals"]["sheets"] = ""
        self.save()
        status, output = self.status("--require", "prompts")
        self.assertEqual(status, 1, output)
        self.assertIn("gate 'sheets' is not passed: its approval is not recorded", output)
        status, _ = self.status("--require", "casting")
        self.assertEqual(status, 0)

    def test_casting_needs_two_photos_rights_and_two_identifying_details(self):
        self.manifest["characters"][0].update(photos=["cast/mara_1.jpg"], rights="", identifying_details=["short red hair"])
        self.save()
        status, output = self.status("--require", "casting")
        self.assertEqual(status, 1)
        for words in ("at least two different real photos", "no rights note", "exactly two identifying details"):
            self.assertIn(words, output)

    def test_a_sheet_wider_than_seedance_accepts_blocks_the_sheets_gate(self):
        image(os.path.join(self.root, "sheets", "mara_2.4x1.png"), "3072x1024")
        status, output = self.status("--require", "sheets")
        self.assertEqual(status, 1)
        self.assertIn("wider than 2.5:1", output)

    def test_a_plate_lit_differently_from_its_scene_blocks_unless_an_exception_is_recorded(self):
        self.manifest["locations"][0]["plate_matches_light"] = False
        self.save()
        status, output = self.status("--require", "plates")
        self.assertEqual(status, 1)
        self.assertIn("not lit the way the scene will be", output)
        self.manifest["locations"][0]["light_exception"] = "the owner accepts the risk for a first draft"
        self.save()
        self.assertEqual(self.status("--require", "plates")[0], 0)

    def test_a_prompt_that_drops_an_identifying_detail_or_fails_the_linter_blocks(self):
        self.write("prompts/01_mara.txt", SCENE.replace("a scar through the left eyebrow", "a small scar"))
        status, output = self.status("--require", "prompts")
        self.assertEqual(status, 1)
        self.assertIn('"a scar through the left eyebrow" of mara is not in the @Image1 line word for word', output)
        self.write("prompts/01_mara.txt", SCENE.replace("Fine grain.", "Coarse grain."))
        status, output = self.status("--require", "prompts")
        self.assertEqual(status, 1)
        self.assertIn("look-mismatch", output)

    def test_the_manifest_and_the_prompt_must_agree_on_the_length(self):
        self.manifest["scenes"][0]["seconds"] = 10
        self.save()
        status, output = self.status("--require", "prompts")
        self.assertEqual(status, 1)
        self.assertIn("the prompt runs 8 s and the manifest says 10 s", output)

    def test_pad_makes_a_sheet_seedance_accepts(self):
        out = os.path.join(self.root, "sheets", "padded.png")
        status, output = script("film.py", "pad", os.path.join(self.root, "sheets", "mara.png"), out)
        self.assertEqual(status, 0, output)
        self.assertIn("3072x1280", output)

    def test_init_creates_a_film_that_reports_what_is_missing(self):
        target = os.path.join(self.root, "new-film")
        status, output = script("film.py", "init", target, "--code", "NEW", "--title", "New film")
        self.assertEqual(status, 0, output)
        self.assertIn("next: ask the user", output.lower())
        self.assertIn("resolution", output.lower())
        status, output = script("film.py", "status", os.path.join(target, "film.json"), "--require", "creative")
        self.assertEqual(status, 1)
        for words in ('the manifest has no "idea"', 'the manifest has no "style"', "the creative file still has an unfilled <slot>"):
            self.assertIn(words, output)


class KeeperJobTest(Fixture):
    def ok(self, *args):
        code, out = self.job(*args)
        self.assertEqual(code, 0, out)
        return out

    def choice(self, mode, resolution):
        self.manifest['keeper'].update(mode=mode, resolution=resolution)
        self.save()

    def refused(self, words, *args):
        before = self.calls('quote')
        code, out = self.job('quote', *args)
        self.assertEqual(code, 1, out)
        self.assertIn(words, out)
        self.assertEqual(self.calls('quote'), before)

    def test_recorded_job_kinds(self):
        import film, scene_job as jobs
        self.draft(); self.review()
        movie = film.Film(self.film)
        scene = movie.scene('mara')
        body, refs = jobs.prompt_body(movie, scene), jobs.references_of(movie, scene)
        finish = {'from_take': 1, 'job_id': 'job-1'}
        def kind(settings):
            return jobs.job_kind(movie, scene, settings, body, refs)
        shutil.copytree(os.path.dirname(self.take(1, 'job.json')), os.path.join(self.root, 'runs', 'other', 'take9'))
        self.assertEqual(kind({'draft': True}), 'draft')
        self.assertEqual(kind({'resolution': '4k', 'finish': finish}), 'finish')
        for settings in (None, [], {}, {'draft': True, 'extra': 0}, {'draft': 'yes'}, {'draft': 1},
                         {'draft': False}, {'resolution': '4k'}, {'resolution': '4k', 'finish': finish, 'draft': True},
                         {'resolution': '4K', 'finish': finish}, {'resolution': 4, 'finish': finish},
                         *({'resolution': '4k', 'finish': item} for item in (None, [], {**finish, 'extra': 1},
                           *({**finish, 'from_take': n} for n in (False, 1.0, '1', 0, 9)),
                           *({**finish, 'job_id': j} for j in ('', ' ', None, 1, 'JOB-1', 'other'))))):
            with self.subTest(settings=settings), self.assertRaisesRegex(jobs.Stop, 'does not describe a job.*Nothing was sent'):
                kind(settings)
        # True must be rejected as a type, not looked up as a take called True.
        with self.assertRaisesRegex(jobs.Stop, r"Nothing was sent\.$"):
            kind({'resolution': '4k', 'finish': {**finish, 'from_take': True}})
        movie.data['keeper']['resolution'] = '1080p'
        with self.assertRaisesRegex(jobs.Stop, 'does not describe a job'):
            kind({'resolution': '1080p'})
        movie.data['keeper']['resolution'] = '4k'
        with open(self.take(1, 'job.json'), encoding='utf-8') as handle:
            job = json.load(handle)
        for other in ({'resolution': '1080p'}, {'resolution': '4k', 'finish': finish}):
            self.write(self.take(1, 'job.json'), json.dumps({**job, 'settings': other}))
            with self.assertRaisesRegex(jobs.Stop, 'Nothing was sent'):
                kind({'resolution': '4k', 'finish': finish})
        self.write(self.take(1, 'job.json'), json.dumps(job))
        movie.data['keeper'].update(mode='new-take', resolution='1080p')
        self.assertEqual(kind({'resolution': '1080p'}), 'new-take')
        for settings in ({'resolution': '1080p', 'finish': finish}, {'resolution': '1080p', 'extra': 1},
                         {'resolution': '1080P'}, {'resolution': '720p'}):
            with self.assertRaisesRegex(jobs.Stop, 'Nothing was sent'):
                kind(settings)
        self.assertEqual(len(self.calls('submit')), 1)  # Only the fixture's valid draft.

    def test_picked_draft_requires_boolean_true(self):
        import film, scene_job as jobs
        self.draft(); self.review()
        movie = film.Film(self.film)
        scene = movie.scene('mara')
        body, refs = jobs.prompt_body(movie, scene), jobs.references_of(movie, scene)
        settings = {'draft': 1}
        for name in ('quote.json', 'job.json'):
            record = jobs.read_json(self.take(1, name))
            record['settings'] = settings
            if name == 'quote.json':
                record['fingerprint'] = jobs.fingerprint(body, refs, settings, scene['seconds'])
            self.write(self.take(1, name), json.dumps(record))
        with self.assertRaisesRegex(jobs.Stop, 'Pick a sent draft'):
            jobs.draft_source(movie, scene, 1, body, refs)

    def test_clip_name_accepts_only_known_quality(self):
        import scene_job as jobs
        for quality in ('480p', '720p', '1080p', '4k'):
            self.assertEqual(jobs.clip_quality({'resolution': quality}), quality)
        self.assertEqual(jobs.clip_quality({'draft': True}), 'draft480p')
        for value in (None, {}, {'draft': 1}, {'resolution': 'sub/folder'}, {'resolution': 'sub\\folder'},
                      {'resolution': '4K'}, {'draft': True, 'resolution': 'sub/folder'}):
            with self.assertRaisesRegex(jobs.Stop, 'does not describe a job'):
                jobs.clip_quality(value)

    def test_approval_is_bound_to_take_and_quote_time(self):
        import scene_job as jobs
        quote = {'take': 2, 'at': '2026-01-02T00:00:00Z'}
        own = {'take': 2, 'quote_at': quote['at']}
        jobs.check_approval_binding(own, quote, 2)
        with self.assertRaisesRegex(jobs.Stop, 'run `approve` again'):
            jobs.check_approval_binding(own, {**quote, 'take': 1}, 2)
        with self.assertRaisesRegex(jobs.Stop, 'run `approve` again'):
            jobs.check_approval_binding({**own, 'take': True}, {**quote, 'take': 1}, 1)
        for value in ({**own, 'take': 1}, {**own, 'quote_at': '2026-01-01T00:00:00Z'}, {},
                      {'take': 2}, {'quote_at': quote['at']}):
            with self.assertRaisesRegex(jobs.Stop, 'run `approve` again'):
                jobs.check_approval_binding(value, quote, 2)
        with self.assertRaisesRegex(jobs.Stop, 'run `approve` again'):
            jobs.check_approval_binding(own, quote, 1)
        self.ok('upload'); self.ok('quote', '--draft'); self.ok('approve', '--take', '1', '--by', 'owner: yes')
        approval = jobs.read_json(self.take(1, 'approval.json'))
        self.assertEqual(approval['take'], 1)
        recorded = jobs.read_json(self.take(1, 'quote.json'))
        self.assertEqual(approval['quote_at'], recorded['at'])
        del recorded['at']
        self.write(self.take(1, 'quote.json'), json.dumps(recorded))
        code, out = self.job('approve', '--take', '1', '--by', 'owner: yes')
        self.assertEqual(code, 1, out)
        self.assertIn('quote time', out)
        self.assertNotIn('Traceback', out)

    def test_finish_age_boundaries(self):
        from datetime import datetime, timedelta, timezone
        self.draft(); self.review()
        with open(self.take(1, 'job.json'), encoding='utf-8') as handle:
            job = json.load(handle)
        for hours in (-1, 167, 169):
            sent = datetime.now(timezone.utc) - timedelta(hours=hours)
            self.write(self.take(1, 'job.json'), json.dumps({**job, 'at': sent.strftime('%Y-%m-%dT%H:%M:%SZ')}))
            if hours == 167:
                self.ok('quote', '--from-take', '1')
            else:
                self.refused('seven days', '--from-take', '1')

    def test_change_keeper_at_brief_gate(self):
        self.ok('upload')
        self.refused('brief gate', '--from-take', '1')

    def test_new_keeper_uses_the_users_resolution(self):
        self.choice('new-take', '480p')
        self.ok('upload')
        self.ok('quote')
        call = self.calls('quote')[-1]
        self.assertEqual(call[call.index('--resolution') + 1], '480p')
        self.refused("user's choice", '--resolution', '720p')
        self.refused('new-take', '--from-take', '1')
        self.ok('approve', '--take', '1', '--by', 'owner: yes')
        self.choice('new-take', '1080p')
        code, out = self.job('submit', '--take', '1')
        self.assertEqual(code, 1, out)
        self.assertEqual(self.calls('submit'), [])

    def draft(self):
        self.choice('finish-draft', '4k')
        self.ok('upload')
        self.ok('quote', '--draft')
        self.ok('approve', '--take', '1', '--by', 'owner: yes')
        self.ok('submit', '--take', '1')

    def review(self):
        self.ok('collect', '--take', '1', '--no-download')
        self.write(self.take(1, 'review.md'), 'Answer: checked\n' * 10 + 'Verdict: use whole')

    def test_finish_is_a_separately_priced_take_of_the_picked_job(self):
        self.draft(); self.review()
        self.write('proxy/mode.txt', 'no-finish')
        code, out = self.job('quote', '--from-take', '1')
        self.assertEqual(code, 1, out)
        self.assertIn('cannot finish a draft', out)
        self.assertIn('--finish with --duration', out)
        self.write('proxy/mode.txt', 'ok')
        quoted = self.ok('quote', '--from-take', '1')
        self.assertIn('4212 compute units', quoted)
        self.assertIn('finish of draft take 1', quoted)
        finish = ['--finish', 'job-1', '--resolution', '4k', '--duration', '8']
        self.assertEqual(self.calls('quote')[-1], ['quote', 'seedance-2.5', 'krea', *finish])
        code, out = self.job('submit', '--take', '2')
        self.assertEqual(code, 1, out)
        self.assertIn('No approval is recorded', out)
        self.assertEqual(len(self.calls('submit')), 1)
        self.ok('approve', '--take', '2', '--by', 'owner: yes')
        originals = {}
        for name in ('job.json', 'status.json'):
            with open(self.take(1, name), encoding='utf-8') as handle:
                originals[name] = json.load(handle)
            self.write(self.take(1, name), json.dumps({**originals[name], 'id': 'changed-job'}))
        code, out = self.job('submit', '--take', '2')
        self.assertEqual(code, 1, out)
        self.assertIn('draft no longer matches', out)
        self.assertEqual(len(self.calls('submit')), 1)
        for name, original in originals.items():
            self.write(self.take(1, name), json.dumps(original))
        self.write('proxy/mode.txt', 'no-finish')
        code, out = self.job('submit', '--take', '2')
        self.assertEqual(code, 1, out)
        self.assertIn('cannot finish a draft', out)
        self.assertIn('--finish with --duration', out)
        self.write('proxy/mode.txt', 'ok')
        self.ok('submit', '--take', '2')
        self.assertEqual(self.calls('submit')[-1], ['submit', 'seedance-2.5', 'krea', '--max-units', '4212.00', '--confirm-charge', *finish])
        self.assertEqual(self.job('submit', '--take', '2')[0], 1)
        self.assertEqual(len(self.calls('submit')), 3)  # draft, refused finish, accepted finish
        os.makedirs(os.path.join(self.root, 'clips'))
        self.write('clips/TST_mara_take2_4k.mp4', 'already saved')
        self.assertIn('clips/TST_mara_take2_4k.mp4', self.ok('collect', '--take', '2'))
        with open(self.take(2, 'job.json'), encoding='utf-8') as handle:
            self.assertEqual(json.load(handle)['settings'], {'finish': {'from_take': 1, 'job_id': 'job-1'}, 'resolution': '4k'})
        self.ok('quote', '--from-take', '1')
        self.ok('approve', '--take', '3', '--by', 'owner: yes')
        code, out = self.job('submit', '--take', '3')
        self.assertEqual(code, 1, out)
        self.assertIn('collect and review', out)
        self.assertEqual(len(self.calls('submit')), 3)
        self.write(self.take(2, 'review.md'), 'Answer: checked\n' * 10 + 'Verdict: use whole')
        self.write('proxy/mode.txt', 'uncertain')
        code, out = self.job('submit', '--take', '3')
        self.assertEqual(code, 1, out)
        self.assertIn('OUTCOME UNKNOWN', out)
        self.assertEqual(self.job('submit', '--take', '3')[0], 1)
        self.assertEqual(len(self.calls('submit')), 4)

    def test_finish_quote_and_submit_price_the_drafts_length(self):
        self.draft(); self.review()
        quoted = self.ok('quote', '--from-take', '1')
        self.assertEqual(self.calls('quote')[-1][-2:], ['--duration', '8'])
        self.assertEqual(quoted.splitlines(), [
            'mara take 2: 4212 compute units for 8 s at 4k (finish of draft take 1); 5000 available; affordable: True',
            'Nothing was generated or charged. Show this to the user and ask before `approve` and `submit`.'])
        for take, price in ((1, 760.661), (2, 4212)):
            with open(self.take(take, 'quote.json'), encoding='utf-8') as handle:
                amounts = {k: v for k, v in json.load(handle).items() if k.endswith('units')}
            self.assertEqual(amounts, {'units': price, 'available_units': 5000})
        approved = self.ok('approve', '--take', '2', '--by', 'owner: yes')
        self.assertIn('4212 units, approved by: owner: yes', approved)
        self.ok('submit', '--take', '2')
        self.assertEqual(self.calls('submit')[-1][-2:], ['--duration', '8'])
        for command in ('quote', 'submit'):
            self.assertEqual(len([c for c in self.calls(command) if '--finish' in c]), 1)

    def test_draft_records_must_describe_the_same_take(self):
        self.draft(); self.review()
        for name, patch, message in (
                ('quote.json', {'settings': {'resolution': '480p'}}, 'draft again'),
                ('job.json', {'seconds': 12}, 'draft again'),
                ('status.json', {'id': 'another-job'}, 'completed'),
                ('status.json', {'status': 'scheduled'}, 'completed'),
                ('job.json', {'at': None}, 'sent time')):
            with open(self.take(1, name), encoding='utf-8') as handle:
                original = json.load(handle)
            self.write(self.take(1, name), json.dumps({**original, **patch}))
            self.refused(message, '--from-take', '1')
            self.write(self.take(1, name), json.dumps(original))

    def test_finish_requires_a_sent_completed_reviewed_current_draft(self):
        self.draft()
        self.refused('--from-take')
        self.refused('not with --draft', '--draft', '--from-take', '1')
        self.refused('sent draft', '--from-take', '9')
        self.refused('completed', '--from-take', '1')
        self.ok('collect', '--take', '1', '--no-download')
        self.refused('review', '--from-take', '1')
        self.review()
        with open(self.take(1, 'job.json'), encoding='utf-8') as handle:
            job = json.load(handle)
        for patch, words in (({'settings': {'resolution': '480p'}}, 'sent draft'), ({'at': '2000-01-01T00:00:00Z'}, 'seven days'), ({'id': ''}, 'sent draft')):
            self.write(self.take(1, 'job.json'), json.dumps({**job, **patch}))
            self.refused(words, '--from-take', '1')
        self.write(self.take(1, 'job.json'), json.dumps(job))
        image(os.path.join(self.root, 'plates', 'kitchen.png'), '1280x720')
        self.save()
        self.refused('draft again', '--from-take', '1')
        self.ok('upload')
        self.refused('draft again', '--from-take', '1')
        image(os.path.join(self.root, 'plates', 'kitchen.png'), '1920x1080')
        self.write('prompts/01_mara.txt', SCENE.replace('she stirs.', 'she stirs twice.'))
        self.save()
        self.refused('draft again', '--from-take', '1')


class JobTest(Fixture):
    def test_blocking_reference_is_local_ordered_and_bound(self):
        import pathlib
        path = pathlib.Path(self.root)/'plates'/'setup.png'
        self.assertEqual(script('blocking.py',path,'--start','25','65','--end','65','60')[0],0)
        self.assertEqual(self.calls(),[])
        self.manifest['scenes'][0]['references'].append('blocking:plates/setup.png')
        self.write('prompts/01_mara.txt', SCENE.replace('@Image2 = kitchen.png','@Image2 = kitchen.png · @Image3 = setup.png').replace('Exactly one person','@Image3 — blocking reference: movement left to right only.\nExactly one person'))
        self.save()
        status, text=script('scene_job.py','--dshproxy',self.proxy,'upload','--film',self.film)
        self.assertNotEqual(status,0,'whole-film guide upload must refuse'); self.assertIn('--scene',text); self.assertEqual(self.calls(),[])
        status, text=self.job('upload'); self.assertEqual(status,0,text)
        self.assertEqual(len(self.calls('upload')),3,'the guide must be the third uploaded reference')
        for args in [('quote','--draft'),('approve','--take','1','--by','owner approved this take')]:
            status, text=self.job(*args); self.assertEqual(status,0,text)
        import hashlib
        self.assertEqual(self.calls('upload')[-1][-2:], ['--sha256',hashlib.sha256(path.read_bytes()).hexdigest()])
        refs=self.calls('quote')[0]; self.assertEqual(refs.count('--reference'),3)
        self.assertIn('setup.png',refs[[i for i,x in enumerate(refs) if x=='--reference'][-1]+1])
        approved=path.read_bytes(); image(str(path),'640x360')
        self.assertNotEqual(path.read_bytes(),approved)
        self.assertNotEqual(self.job('submit','--take','1')[0],0); self.assertEqual(self.calls('submit'),[])
        path.write_bytes(approved)
        status, text=self.job('submit','--take','1'); self.assertEqual(status,0,text)
        extract=lambda row:[row[i+1] for i,v in enumerate(row) if v=='--reference']
        self.assertEqual(extract(self.calls('submit')[0]),extract(refs))

    def test_nothing_is_uploaded_or_quoted_before_its_gates_pass(self):
        self.manifest["approvals"]["plates"] = ""
        self.save()
        status, output = self.job("upload")
        self.assertEqual(status, 1)
        self.assertIn("Nothing uploaded", output)
        self.manifest["approvals"].update(plates="owner", prompts="")
        self.save()
        self.assertEqual(self.job("upload")[0], 0)
        status, output = self.job("quote", "--draft")
        self.assertEqual(status, 1)
        self.assertIn("No quote", output)
        self.assertEqual(self.calls("quote"), [])

    def test_a_take_is_sent_once_and_only_after_an_approval_of_that_quote(self):
        self.assertEqual(self.job("upload")[0], 0)
        self.assertEqual(len(self.calls("upload")), 2)
        self.assertEqual(self.job("upload")[0], 0)
        self.assertEqual(len(self.calls("upload")), 2, "an unchanged file is not uploaded twice")
        status, output = self.job("quote", "--draft")
        self.assertEqual(status, 0, output)
        self.assertIn("760.661 compute units", output)
        status, output = self.job("submit", "--take", "1")
        self.assertEqual(status, 1)
        self.assertIn("No approval is recorded", output)
        self.assertEqual(self.calls("submit"), [])
        self.assertEqual(self.job("approve", "--take", "1", "--by", "the owner, 4 Dec, 'go'")[0], 0)
        status, output = self.job("submit", "--take", "1")
        self.assertEqual(status, 0, output)
        sent = self.calls("submit")
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][:5], ["submit", "seedance-2.5", "krea", "--max-units", "760.67"])
        self.assertIn("--draft", sent[0])
        self.assertEqual(sent[0][sent[0].index("--duration") + 1], "8")
        self.assertEqual(sent[0].count("--reference"), 2)
        status, output = self.job("submit", "--take", "1")
        self.assertEqual(status, 1)
        self.assertIn("already sent", output)
        self.assertEqual(len(self.calls("submit")), 1)
        status, output = self.job("collect", "--take", "1", "--no-download")
        self.assertEqual(status, 0, output)
        self.assertTrue(os.path.isfile(self.take(1, "status.json")))
        self.assertIn("NOT REVIEWED", self.status()[1])

    def test_a_prompt_changed_after_the_approval_is_not_sent(self):
        self.job("upload"); self.job("quote", "--resolution", "720p")
        self.job("approve", "--take", "1", "--by", "the owner")
        self.write("prompts/01_mara.txt", SCENE.replace("she stirs.", "she stirs twice."))
        self.save()         # the user approved the new prompt at its gate; the take's approval is still for the old text
        status, output = self.job("submit", "--take", "1")
        self.assertEqual(status, 1)
        self.assertIn("changed since the quote", output)
        self.assertEqual(self.calls("submit"), [])

    def test_a_new_quote_withdraws_the_old_approval(self):
        self.job("upload"); self.job("quote", "--draft")
        self.job("approve", "--take", "1", "--by", "the owner")
        self.job("quote", "--resolution", "720p")
        status, output = self.job("submit", "--take", "1")
        self.assertEqual(status, 1)
        self.assertIn("No approval is recorded", output)
        self.assertEqual(self.calls("submit"), [])

    def test_an_approval_for_another_amount_an_old_quote_or_a_withdrawn_gate_sends_nothing(self):
        self.job("upload"); self.job("quote", "--draft")
        self.job("approve", "--take", "1", "--by", "the owner")
        # The approval on file names another amount than the quote.
        with open(self.take(1, "approval.json"), encoding="utf-8") as handle:
            approval = json.load(handle)
        with open(self.take(1, "approval.json"), "w", encoding="utf-8") as handle:
            json.dump({**approval, "units": 1.0}, handle)
        status, output = self.job("submit", "--take", "1")
        self.assertEqual(status, 1)
        self.assertIn("approval is for a different quote", output)
        with open(self.take(1, "approval.json"), "w", encoding="utf-8") as handle:
            json.dump(approval, handle)
        # The quote is older than an hour.
        with open(self.take(1, "quote.json"), encoding="utf-8") as handle:
            quote = json.load(handle)
        with open(self.take(1, "quote.json"), "w", encoding="utf-8") as handle:
            json.dump({**quote, "at": "2026-01-01T00:00:00Z"}, handle)
        status, output = self.job("submit", "--take", "1")
        self.assertEqual(status, 1)
        self.assertIn("older than 60 minutes", output)
        with open(self.take(1, "quote.json"), "w", encoding="utf-8") as handle:
            json.dump(quote, handle)
        # The approval of the prompts gate is withdrawn after the take was approved.
        self.manifest["approvals"]["prompts"] = ""
        self.save()
        status, output = self.job("submit", "--take", "1")
        self.assertEqual(status, 1)
        self.assertIn("Not sent: gate 'prompts' is not passed", output)
        self.assertEqual(self.calls("submit"), [])
        self.manifest["approvals"]["prompts"] = "the owner"
        self.save()
        self.assertEqual(self.job("submit", "--take", "1")[0], 0)
        self.assertEqual(len(self.calls("submit")), 1)

    def test_an_unknown_outcome_closes_the_take_for_good(self):
        self.job("upload"); self.job("quote", "--draft")
        self.job("approve", "--take", "1", "--by", "the owner")
        self.write("proxy/mode.txt", "uncertain")
        status, output = self.job("submit", "--take", "1")
        self.assertEqual(status, 1)
        self.assertIn("OUTCOME UNKNOWN", output)
        self.write("proxy/mode.txt", "ok")
        status, output = self.job("submit", "--take", "1")
        self.assertEqual(status, 1)
        self.assertIn("outcome is not known", output)
        self.assertEqual(len(self.calls("submit")), 1)
        self.assertIn("OUTCOME UNKNOWN", self.status()[1])
        status, output = self.job("quote", "--draft")
        self.assertIn("take 2", output)

    def test_a_refusal_that_sent_nothing_leaves_the_take_open(self):
        self.job("upload"); self.job("quote", "--draft")
        self.job("approve", "--take", "1", "--by", "the owner")
        self.write("proxy/mode.txt", "refused")
        status, output = self.job("submit", "--take", "1")
        self.assertEqual(status, 1)
        self.assertIn("Not sent (KREA_REFUSED)", output)
        self.write("proxy/mode.txt", "ok")
        self.assertEqual(self.job("submit", "--take", "1")[0], 0)
        self.assertEqual(len(self.calls("submit")), 2)

    def test_a_reference_changed_after_upload_must_be_uploaded_again(self):
        self.job("upload")
        image(os.path.join(self.root, "plates", "kitchen.png"), "1280x720")
        self.save()         # the new plate is approved at its gate, and still has to be uploaded
        status, output = self.job("quote", "--draft")
        self.assertEqual(status, 1)
        self.assertIn("is not uploaded, or changed since it was", output)

    def test_a_dshproxy_without_scene_jobs_is_refused(self):
        with open(os.path.join(self.proxy, "src", "video", "command.js"), "w", encoding="utf-8") as handle:
            handle.write("exports.run = async () => {};")
        status, output = self.job("upload")
        self.assertEqual(status, 1)
        self.assertIn("has no scene jobs", output)


class ReviewTest(Fixture):
    def test_dropout_audit_failure_remains_visible(self):
        import pathlib, review_clip
        from unittest.mock import patch
        clip = pathlib.Path(self.root)/'plain.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=white:s=128x72:r=25:d=1',clip],check=True)
        runner = subprocess.run
        for error, label in [(subprocess.TimeoutExpired('ffmpeg',900),'timed out'),
                             (subprocess.CalledProcessError(1,'ffmpeg'),'decode failed')]:
            def run(args,*a,**kw):
                if 'blackframe=amount=98:threshold=32' in args: raise error
                return runner(args,*a,**kw)
            with self.subTest(label=label), patch('subprocess.run',side_effect=run):
                self.assertEqual(review_clip.main([str(clip),'--out',self.root,'--no-transcript']),0)
                data=json.loads((clip.parent/'measures.json').read_text(encoding='utf8'))
                self.assertIsNone(data['near_black_frames'])
                self.assertIn(label,data['dropout_audit_error'])
                self.assertIn('inspect the full picture', (clip.parent/'review.md').read_text(encoding='utf8'))

    def test_single_frame_black_dropout(self):
        clip = os.path.join(self.root, 'blink.mp4')
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=white:s=128x72:r=25:d=1',
                        '-vf',"drawbox=color=black:t=fill:enable='eq(n,7)'",clip],check=True)
        status, output = script('review_clip.py',clip,'--out',self.root,'--no-transcript')
        self.assertEqual(status,0,output)
        with open(os.path.join(self.root,'measures.json'),encoding='utf8') as f: data=json.load(f)
        self.assertIsNone(data['dropout_audit_error'])
        self.assertEqual(data.get('near_black_frames'), [{'frame':7,'seconds':.28,'percent':100}], 'the one-frame dropout must be located exactly')

    def test_a_review_measures_the_clip_and_counts_as_done_only_when_answered(self):
        clip = os.path.join(self.root, "clip.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=24:d=4", "-f", "lavfi", "-i", "color=c=white:s=640x360:r=24:d=4",
                        "-f", "lavfi", "-i", "sine=f=440:d=8", "-filter_complex", "[0:v][1:v]concat=n=2:v=1[v]", "-map", "[v]", "-map", "2:a", "-shortest", "-pix_fmt", "yuv420p", clip], check=True)
        out = os.path.join(self.root, "runs", "mara", "take1")
        os.makedirs(out)
        status, output = script("review_clip.py", clip, "--out", out, "--prompt", os.path.join(self.root, "prompts", "01_mara.txt"))
        self.assertEqual(status, 0, output)
        with open(os.path.join(out, "measures.json"), encoding="utf-8") as handle:
            measures = json.load(handle)
        self.assertEqual(measures["asked"], {"seconds": 8.0, "cuts": [4.0]})
        self.assertEqual(len(measures["cuts"]), 1)
        self.assertAlmostEqual(measures["cuts"][0], 4.0, delta=0.1)
        self.assertTrue(any("almost no movement" in flag for flag in measures["flags"]), measures["flags"])
        for name in ("sheet.jpg", "last.png", "still_1.png", "still_2.png", "review.md"):
            self.assertTrue(os.path.isfile(os.path.join(out, name)), name)
        with open(os.path.join(out, "status.json"), "w", encoding="utf-8") as handle:
            json.dump({"status": "completed"}, handle)
        self.assertIn("REVIEW OPEN (11 of 11 lines blank)", self.status()[1])
        with open(os.path.join(out, "review.md"), encoding="utf-8") as handle:
            text = handle.read()
        with open(os.path.join(out, "review.md"), "w", encoding="utf-8") as handle:
            handle.write(text.replace("Answer: ", "Answer: yes, checked on the sheet").replace("Verdict: ", "Verdict: use from 0.5 to 3.8 s"))
        self.assertIn("reviewed: use from 0.5 to 3.8 s", self.status()[1])


class TranscriptReviewTest(unittest.TestCase):
    def setUp(self):
        from pathlib import Path
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.clip = self.root / "take.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=96x64:r=12:d=1",
                        "-f", "lavfi", "-i", "anullsrc=r=8000:cl=stereo", "-shortest", self.clip], check=True)

    def review(self, stub, prompt=SCENE, options=()):
        source = self.root / "stub with spaces.py"
        source.write_text("import sys, wave\nfrom pathlib import Path\n"
                          "with wave.open(sys.argv[1]) as w:\n"
                          " assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)\n"
                          "Path(__file__).with_suffix('.wavpath').write_text(sys.argv[1])\n" + stub, encoding="utf-8")
        scene = self.root / "scene.txt"
        scene.write_text(prompt or "", encoding="utf-8")
        result = subprocess.run([sys.executable, os.path.join(HERE, "review_clip.py"), self.clip,
                                 "--out", self.root, *(["--prompt", scene] if prompt is not None else []), *options],
                                capture_output=True, env=dict(os.environ, SEEDANCE_TRANSCRIBER=str(source)))
        self.assertEqual(result.returncode, 0, result.stderr)
        marker = source.with_suffix(".wavpath")
        if marker.exists():
            self.assertFalse(os.path.exists(marker.read_text()), "temporary WAV left behind")
            marker.unlink()
        md = (self.root / "review.md").read_text(encoding="utf-8")
        self.assertEqual(md.splitlines().count("   Answer: "), 10)
        self.assertEqual(md.splitlines().count("Verdict: "), 1)
        self.assertIn("Heard (a machine's transcript)", md)
        return json.loads((self.root / "measures.json").read_text(encoding="utf-8")), md

    def heard(self, prompt, *takes):
        data = {"ok": True, "engine": "stub", "segments": [
            {"start": start, "end": start + 0.4, "text": text, "words": [{"t": round(start + i * .02, 3), "text": w} for i, w in enumerate(text.split())]}
            for start, text in takes]}
        measures, md = self.review(f"print({json.dumps(data)!r})", prompt)
        self.assertEqual(measures["transcript"], data)
        for flag in measures['flags']:
            self.assertIn(flag, md)
        self.assertIn("no speaker labels", md)
        self.assertIn("invent words on a clip without speech", md)
        return measures['flags'], md

    def test_match_order_coverage_extra_speech_and_late_start(self):
        scene = '''SCENE CONTEXT
THE TAKE · 0–10 s
0–1 she walks. 1–3 she says "Five green C-R-M lights blink." 3–5 she says "Close that side door." 5–7 she turns.
DIALOGUE
Guide: "Five green C-R-M lights blink."
Guest: "Close that side door." "Walk down those stairs."
'''
        flags, md = self.heard(scene, (1.76, "5 green CRM lights!"), (3.75, "Close door."), (6.25, "Stairs those down walk!"))
        self.assertIn('guide: "Five green C-R-M lights blink." — **heard** at 1.76 s', md)
        self.assertIn('guest: "Close that side door." — **partly heard** at 3.75 s', md)
        self.assertIn('guest: "Walk down those stairs." — **not heard**', md)
        self.assertIn('1.76–2.16 s: 5 green CRM lights!', md)
        self.assertIn('**extra speech**', md)
        self.assertIn('a scripted line was partly heard: "Close that side door."', flags)
        self.assertIn('a scripted line was not heard: "Walk down those stairs."', flags)
        self.assertIn('speech was heard that is not in the script: "Stairs those down walk!" at 6.25 s', flags)
        self.assertIn('"Five green C-R-M lights blink." starts at 1.76 s; it is written for 1 s', flags)
        self.assertFalse(any('"Close that side door." starts' in flag for flag in flags))

    def test_line_split_on_a_short_pause(self):
        flags, md = self.heard(SCENE, (1, 'Is it'), (1.9, 'done yet?'))
        self.assertIn('"Is it done yet?" — **heard** at 1 s', md)
        self.assertFalse(any('not in the script' in f for f in flags))
        flags, md = self.heard(SCENE, (1, 'Is it'), (2.9, 'done yet?'))
        self.assertIn('"Is it done yet?" — **partly heard**', md)

    def test_longer_line_claims_its_words_first(self):
        flags, md = self.heard('DIALOGUE\nA: "Go."\nB: "Go home."', (0, 'Go home'))
        first = 'a: "Go." — **not heard**'
        second = 'b: "Go home." — **heard** at 0 s'
        self.assertIn(first, md)
        self.assertIn(second, md)
        self.assertLess(md.index(first), md.index(second))

    def test_compound_numbers_on_both_sides(self):
        flags, md = self.heard('DIALOGUE\nA: "25."\nB: "Twenty-five."\nC: "Ninety nine."',
                               (0, 'twenty five'), (3, '25'), (6, 'ninety-nine'))
        for row in ('a: "25." — **heard** at 0 s', 'b: "Twenty-five." — **heard** at 3 s',
                    'c: "Ninety nine." — **heard** at 6 s'):
            self.assertIn(row, md)
        self.assertFalse(any('not in the script' in f for f in flags))

    def test_segment_text_agrees_with_word_list(self):
        for text, ok in [('25', True), ('26', False)]:
            record = {'ok': True, 'engine': 'stub', 'segments': [{'start': 0, 'end': 1, 'text': text,
                      'words': [{'t': 0, 'text': 'twenty'}, {'t': .3, 'text': 'five'}]}]}
            measures, md = self.review(f'print({json.dumps(record)!r})')
            self.assertIs(measures['transcript']['ok'], ok)
            if not ok:
                self.assertIn('No transcript: invalid-output.', md)

    def test_digit_letter_boundaries_and_word_clock(self):
        for words, times, ok in [(['Use','12mm'], [0,.2], True), (['Use','13mm'], [0,.2], False),
                                 (['Use','12mm'], [.5,.2], False), (['Use','12mm'], [0,2], False)]:
            record = {'ok':True,'engine':'stub','segments':[{'start':0,'end':1,'text':'Use 12 mm',
                      'words':[{'text':w,'t':t} for w,t in zip(words,times)]}]}
            measures, _ = self.review(f'print({json.dumps(record)!r})')
            self.assertIs(measures['transcript']['ok'], ok, f'word clock and content: {words} at {times}')

    def test_first_segment_centisecond_preroll_rounding(self):
        # transcribe.cjs: sample 5040 / 16000 = .315 -> .32; sample 240 -> .01.
        for start,t,expected in [(.32,.01,True),(.33,.01,False)]:
            record = {'ok':True,'engine':'stub','segments':[dict(start=start,end=.6,text='Go',words=[dict(t=t,text='Go')])]}
            measures,_=self.review(f'print({json.dumps(record)!r})')
            self.assertIs(measures['transcript']['ok'],expected,'honor the independently rounded preroll')

    def test_preroll_does_not_allow_a_reversed_segment(self):
        # The word precedes both possible ends and falls inside first-segment preroll.
        # Moving only the end across the start must change the review verdict.
        segment = dict(start=.32, text='Go', words=[dict(t=.28, text='Go')])
        for end, accepted in [(.33, True), (.29, False)]:
            record = dict(ok=True, engine='stub', segments=[dict(segment, end=end)])
            with self.subTest(end=end):
                measures, _ = self.review(f'print({json.dumps(record)!r})')
                self.assertEqual(measures['transcript'], record if accepted else {'ok':False,'reason':'invalid-output'})

    def test_one_word_serves_only_one_line(self):
        flags, md = self.heard('DIALOGUE\nA: "Yes."\nB: "Yes."', (0, 'Yes'))
        self.assertIn('a: "Yes." — **heard**', md)
        self.assertIn('b: "Yes." — **not heard**', md)
        self.assertIn('a scripted line was not heard: "Yes."', flags)

    def test_scattered_matches_and_leftovers(self):
        flags, md = self.heard('DIALOGUE\nA: "Try it today."', (0, 'Try the new cheap phone, it is not better, today'))
        self.assertIn('"Try it today." — **partly heard**', md)
        self.assertIn('speech was heard that is not in the script: "the new cheap phone, is not better," at 0.02 s', flags)
        flags, md = self.heard('DIALOGUE\nA: "No."', (0, 'I know no one'))
        self.assertIn('"No." — **heard** at 0.04 s', md)
        self.assertIn('speech was heard that is not in the script: "I know one" at 0 s', flags)

    def test_three_word_line_spans_seven_words(self):
        flags, md = self.heard('DIALOGUE\nA: "Stay right here."', (0, 'Stay for a while right over here'))
        self.assertIn('"Stay right here." — **partly heard**', md)

    def test_line_order_and_early_first_word(self):
        flags, md = self.heard('THE TAKE · 0–5 s\n3–4 says "Stop."\nDIALOGUE\nA: "Stop."\nB: "Go."', (1, 'Go. uh Stop.'))
        self.assertIn('"Stop." starts at 1.04 s; it is written for 3 s', flags)
        self.assertIn('lines were heard in another order than the script: "Go." at 1 s comes before "Stop." at 1.04 s', flags)
        self.assertIn('speech was heard that is not in the script: "uh" at 1.02 s', flags)

    def test_invalid_transcriber_records(self):
        segment = {'start': 0, 'end': 1, 'text': 'Go', 'words': [{'t': 0, 'text': 'Go'}]}
        def output(patch):
            return f"print({json.dumps({'ok': True, 'engine': 'stub', 'segments': [{**segment, **patch}]})!r})"
        for stub in (output({}) + "\nprint('again')", output({'start': -1}), output({'start': 2}),
                     output({'words': {}}), output({'words': {}, 'text': '.'}), output({'words': [{}]}), output({'text': 'bad\x00text'}),
                     "print('[' * 5000 + '0' + ']' * 5000)"):
            with self.subTest(stub=stub):
                measures, md = self.review(stub)
                self.assertEqual(measures['transcript'], {'ok': False, 'reason': 'invalid-output'})
                self.assertIn('No transcript: invalid-output.', md)

    def test_locked_wav_preserves_transcript(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        import review_clip
        helper = self.root / 'stub.py'
        helper.write_text('print(\'{"ok":true,"engine":"stub","segments":[]}\')', encoding='utf-8')
        unlink = os.unlink
        def locked(path, *args, **kwargs):
            if os.path.basename(path) == 'audio.wav':
                raise PermissionError('still open')
            return unlink(path, *args, **kwargs)
        with patch.dict(os.environ, SEEDANCE_TRANSCRIBER=str(helper)), patch.object(tempfile, 'tempdir', str(self.root)), \
                patch.object(os, 'unlink', locked), redirect_stdout(StringIO()):
            self.assertEqual(review_clip.main([str(self.clip), '--out', str(self.root)]), 0)
        measures = json.loads((self.root / 'measures.json').read_text(encoding='utf-8'))
        self.assertEqual(measures['transcript'], {'ok': True, 'engine': 'stub', 'segments': []})

    def test_no_segments_with_a_script(self):
        flags, md = self.heard(SCENE)
        self.assertIn('the script has 1 line(s) and no speech was heard', flags)
        self.assertIn('a scripted line was not heard: "Is it done yet?"', flags)

    def test_segment_without_scripted_lines(self):
        flags, md = self.heard('SCENE CONTEXT\nTHE TAKE · 0–2 s\nA closed door.', (0.25, 'Hello!'))
        self.assertIn('the script has no lines and speech was heard (the model can invent words: listen)', flags)
        self.assertIn('speech was heard that is not in the script: "Hello!" at 0.25 s', flags)

    def test_no_prompt_is_not_a_silent_script(self):
        flags, md = self.heard(None, (0.25, 'Hello!'))
        self.assertIn('0.25–0.65 s: Hello!', md)
        self.assertFalse(any('script' in flag for flag in flags))

    def test_unavailable_transcript_keeps_review_open(self):
        for stub, reason, options in [
                ("sys.exit(1)", "transcriber-exited-1", ()), ("pass", "empty-output", ()),
                ("print('not JSON')", "invalid-output", ()), ("print('{}')", "invalid-output", ()),
                ("print('{\\\"ok\\\":true,\\\"segments\\\":null}')", "invalid-output", ()),
                ("print('{}'); print('{}')", "invalid-output", ()),
                (r'''print(r'{"ok":false,"reason":"\ud800"}')''', "invalid-output", ()),
                ("print('{\\\"ok\\\":false,\\\"reason\\\":\\\"model-not-found\\\"}')", "model-not-found", ()),
                ("sys.exit(9)", "disabled", ("--no-transcript",))]:
            with self.subTest(reason=reason, stub=stub):
                measures, md = self.review(stub, options=options)
                self.assertEqual(measures["transcript"], {"ok": False, "reason": reason})
                self.assertIn(f"No transcript: {reason}. Someone has to listen to this take.", md)
                self.assertFalse(any('heard' in flag for flag in measures['flags']))


class TranscriberTest(unittest.TestCase):
    def test_real_model_on_silence(self):
        from pathlib import Path
        addon = Path(os.environ.get("SEEDANCE_STT_ADDON", Path(os.environ.get("LOCALAPPDATA", "")) /
                     "Programs/DeepSeek Harness/resources/app.asar.unpacked/dsh/node_modules/sherpa-onnx-win-x64/sherpa-onnx.node"))
        models = Path(os.environ.get("SEEDANCE_STT_MODELS", Path(os.environ.get("USERPROFILE", "")) /
                      ".dsh/speech-to-text/sensevoice/models"))
        if not all(p.is_file() for p in (addon, models / "sensevoice-onnx/model.int8.onnx",
                                         models / "sensevoice-onnx/tokens.txt", models / "silero/silero_vad.onnx")):
            self.skipTest("local runtime or speech models unavailable")
        with tempfile.TemporaryDirectory() as root:
            wav = Path(root) / "silence.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
                            "-t", "1", "-c:a", "pcm_s16le", wav], check=True)
            result = subprocess.run(["node", os.path.join(HERE, "transcribe.cjs"), wav], capture_output=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(result.stdout.splitlines()), 1)
            self.assertIs(type(json.loads(result.stdout)["ok"]), bool)


class ReviewFindingsTest(Fixture):
    """One test for each hole the independent review of 4 Dec 2026 found."""

    def lint(self, text):
        self.write("probe.txt", text)
        return script("lint_prompt.py", "--look", os.path.join(self.root, "look.txt"), "--references", "2", os.path.join(self.root, "probe.txt"))

    def ready(self):
        self.job("upload"); self.job("quote", "--draft")
        self.job("approve", "--take", "1", "--by", "the owner, in the test")

    def fill_review(self, number):
        with open(self.take(number, "review.md"), "w", encoding="utf-8") as handle:
            handle.write("\n".join(["Answer: yes"] * 10 + ["Verdict: use whole"]))

    # ---- the job driver ----
    def test_two_sends_started_together_send_once(self):
        self.ready()
        self.write("proxy/mode.txt", "slow")
        command = [sys.executable, os.path.join(HERE, "scene_job.py"), "--dshproxy", self.proxy, "submit", "--take", "1", "--film", self.film, "--scene", "mara"]
        first = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        second = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        codes = sorted([first.wait(), second.wait()])
        self.assertEqual(codes, [0, 1])
        self.assertEqual(len(self.calls("submit")), 1)

    def test_the_cap_is_the_quote_rounded_up_to_a_hundredth_and_never_more(self):
        sys.path.insert(0, HERE)
        import scene_job
        self.assertEqual(scene_job.cap_of(760.661), "760.67")
        self.assertEqual(scene_job.cap_of(1.1), "1.10")
        self.assertEqual(scene_job.cap_of(1712), "1712.00")
        self.ready()
        self.job("submit", "--take", "1")
        self.assertEqual(self.calls("submit")[0][4], "760.67")

    def test_a_reference_replaced_after_the_approval_is_not_sent(self):
        self.ready()
        image(os.path.join(self.root, "plates", "kitchen.png"), "1280x720")
        self.save()         # the new plate is approved at its gate; the take's approval is still for the old one
        self.assertEqual(self.job("upload")[0], 0)
        status, output = self.job("submit", "--take", "1")
        self.assertEqual(status, 1)
        self.assertIn("changed since the quote", output)
        self.assertEqual(self.calls("submit"), [])

    def test_a_send_that_gives_no_answer_at_all_closes_the_take(self):
        self.ready()
        self.write("proxy/mode.txt", "crash")
        status, output = self.job("submit", "--take", "1")
        self.assertEqual(status, 1)
        self.assertIn("OUTCOME UNKNOWN", output)
        self.write("proxy/mode.txt", "ok")
        self.assertEqual(self.job("submit", "--take", "1")[0], 1)
        self.assertEqual(len(self.calls("submit")), 1)

    def test_a_sent_take_takes_no_new_approval_and_no_new_quote(self):
        self.ready()
        self.job("submit", "--take", "1")
        status, output = self.job("approve", "--take", "1", "--by", "the owner, again")
        self.assertEqual(status, 1)
        self.assertIn("already sent", output)
        os.remove(self.take(1, "submit_started.json"))      # even with only job.json left, the take is closed
        with open(self.take(1, "quote.json"), encoding="utf-8") as handle:
            before = handle.read()
        status, output = self.job("quote", "--draft")
        self.assertIn("take 2", output)
        with open(self.take(1, "quote.json"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), before)

    def test_a_quote_the_balance_does_not_cover_cannot_be_approved_or_sent(self):
        self.job("upload")
        self.write("proxy/mode.txt", "poor")
        self.job("quote", "--draft")
        status, output = self.job("approve", "--take", "1", "--by", "the owner, in the test")
        self.assertEqual(status, 1)
        self.assertIn("balance does not cover", output)

    def test_a_clip_address_that_is_not_https_is_not_downloaded(self):
        self.ready()
        self.job("submit", "--take", "1")
        self.write("proxy/mode.txt", "http")
        status, output = self.job("collect", "--take", "1")
        self.assertEqual(status, 1)
        self.assertIn("not https", output)
        self.assertFalse(os.path.isdir(os.path.join(self.root, "clips")) and os.listdir(os.path.join(self.root, "clips")))

    def test_the_next_take_is_not_sent_until_the_last_one_is_reviewed(self):
        self.ready()
        self.job("submit", "--take", "1")
        self.job("quote", "--draft")
        self.job("approve", "--take", "2", "--by", "the owner, in the test")
        status, output = self.job("submit", "--take", "2")
        self.assertEqual(status, 1)
        self.assertIn("collect and review what was already paid for first: mara take 1 (sent, not collected)", output)
        self.job("collect", "--take", "1", "--no-download")
        status, output = self.job("submit", "--take", "2")
        self.assertEqual(status, 1)
        self.assertIn("NOT REVIEWED", output)
        self.assertEqual(len(self.calls("submit")), 1)
        self.fill_review(1)
        status, output = self.job("submit", "--take", "2")
        self.assertEqual(status, 0, output)
        self.assertEqual(len(self.calls("submit")), 2)

    # ---- the gates ----
    def test_a_review_cut_down_to_one_answer_does_not_count(self):
        os.makedirs(os.path.dirname(self.take(1, "x")))
        self.write("runs/mara/take1/status.json", json.dumps({"status": "completed"}))
        self.write("runs/mara/take1/review.md", "Answer: ok\nVerdict: use whole\n")
        self.assertIn("NOT REVIEWED (review.md has 1 of 10 Answer lines", self.status()[1])
        self.fill_review(1)
        self.assertIn("reviewed: use whole", self.status()[1])

    def test_references_in_the_wrong_order_block_the_prompts_gate(self):
        self.manifest["scenes"][0]["references"] = ["location:kitchen", "character:mara"]
        self.save()
        status, output = self.status("--require", "prompts")
        self.assertEqual(status, 1)
        self.assertIn('@Image1 is sent as the plate of kitchen, but its line does not say "location reference"', output)

    def test_an_unfilled_slot_in_the_look_or_the_scene_blocks(self):
        self.write("look.txt", "<Camera and lens.> Real-time motion, no slow motion.")
        self.write("prompts/01_mara.txt", SCENE.replace(LOOK, "<Camera and lens.> Real-time motion, no slow motion."))
        status, output = self.status("--require", "prompts")
        self.assertEqual(status, 1)
        self.assertIn("unfilled <slot>", output)
        status, output = self.lint(SCENE.replace("The spoon clinks on the mug.", "<Three or four small physical facts.>"))
        self.assertIn("ERROR unfilled-slot", output)

    def test_files_outside_the_film_folder_and_bad_ids_are_not_accepted(self):
        elsewhere = tempfile.mkdtemp(prefix="film-test-outside-")
        self.addCleanup(shutil.rmtree, elsewhere, True)
        outside = os.path.join(elsewhere, "plate.png")
        image(outside, "1920x1080")
        self.manifest["locations"][0]["plate"] = outside
        self.save()
        self.assertIn("kitchen: the location plate is missing", self.status()[1])
        self.manifest["locations"][0]["plate"] = os.path.relpath(outside, self.root)
        self.save()
        self.assertIn("kitchen: the location plate is missing", self.status()[1])
        self.manifest["locations"][0]["plate"] = "plates/kitchen.png"
        self.manifest["scenes"][0]["id"] = "../mara"
        self.save()
        self.assertIn('an id may hold only letters', self.status()[1])

    def test_the_plate_checks_have_teeth(self):
        image(os.path.join(self.root, "plates", "kitchen.png"), "1024x1024")
        self.assertIn("not 16:9", self.status()[1])
        image(os.path.join(self.root, "plates", "kitchen.png"), "1920x1080")
        self.manifest["locations"][0]["light"] = "moody"
        self.save()
        self.assertIn("name the lighting style of this location", self.status()[1])
        self.manifest["locations"] = []
        self.manifest["scenes"][0]["references"] = ["character:mara"]
        self.save()
        self.assertIn("the manifest lists no locations", self.status()[1])
        self.manifest["no_plates_reason"] = "a lighting rehearsal: the room is written in text"
        self.save()
        self.assertNotIn("the manifest lists no locations", self.status()[1])

    def test_a_missing_bible_and_the_same_photo_twice_block_casting(self):
        os.remove(os.path.join(self.root, "characters", "mara.md"))
        self.manifest["characters"][0]["photos"] = ["cast/mara_1.jpg", "cast/mara_1.jpg"]
        self.save()
        status, output = self.status("--require", "casting")
        self.assertEqual(status, 1)
        self.assertIn("the character bible file is missing", output)
        self.assertIn("found 1", output)

    def test_an_approval_recorded_by_the_script_goes_stale_when_a_file_changes(self):
        self.manifest["approvals"]["plates"] = ""
        self.save()
        status, output = script("film.py", "approve", self.film, "plates", "--by", "the owner, 4 Dec: 'the plates are fine'")
        self.assertEqual(status, 0, output)
        self.assertEqual(self.status("--require", "plates")[0], 0)
        image(os.path.join(self.root, "plates", "kitchen.png"), "1280x720")
        status, output = self.status("--require", "plates")
        self.assertEqual(status, 1)
        self.assertIn("a file changed after the approval was recorded", output)
        # An approval is not recorded for a gate that still has problems, or out of order.
        self.manifest["approvals"].update(sheets="", plates="")
        self.save()
        status, output = script("film.py", "approve", self.film, "plates", "--by", "the owner, 4 Dec: 'fine'")
        self.assertEqual(status, 1)
        self.assertIn("gate 'sheets' comes first", output)

    # ---- the linter ----
    def test_every_kind_of_quote_mark_counts_as_speech(self):
        for note in ("'done'", "‘done’", "{Not yet.}", "«done»", "„done“", "“done”"):
            status, output = self.lint(SCENE.replace("she stirs.", f"she stirs, the word {note} hit hard."))
            self.assertIn("ERROR quoted-fragment", output, note)
        status, output = self.lint(SCENE.replace("she stirs.", "she stirs; it's Mara's own mug and the kids' spoon."))
        self.assertEqual(status, 0, output)

    def test_repeated_blocks_hidden_characters_and_reference_forms_are_errors(self):
        self.assertIn("ERROR repeated-block", self.lint(SCENE + "\nPHYSICS\nAgain.\n")[1])
        self.assertIn("ERROR hidden-characters", self.lint(SCENE.replace("she stirs.", "she stirs\u200b."))[1])
        self.assertIn("ERROR reference-undeclared", self.lint(SCENE.replace("Exactly one person", "As in @image 3, exactly one person"))[1])
        swapped = SCENE.replace("@Image1 — Mara", "@Image9 — Mara").replace("@Image2 — location", "@Image1 — location").replace("@Image9 — Mara", "@Image2 — Mara")
        swapped = swapped.replace("@Image1 — location reference: a small kitchen with a pine table. Use it for layout, materials and light, 100% match. It does not control camera angle or framing.\n", "")
        self.assertIn("ERROR reference-order", self.lint(swapped)[1])

    def test_placeholder_words_with_a_hyphen_and_spaced_claims_are_caught_and_holding_a_thing_is_not_a_stall(self):
        self.assertIn("ERROR placeholder-word", self.lint(SCENE.replace("A short ad scene.", "A cinematic-looking ad scene."))[1])
        self.assertIn("ERROR open-claim", self.lint(SCENE.replace("Quiet kitchen,", "Quiet kitchen [ CLAIM: to supply ],"))[1])
        status, output = self.lint(SCENE.replace("she puts the mug down.", "she holds the mug in both hands."))
        self.assertNotIn("stall-word", output)
        self.assertIn("WARN stall-word", self.lint(SCENE.replace("she puts the mug down.", "she holds, eyes on the phone."))[1])


class BriefKeeperTest(Fixture):
    def blocked(self, words):
        self.save()
        status, output = self.status("--require", "brief")
        self.assertEqual(status, 1, output)
        self.assertIn(f"gate 'brief' is not passed: {words}", output)
        status, output = script("film.py", "approve", self.film, "brief", "--by", "owner now: yes")
        self.assertEqual(status, 1, output)
        self.assertIn(words, output)

    def test_keeper_requires_a_valid_choice_and_the_users_words(self):
        valid = self.manifest.pop("keeper")
        missing = "Ask the user how to render keepers and record the choice in keeper."
        self.blocked(missing)
        for value in (None, [], 42):
            self.manifest["keeper"] = value
            self.blocked(missing)
        for key, invalid, message in (
                ("mode", "auto", "Set keeper.mode to finish-draft or new-take."),
                ("resolution", "4k", "For new-take, set keeper.resolution to one of 480p, 720p, 1080p."),
                ("asked", " 123456789 ", "In keeper.asked record who answered, when, and their words.")):
            for value in (None, [], 42, invalid):
                self.manifest["keeper"] = {**valid, key: value}
                self.blocked(message)
            self.manifest["keeper"] = {k: v for k, v in valid.items() if k != key}
            self.blocked(message)
        self.manifest["keeper"] = {**valid, "mode": "finish-draft"}
        self.blocked("For finish-draft, set keeper.resolution to one of 1080p, 4k.")
        for gate in ("creative", "casting", "sheets", "plates", "prompts"):
            status, out = self.status("--require", gate)
            self.assertEqual(status, 1, out)
            self.assertIn("gate 'brief' is not passed: For finish-draft", out)
        self.assertEqual(self.job("upload")[0], 1)
        self.assertEqual(self.job("quote", "--draft")[0], 1)
        self.assertEqual(self.calls(), [])

    def test_answer_length_and_word_count(self):
        for answer in ('yes 1080p!', 'a b c def'):
            self.manifest['keeper']['asked'] = answer
            self.blocked('In keeper.asked record who answered, when, and their words.')

    def test_resolution_case(self):
        self.manifest['keeper'].update(mode='finish-draft', resolution='4K')
        self.blocked('For finish-draft, set keeper.resolution to one of 1080p, 4k.')

    def test_stale_coverage_explained(self):
        note = 'the brief gate covers how keepers are rendered (keeper); this approval does not say that it did. Ask the user and approve again'
        for fields in (None, ['title', 'brief', 'code']):
            record = {'files': 'older fingerprint', 'by': 'owner approved earlier'}
            if fields is not None:
                record['fields'] = fields
            self.raw(lambda data: data['approvals'].update(brief=record))
            code, out = self.status('--require', 'brief')
            self.assertEqual(code, 1, out)
            self.assertIn('a file changed after the approval was recorded', out)
            self.assertIn(note, out)
        self.assertEqual(script('film.py', 'approve', self.film, 'brief', '--by', 'owner approved today')[0], 0)
        with open(self.film, encoding='utf-8') as handle:
            self.assertEqual(set(json.load(handle)['approvals']['brief']['fields']), {'title', 'brief', 'code', 'keeper'})
        self.assertEqual(self.status('--require', 'brief')[0], 0)

    def test_each_keeper_field_reopens_brief(self):
        self.manifest["keeper"]["resolution"] = "1080p"
        self.save()
        for key, value in (("mode", "finish-draft"), ("resolution", "4k"), ("asked", "owner later: keep that shot")):
            self.assertEqual(script("film.py", "approve", self.film, "brief", "--by", "owner now: yes")[0], 0)
            self.raw(lambda data: data["keeper"].update({key: value}))
            status, out = self.status("--require", "brief")
            self.assertEqual(status, 1, out)
            self.assertIn("gate 'brief' is not passed: a file changed after the approval was recorded", out)

    def test_changing_keeper_preserves_creative_approval(self):
        for gate in ("brief", "creative"):
            self.assertEqual(script("film.py", "approve", self.film, gate, "--by", "owner now: yes")[0], 0)
        self.raw(lambda data: data["keeper"].update(resolution="1080p"))
        status, out = self.status("--require", "creative")
        self.assertIn("[PASS] creative", out)  # Its own fingerprint still matches.
        self.assertEqual(status, 1, out)
        self.assertIn("gate 'brief' is not passed: a file changed after the approval was recorded", out)


class CreativeGateTest(Fixture):
    """The gate that turns a request into scenes, people, a script and a lighting decision."""

    def blocked(self, words):
        self.save()
        status, output = self.status("--require", "creative")
        self.assertEqual(status, 1, output)
        self.assertIn(words, output)

    def test_the_idea_the_style_and_its_reason_are_required(self):
        self.manifest["idea"] = ""
        self.blocked('the manifest has no "idea"')
        self.manifest.update(idea="A woman asks her phone whether dinner is done.", style_reason="because")
        self.blocked('the manifest has no "style_reason"')

    def test_every_scene_needs_a_length_a_beat_and_a_script(self):
        scene = self.manifest["scenes"][0]
        scene["seconds"] = 45
        self.blocked('"seconds" must be a whole number from 4 to 30')
        scene.update(seconds=8, beat="")
        self.blocked('the scene has no "beat"')
        scene["beat"] = "she asks her phone and reads the answer"
        del scene["lines"]
        self.blocked('"lines" must be a list')
        scene["lines"] = []                      # a scene without speech is allowed at this gate
        self.save()
        self.assertEqual(self.status("--require", "creative")[0], 0)

    def test_a_script_that_cannot_fit_or_holds_a_claim_or_a_quote_is_blocked(self):
        scene = self.manifest["scenes"][0]
        scene["lines"] = [{"speaker": "Mara", "text": " ".join(["word"] * 40)}]
        self.blocked("40 spoken words do not fit 8 s")
        scene["lines"] = [{"speaker": "Mara", "text": "It saves [CLAIM — to supply] a week."}]
        self.blocked("unresolved [CLAIM")
        for text in ('She said "done" already.', "She said {done} already.", "She said ‘done’ already.", "She said 'done' already.", "She said «done» already."):
            scene["lines"] = [{"speaker": "Mara", "text": text}]
            self.blocked("holds a quote mark or a brace")
        scene["lines"] = [{"speaker": "Mara", "text": "It's Mara's, isn't it?"}]     # apostrophes are not quote marks
        self.save()
        self.assertNotIn("holds a quote mark", self.status()[1])

    def test_people_and_places_need_a_role_a_description_and_a_lighting_style(self):
        self.manifest["characters"][0]["role"] = ""
        self.blocked('mara: the character has no "role"')
        self.manifest["characters"][0]["role"] = "the cook"
        self.manifest["locations"][0]["description"] = ""
        self.blocked('kitchen: the location has no "description"')
        self.manifest["locations"][0].update(description="a small kitchen with a pine table", light="moody")
        self.blocked("name the lighting style of this location")
        self.manifest["locations"][0]["light"] = "window-side"
        self.manifest["scenes"][0]["references"] = ["character:nobody", "location:kitchen"]
        self.blocked("the reference 'character:nobody' is not in the manifest")

    def test_the_prompt_must_hold_the_approved_script_and_cut_plan(self):
        self.manifest["scenes"][0]["lines"] = [{"speaker": "Mara", "text": "Is dinner done yet?"}]
        self.save()
        status, output = self.status("--require", "prompts")
        self.assertEqual(status, 1)
        self.assertIn("the DIALOGUE block does not hold the approved script, speaker by speaker and line for line", output)
        self.manifest["scenes"][0].update(lines=[{"speaker": "Mara", "text": "Is it done yet?"}], cuts=[5.0])
        self.save()
        status, output = self.status("--require", "prompts")
        self.assertEqual(status, 1)
        self.assertIn("the prompt cuts at [4.0] and the approved cut plan is [5.0]", output)

    def test_a_recorded_creative_approval_goes_stale_when_the_script_changes(self):
        self.manifest["approvals"]["creative"] = ""
        self.save()
        status, output = script("film.py", "approve", self.film, "creative", "--by", "the owner, 4 Dec: 'yes, that script'")
        self.assertEqual(status, 0, output)
        self.assertEqual(self.status("--require", "creative")[0], 0)
        with open(self.film, encoding="utf-8") as handle:
            self.manifest = json.load(handle)
        self.manifest["scenes"][0]["beat"] = "she asks her phone and throws it in the sink"
        self.blocked("a file changed after the approval was recorded")

    def test_nothing_is_quoted_before_the_creative_gate_passes(self):
        self.manifest["approvals"]["creative"] = ""
        self.save()
        status, output = self.job("upload")
        self.assertEqual(status, 1)
        self.assertIn("gate 'creative' is not passed", output)
        self.assertEqual(self.calls(), [])


class PublishReviewTest(Fixture):
    """One test for each hole the pre-publish review of 4 Dec 2026 found."""

    def creative(self):
        return self.status("--require", "creative")

    def blocked(self, words, require="creative"):
        self.save()
        status, output = self.status("--require", require)
        self.assertEqual(status, 1, output)
        self.assertIn(words, output)
        self.assertNotIn("Traceback", output)

    def test_an_approval_typed_into_the_manifest_by_hand_does_not_count(self):
        for typed in ("the owner said yes", {"by": "the owner said yes"}, {"by": "the owner said yes", "files": ""}, True):
            self.raw(lambda data: data["approvals"].update(brief=typed))
            status, output = self.status("--require", "brief")
            self.assertEqual(status, 1, f"{typed!r}: {output}")
            self.assertIn("typed into the manifest by hand does not count", output)
            status, output = self.job("upload")
            self.assertEqual(status, 1)
            self.assertEqual(self.calls(), [])

    def test_a_creative_approval_goes_stale_when_any_decision_it_covers_changes(self):
        changes = {
            "the idea": lambda d: d.update(idea="A man asks his phone whether the bread is done and sighs at the answer."),
            "the style": lambda d: d.update(style="lamps in frame, three stops"),
            "the reason": lambda d: d.update(style_reason="An evening kitchen with one lamp: a pool of warm light fits the worry."),
            "a role": lambda d: d["characters"][0].update(role="the neighbour, about 60"),
            "a name": lambda d: d["characters"][0].update(name="Tom"),
            "a place": lambda d: d["locations"][0].update(description="a large kitchen with a marble island"),
            "a light": lambda d: d["locations"][0].update(light="overcast"),
            "a length": lambda d: d["scenes"][0].update(seconds=9),
            "a beat": lambda d: d["scenes"][0].update(beat="she asks her phone and throws it into the sink"),
            "a line": lambda d: d["scenes"][0].update(lines=[{"speaker": "Mara", "text": "Is it ready yet?"}]),
            "a speaker": lambda d: d["scenes"][0].update(lines=[{"speaker": "Tom", "text": "Is it done yet?"}]),
            "a cut": lambda d: d["scenes"][0].update(cuts=[5.0]),
            "the references": lambda d: d["scenes"][0].update(references=["location:kitchen", "character:mara"]),
        }
        for what, change in changes.items():
            self.save()
            self.assertEqual(self.creative()[0], 0, what)
            self.raw(change)
            status, output = self.creative()
            self.assertEqual(status, 1, f"{what}: {output}")
            self.assertIn("gate 'creative' is not passed: a file changed after the approval was recorded", output, what)

    def test_a_change_to_the_creative_file_makes_its_approval_stale(self):
        self.write("creative.md", "A different film.")
        status, output = self.creative()
        self.assertEqual(status, 1)
        self.assertIn("a file changed after the approval was recorded", output)

    def test_wrong_types_in_the_manifest_do_not_pass_as_text(self):
        for key in ("name", "role"):
            for value in (None, False, 7, ["Mara"]):
                self.manifest["characters"][0][key] = value
                self.blocked(f'mara: the character has no "{key}"')
            self.manifest["characters"][0][key] = "Mara"
        for value in (None, ["A woman asks her phone whether dinner is done."], 12345678901234567890123):
            self.manifest["idea"] = value
            self.blocked('the manifest has no "idea"')
        self.manifest["idea"] = "A woman asks her phone whether dinner is done and laughs."
        self.manifest["locations"][0]["description"] = ["a small kitchen with a pine table"]
        self.blocked('kitchen: the location has no "description"')
        self.manifest["locations"][0]["description"] = "a small kitchen with a pine table"
        self.manifest["scenes"][0]["beat"] = None
        self.blocked('the scene has no "beat"')

    def test_a_line_needs_a_speaker_and_a_text(self):
        for line in ({"speaker": None, "text": "Is it done yet?"}, {"speaker": "", "text": "Is it done yet?"}, {"text": "Is it done yet?"},
                     {"speaker": "Mara", "text": None}, {"speaker": "Mara"}, "Is it done yet?"):
            self.manifest["scenes"][0]["lines"] = [line]
            self.blocked('"lines" must be a list')

    def test_the_length_is_a_whole_number_and_not_text(self):
        for seconds in (8.0, "8", True, None, 3, 31):
            self.manifest["scenes"][0]["seconds"] = seconds
            self.blocked('"seconds" must be a whole number from 4 to 30')

    def test_the_cut_plan_is_a_list_of_times_inside_the_scene(self):
        scene = self.manifest["scenes"][0]
        for cuts in ("4.0", 4.0, None, ["4"], [True], [[4.0]]):
            scene["cuts"] = cuts
            self.blocked('"cuts" must be a list of the planned cut times')
        del scene["cuts"]
        self.blocked('"cuts" must be a list of the planned cut times')
        for cuts in ([9.0], [0], [8], [5.0, 4.0], [4.0, 4.0]):
            scene["cuts"] = cuts
            self.blocked("the planned cut times must rise and lie inside the scene's 8 s")
        scene["cuts"] = [4]                      # a whole number of seconds is a time too
        self.save()
        self.assertEqual(self.status("--require", "prompts")[0], 0)

    def test_a_prompt_with_speech_the_script_does_not_have_is_refused(self):
        self.manifest["scenes"][0]["lines"] = []
        self.blocked("the DIALOGUE block does not hold the approved script", require="prompts")
        del self.manifest["scenes"][0]["lines"]
        self.blocked("the DIALOGUE block does not hold the approved script", require="prompts")

    def test_a_line_given_to_another_speaker_in_the_prompt_is_refused(self):
        self.manifest["scenes"][0]["lines"] = [{"speaker": "Tom", "text": "Is it done yet?"}]
        self.blocked("the DIALOGUE block does not hold the approved script", require="prompts")
        self.manifest["scenes"][0]["lines"] = [{"speaker": "MARA", "text": " Is it done yet? "}]     # case and outer spaces do not matter
        self.save()
        self.assertEqual(self.status("--require", "prompts")[0], 0)

    def test_references_that_are_not_a_list_are_reported_and_do_not_crash(self):
        for value in (None, "character:mara", [None], [7]):
            self.manifest["scenes"][0]["references"] = value
            self.blocked('"references" must be a list')
            status, output = self.job("upload")
            self.assertEqual(status, 1)
            self.assertNotIn("Traceback", output)

    def test_a_one_letter_slot_is_still_a_slot(self):
        self.write("creative.md", "Scene 1 runs <n> seconds.")
        self.blocked("the creative file still has an unfilled <slot>")

    def test_a_film_without_its_creative_file_or_a_place_description_is_blocked(self):
        os.remove(os.path.join(self.root, "creative.md"))
        self.blocked("the creative file is missing")
        self.write("creative.md", "The film.")
        self.manifest["locations"][0]["description"] = "kitchen"
        self.blocked('kitchen: the location has no "description"')

    def test_a_scene_filter_does_not_hide_another_scene_from_the_creative_gate(self):
        self.manifest["scenes"].append({"id": "second", "seconds": 4, "beat": "", "cuts": [], "prompt": "prompts/01_mara.txt",
                                        "lines": [{"speaker": "Mara", "text": " ".join(["word"] * 43)}], "references": ["character:mara", "location:kitchen"]})
        self.save()
        status, output = self.status("--scene", "mara", "--require", "prompts")
        self.assertEqual(status, 1, output)
        self.assertIn('second: the scene has no "beat"', output)
        self.assertIn("second: 43 spoken words do not fit 4 s", output)
        status, output = self.job("upload")
        self.assertEqual(status, 1)
        self.assertEqual(self.calls(), [])

    def test_a_gate_is_not_recorded_while_an_earlier_approval_is_stale(self):
        self.manifest["approvals"]["creative"] = ""
        self.save()
        self.write("brief.md", "The brief, rewritten after it was approved.")
        status, output = script("film.py", "approve", self.film, "creative", "--by", "the owner, 4 Dec: 'yes, go'")
        self.assertEqual(status, 1, output)
        self.assertIn("gate 'brief' comes first and is not passed", output)

    def test_approve_refuses_a_gate_that_still_has_problems(self):
        self.manifest["approvals"]["creative"] = ""
        self.manifest["idea"] = ""
        self.save()
        status, output = script("film.py", "approve", self.film, "creative", "--by", "the owner, 4 Dec: 'yes, go'")
        self.assertEqual(status, 1, output)
        self.assertIn('the manifest has no "idea"', output)
        self.assertEqual(self.creative()[0], 1)


class FixesReviewTest(Fixture):
    """One test for each hole the third review of 4 Dec 2026 found."""

    PROMPT = "prompts/01_mara.txt"
    ROW = 'Mara: "Is it done yet?" — dry, quick.'
    LAUGH = "6.0–8.0 she laughs through her nose"

    def extras(self):
        """A second person and a second place, each with files of their own."""
        for name in ("cast/tom_1.jpg", "cast/tom_2.jpg", "characters/tom.md"):
            self.write(name, "tom: " + name)
        image(os.path.join(self.root, "sheets", "tom.png"), "2400x800")
        image(os.path.join(self.root, "sheets", "tom_2.4x1.png"), "2400x1000")
        image(os.path.join(self.root, "plates", "hall.png"), "1280x720")
        self.manifest["characters"].append({
            "id": "tom", "name": "Tom", "role": "the neighbour, about 60", "photos": ["cast/tom_1.jpg", "cast/tom_2.jpg"],
            "rights": "team member, agreed in writing", "bible": "characters/tom.md", "identifying_details": ["a grey moustache", "a red scarf"],
            "sheet": "sheets/tom.png", "sheet_padded": "sheets/tom_2.4x1.png"})
        self.manifest["locations"].append({"id": "hall", "description": "a narrow hall with a coat rack", "plate": "plates/hall.png",
                                           "light": "overcast", "plate_matches_light": True})

    def goes_stale(self, gate, what, change):
        self.save()
        self.assertEqual(self.status("--require", gate)[0], 0, what)
        self.raw(change)
        status, output = self.status("--require", gate)
        self.assertEqual(status, 1, f"{what}: {output}")
        self.assertIn(f"gate '{gate}' is not passed: a file changed after the approval was recorded", output, what)

    def prompts(self):
        self.save()
        status, output = self.status("--require", "prompts")
        self.assertNotIn("Traceback", output)
        return status, output

    def test_giving_one_person_anothers_sheet_or_one_place_anothers_plate_reopens_the_gate(self):
        self.extras()

        def swap(key, field):
            def change(data):
                first, second = data[key][0], data[key][1]
                first[field], second[field] = second[field], first[field]
            return change

        self.goes_stale("sheets", "padded sheets swapped", swap("characters", "sheet_padded"))
        self.goes_stale("sheets", "sheets swapped", swap("characters", "sheet"))
        self.goes_stale("plates", "plates swapped", swap("locations", "plate"))
        self.goes_stale("casting", "bibles swapped", swap("characters", "bible"))
        self.goes_stale("casting", "photos swapped", swap("characters", "photos"))

    def test_the_decisions_a_gate_rests_on_are_part_of_its_approval(self):
        self.extras()
        cases = [
            ("brief", "the title", lambda d: d.update(title="Another film")),
            ("casting", "the identifying details", lambda d: d["characters"][0].update(identifying_details=["short red hair", "a green wool jumper"])),
            ("casting", "the rights note", lambda d: d["characters"][0].update(rights="found on a social network, nobody asked")),
            ("casting", "the order of the photos", lambda d: d["characters"][0].update(photos=["cast/mara_2.jpg", "cast/mara_1.jpg"])),
            ("plates", "an exception in place of a matching plate", lambda d: d["locations"][0].update(plate_matches_light=False, light_exception="accepted for a first draft")),
            ("plates", "an exception note", lambda d: d["locations"][0].update(light_exception="accepted for a first draft")),
            ("plates", "a reason to work without plates", lambda d: d.update(no_plates_reason="the room is written in the prompt")),
            ("prompts", "a scene's own look file", lambda d: d["scenes"][0].update(look="look.txt")),
        ]
        for gate, what, change in cases:
            self.goes_stale(gate, what, change)

    def test_claiming_after_the_approval_that_a_plate_matches_its_light_reopens_the_gate(self):
        # Approved with an exception on record; afterwards the manifest is changed to say the plate matches.
        self.manifest["locations"][0].update(plate_matches_light=False, light_exception="accepted for a first draft")
        self.goes_stale("plates", "the flag alone", lambda d: d["locations"][0].update(plate_matches_light=True))

    def test_a_spoken_line_with_no_speaker_before_it_is_refused(self):
        extra = SCENE.replace(self.ROW, self.ROW + '\nThen she adds "Buy now!" — loud.').replace(self.LAUGH, '6.0–8.0 she says: "Buy now!" and laughs through her nose')
        self.write(self.PROMPT, extra)
        status, output = self.prompts()
        self.assertEqual(status, 1, output)
        self.assertIn("the DIALOGUE block does not hold the approved script", output)
        # Even when the script has the line, a row without a speaker does not carry it.
        self.manifest["scenes"][0]["lines"].append({"speaker": "Mara", "text": "Buy now!"})
        status, output = self.prompts()
        self.assertEqual(status, 1, output)
        self.assertIn("the DIALOGUE block does not hold the approved script", output)
        self.write(self.PROMPT, extra.replace("Then she adds", "Mara:"))
        self.assertEqual(self.prompts()[0], 0)

    def test_two_speakers_on_one_row_are_told_apart(self):
        two = SCENE.replace(self.ROW, 'Mara: "Is it done yet?" Tom (off-screen, next door): "Not yet."').replace(self.LAUGH, '6.0–8.0 a voice answers: "Not yet." and she laughs through her nose')
        self.write(self.PROMPT, two)
        self.manifest["scenes"][0]["lines"] = [{"speaker": "Mara", "text": "Is it done yet?"}, {"speaker": "Mara", "text": "Not yet."}]
        status, output = self.prompts()
        self.assertEqual(status, 1, output)
        self.assertIn("the DIALOGUE block does not hold the approved script", output)
        self.manifest["scenes"][0]["lines"][1]["speaker"] = "Tom"
        self.assertEqual(self.prompts()[0], 0)

    def test_ordinary_ways_of_writing_a_speaker_are_accepted(self):
        rows = ('- Mara: "Is it done yet?"', '1. Mara: "Is it done yet?"', 'Mara, whispering: "Is it done yet?"', 'Mara — softly: "Is it done yet?"',
                'Mara (at the table (pine), tired; note: quiet): "Is it done yet?" — dry.', 'MARA: “Is it done yet?”')
        for row in rows:
            self.write(self.PROMPT, SCENE.replace(self.ROW, row))
            status, output = self.prompts()
            self.assertEqual(status, 0, f"{row}: {output}")
        self.manifest["scenes"][0]["lines"] = [{"speaker": "Mara (the cook)", "text": "Is it done yet?"}]
        self.write(self.PROMPT, SCENE)
        self.assertEqual(self.prompts()[0], 0)

    def test_a_malformed_manifest_gets_messages_not_tracebacks(self):
        def check(what):
            status, output = self.status("--require", "prompts")
            self.assertEqual(status, 1, f"{what}: {output}")
            self.assertNotIn("Traceback", output, what)
            status, output = self.job("upload")
            self.assertEqual(status, 1, f"{what}: {output}")
            self.assertNotIn("Traceback", output, what)

        for key in ("scenes", "characters", "locations"):
            for value in (None, 5, "x", [None, 7]):
                self.save()
                self.raw(lambda data: data.__setitem__(key, value))
                check(f"{key} = {value!r}")
        for key in ("photos", "identifying_details"):
            self.save()
            self.raw(lambda data: data["characters"][0].__setitem__(key, None))
            check(f"{key} = None")
        self.write("film.json", "[]")
        check("the manifest is a list")
        self.assertEqual(self.calls(), [])

    def test_an_approval_can_be_recorded_over_a_broken_approvals_entry(self):
        for broken in (None, [], "yes"):
            self.manifest["approvals"] = broken
            self.write("film.json", json.dumps(self.manifest, indent=1))
            status, output = script("film.py", "approve", self.film, "brief", "--by", "the owner, 4 Dec: 'the brief is right'")
            self.assertEqual(status, 0, f"{broken!r}: {output}")
            self.assertNotIn("Traceback", output)
            self.assertEqual(self.status("--require", "brief")[0], 0)

    def test_an_approval_needs_who_when_and_their_words(self):
        self.manifest["approvals"]["creative"] = ""
        self.save()
        for by in ("ok", "   yes    ", ""):
            status, output = script("film.py", "approve", self.film, "creative", "--by", by)
            self.assertEqual(status, 1, output)
            self.assertIn("Record who approved, when, and their words.", output)
        self.assertEqual(self.status("--require", "creative")[0], 1)

    def test_every_person_place_and_scene_needs_its_own_id(self):
        self.manifest["scenes"].append(dict(self.manifest["scenes"][0]))
        self.save()
        status, output = self.status("--require", "creative")
        self.assertEqual(status, 1, output)
        self.assertIn("scenes: an id is used twice", output)
        for bad in (None, 7, "", "../x"):
            self.manifest["scenes"][1]["id"] = bad
            self.save()
            status, output = self.status("--scene", "mara", "--require", "creative")
            self.assertEqual(status, 1, f"{bad!r}: {output}")
            self.assertIn('scenes: every entry needs an "id"', output)
            self.assertNotIn("Traceback", output)


if __name__ == "__main__":
    unittest.main()
