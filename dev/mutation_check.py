"""Mutation check for the skill's scripts: weaken one guard at a time and see whether the tests notice.

    python dev/mutation_check.py [PREFIX] [--workers N]

It never changes the skill itself: it copies the skill into temporary folders and rewrites the copies.
Each mutant is one exact replacement in one script; the pipeline tests then run on that copy and stop at
the first failure. A mutant is CAUGHT when a test fails, SURVIVED when every test still passes, and a
SETUP ERROR when its search text is no longer in the script exactly once (then the list below is out of
date, and the mutant says nothing about the tests). PREFIX runs only the mutants whose name starts with it.
Exit code 0 only when every mutant was caught.
"""
import concurrent.futures
import os
import queue
import shutil
import subprocess
import sys
import tempfile

SKILL = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
J, G, L, S = "scene_job.py", "film.py", "lint_prompt.py", "scenefile.py"
FIELDS = '"scenes": pick("scenes", ("id", "seconds", "beat", "lines", "cuts", "references"))}'
PLATES = 'fields = {"locations": pick("locations", ("id", "plate", "light", "plate_matches_light", "light_exception")), "no_plates_reason": data.get("no_plates_reason")}'
CASTING = 'fields = {"characters": pick("characters", ("id", "photos", "rights", "bible", "identifying_details"))}'
R, A = "review_clip.py", "assemble.py"
I = 'image_job.py'
T = 'motion.py'
V = 'voice_reference.py'
CINE_CASE = {
    'X01':'TranscriptReviewTest.test_digit_letter_boundaries_and_word_clock',
    'X02':'EditTest.test_clip_gain_and_pickup', 'X03':'EditTest.test_clip_gain_and_pickup',
    'X04':'MotionTest.test_export', 'X05':'ReviewTest.test_single_frame_black_dropout',
    'X06':'JobTest.test_blocking_reference_is_local_ordered_and_bound',
    'X07':'MotionTest.test_pin_retry_only_after_known_refusal',
    'X08':'JobTest.test_blocking_reference_is_local_ordered_and_bound',
    'X09':'TranscriptReviewTest.test_first_segment_centisecond_preroll_rounding',
}
# Match the failure message printed by the intended assertion, not a harness error or
# another assertion in the same multi-step test. These are human-readable diagnostics.
CINE_ASSERT = dict(X01="word clock and content: ['Use', '12mm'] at [0.5, 0.2]",
    X02='decoded clip gain ratio must be one quarter', X03='the retained pickup must land at the story turn',
    X04='export must use the saved version number', X05='the one-frame dropout must be located exactly',
    X06='the guide must be the third uploaded reference', X07='a known refusal must release the save claim',
    X08='whole-film guide upload must refuse', X09='honor the independently rounded preroll')
M = [
 ('X01 ignore backwards word clock', R, "all(a['t'] <= b['t'] for a,b in zip(s['words'],s['words'][1:]))",'True'),
 ('X02 discard clip gain', A,"volume={seg.get('gain',1)}",'volume=1'),
 ('X03 skip source pickup', A,"offset = music.get('source_in',0)",'offset = 0'),
 ('X04 send working revision as version', T,"'--version',str(version)","'--version',str(result['revision'])"),
 ('X05 miss one-frame dropout', R, 'blackframe=amount=98:threshold=32','fps=4,blackframe=amount=98:threshold=32'),
 ('X06 omit guide from scene', G,'out.append((ref,self.blocking_file(ident)))','pass'),
 ('X07 leave known refusal locked',T,"dict(rec.pop('pin_started'),code=reply['code'])","dict(rec['pin_started'],code=reply['code'])"),
 ('X08 allow whole-film guide upload',J,"if scene is None and any(ref.startswith('blocking:')","if False and any(ref.startswith('blocking:')"),
 ('X09 discard rounded preroll',R,'round(start-t,2) <= .31','round(start-t,2) <= .30'),
 # ---- voice references: local media, approval and the actual scene command ----
 ('V01 allow short reference', V, '2 <= duration <= 30','0 <= duration <= 30'),
 ('V02 allow long reference', V, '2 <= duration <= 30','2 <= duration <= 60'),
 ('V03 allow video tracks', V, " or 'video' in streams", ''),
 ('V04 allow oversized reference', V, 'if size > MAX_BYTES:', 'if False:'),
 ('V05 allow misleading extension', V, "if path.suffix.lower() not in ('.wav', '.mp3'):", 'if False:'),
 ('V06 allow a short cut', V, '2 <= end-start <= 30','1 <= end-start <= 30'),
 ('V07 allow a long cut', V, '2 <= end-start <= 30','2 <= end-start <= 60'),
 ('V08 allow negative start', V, 'start < 0 or end > duration','end > duration'),
 ('V09 accept a truncated stretch', V, 'start < 0 or end > duration','start < 0'),
 ('V10 keep cuts without words', V, 'target.unlink(); raise','raise'),
 ('V11 wrong sample rate', V, 'wav.setparams((1,2,44100','wav.setparams((1,2,22050'),
 ('V12 omit voice from sheets fields', G, "entry['voice'] = char['voice']", 'pass'),
 ('V13 omit voice bytes from sheets approval', G, '                    files.append(name)', '                    pass'),
 ('V14 allow four voices', J, 'if len(found) > 3:', 'if len(found) > 4:'),
 ('V15 ignore total voice duration', J, 'if total > 30:', 'if False:'),
 ('V16 omit voice upload hash', J, "if (label, path) in audio or label.startswith('blocking:') else []", "if label.startswith('blocking:') else []"),
 ('V17 reverse audio order', J, 'for ident, path in voice_files(movie, scene):', 'for ident, path in reversed(voice_files(movie, scene)):'),
 ('V18 omit voice URL from approval', J, 'list(r) for r in references', "([r.digest, r.character] if isinstance(r, AudioRef) else list(r)) for r in references"),
 ('V19 omit voice bytes from approval', J, 'list(r) for r in references', "([r.url, r.character] if isinstance(r, AudioRef) else list(r)) for r in references"),
 ('V20 accept missing voice tags', J, 'if needed - named:', 'if False:'),
 ('V21 accept unbound voice tags', J, 'if named - needed:', 'if False:'),
 ('V22 ignore voice capability', J, "if '--reference-audio' not in handle.read():", 'if False:'),
 ('V23 ignore malformed audio tags', L, r"r'@\s*audio\s*\d\w*'", r"r'@\s*audio[1-3]+'"),
 ('V26 misdiagnose malformed tags as gaps', L, "r'@Audio[1-3]'", r"r'@Audio\w+'"),
 ('V24 allow gaps in audio tags', L, 'elif audio and set(audio) !=', 'elif False and set(audio) !='),
 ('V25 send duplicate audio URL', J, 'if url in audio_urls:', 'if False:'),
 # ---- independent review: preserve old approvals, require usable inputs and evidence ----
 ('V27 cover absent voice as null', G, "            if 'voice' in char:", "            entry['voice'] = char.get('voice')\n            if 'voice' in char:"),
 ('V28 attach audio to a finish', J, 'settings["resolution"], "--duration", str(int(scene["seconds"]))]', 'settings["resolution"], "--duration", str(int(scene["seconds"]))] + [x for r in refs if isinstance(r, AudioRef) for x in ("--reference-audio", r.url)]'),
 ('V29 drop audio only at submit', J, '*options, *prompt], timeout=240', '*[x for i,x in enumerate(options) if x != "--reference-audio" and options[i-1] != "--reference-audio"], *prompt], timeout=240'),
 ('V30 skip submit capability check', J, "if '--reference-audio' in options:", 'if False:'),
 ('V31 overwrite the first cut', V, "target.open('xb')", "target.open('wb')"),
 ('V32 delete cut if transcriber unavailable', V, 'except Unavailable:', 'except Unavailable:\n        target.unlink(); raise'),
 ('V33 accept a wordless cut', V, 'if not review_clip.spoken_tokens(text):', 'if False:'),
 ('V34 trust an edited upload URL', J, '        style_address(url)', '        pass'),
 ('V35 accept a missing source', V, " or not isinstance(voice.get('from'), str) or not voice['from'].strip()", ''),
 ('V36 accept 1.9 seconds', V, '2 <= duration <= 30', '1.9 <= duration <= 30'),
 ('V37 measure 15 MiB instead of MB', V, 'MAX_BYTES = 15_000_000', 'MAX_BYTES = 15 * 1024 * 1024'),
 ('V38 exclude exactly 30 seconds', J, 'if total > 30:', 'if total >= 30:'),
 ('V39 accept the wrong audio suffix', J, 'if audio and not all(s.lower().endswith', 'if False and not all(s.lower().endswith'),
 ("M29 lose exclusive send lock", T, "locks.enter_context(exclusive(edit.record('.motion.lock')))", 'pass'),
 ("M30 consume final output name for the download", T, ' or path == edit.output:', ':'),
 ("M31 retry an archived unknown create", T, "and r['outcome'] == 'unknown' for r in history[:-1]", "and False for r in history[:-1]"),
 ("M32 restart a fade at a cut", T, 'v=value(lo),e=', 'v=v0,e='),
 ("M01 forget the upload hash", T, "str(path), '--sha256', digest", "str(path)"),
 ("M02 reuse stale uploads", T, "if entry.get('sha256') != digest:", "if not entry:"),
 ("M03 skip a card upload", T, "[row['source'] for row in self.rows]", "[r['source'] for r in self.rows if r['source'].endswith('.mp4')]"),
 ("M04 audible Motion clips", T, 'volume=0)', 'volume=1)'),
 ("M05 lose source trim", T, "startAt=seg['in']", 'startAt=0'),
 ("M06 lose overlay centre", T, "x=item['x']+iw/2", "x=item['x']"),
 ("M07 repeat caption arrival after cut", T, 'if frame(a) >= first:', 'if True:'),
 ("M08 drop fade out", T, "b-item.get('fade_out',0)", 'b'),
 ("M09 create a duplicate current project", T, "and old['sha256'] == digest", 'and False'),
 ("M10 retry unknown create silently", T, "== 'unknown' and not again", "== 'never' and not again"),
 ("M11 lose project history", T, 'history=history)', 'history=[])'),
 ("M12 ignore warning lint severity", T, 'clean = not errors and not blocking', 'clean = not errors'),
 ("M13 ignore drawing errors", T, 'clean = not errors and', 'clean ='),
 ("M14 skip clean sheet gate", T, "checked.get('clean') is not True or ", ''),
 ("M15 accept stale local check", T, "checked.get('revision') != rec['revision']", 'False'),
 ("M16 accept three approval words", T, 'len(words) < 4', 'len(words) < 3'),
 ("M17 allow duplicate charge", T, 'if closed and not args.another:', 'if False:'),
 ("M18 reuse approval words", T, "if any(' '.join(x['by'].split()).casefold()", "if False and any(' '.join(x['by'].split()).casefold()"),
 ("M19 skip live revision check", T, "require_created_revision(result['revision'], rec)", 'pass'),
 ("M20 treat every export failure as not sent", T, "reply.get('code') in jobs.NOT_SENT:\n        row.update", "True:\n        row.update"),
 ("M21 export without supported command", T, "args.command == 'export' and 'video motion export krea'", "False and 'video motion export krea'"),
 ("M22 remove explicit charge confirmation", T, "args.size,'--confirm-charge'", 'args.size'),
 ("M23 omit the collected balance difference", T, "row['before']-row['after']", "row['after']-row['before']"),
 ("M24 accept wrong picture length", T, 'abs(seconds-edit.length) > 2/', 'abs(seconds-edit.length) > 200/'),
 ("M25 accept oversized downloads", T, 'if total > limit:', 'if False:'),
 ("M26 ignore missing MP4 signature", T, "if f.read(12)[4:8] != b'ftyp':", 'if False:'),
 ("M27 ignore missing review hash", T, 'if required: raise Stop(', 'if False: raise Stop('),
 ("M28 skip the final take gate", T, '    assemble.verify_takes(edit, False)', '    pass'),
 ('M33 trust a hand-edited document', T, ' or assemble.load(path) != document(edit)', ''),
 ('M34 ignore final lint warnings', T, 'if blocking:', 'if False:'),
 ('M35 duplicate arrivals at a cut', T, 'if frame(a) >= last or', 'if frame(a) > last or'),
 ('M36 duplicate departures at a cut', T, 'or frame(b) <= first or', 'or frame(b) < first or'),
 ('M37 ignore existing measures', T, " or path.with_suffix('.measures.json').exists()", ''),
 ('M38 collect another job', T, "if data['id'] != row['id']:", 'if False:'),
 ('M39 collect another project', T, " or row['project'] != rec['project']", ''),
 ('M40 accept lint for another project', T, "data['project'] != project or ", ''),
 ('M41 accept HTTP upload addresses', T, "else:\n            result[name] = style_address(entry['url'])", "else:\n            result[name] = style_address(entry['url'].replace('http://', 'https://', 1))"),
 ('M42 allow ffmpeg to replace a file', T, "'error','-n',*assemble.DEMUX", "'error','-y',*assemble.DEMUX"),
 ('M43 lose known-not-sent create handling', T, "reply.get('code') in jobs.NOT_SENT:\n        if old:", 'False:\n        if old:'),
 ('M44 create before claiming', T, 'save(store, record)  # Durable', 'pass  # Durable'),
 ('M45 export before claiming', T, 'save(store,rec)  # Under', 'pass  # Under'),
 ('M46 accept an audio-only export', T, "if not assemble.stream(assemble.probe(part),'video'):", 'if False:'),
 ('M47 re-encode the exported picture', T, "*audio,'-c','copy','-movflags'", "*audio,'-c','copy','-c:v','libx264','-crf','30','-movflags'"),
 ('M48 follow insecure redirects', T, 'build_opener(SecureRedirect())', 'build_opener()'),
 ('M49 accept remote edits during check', T, 'require_created_revision(revision, rec)\n    n = 1', 'pass\n    n = 1'),
 ('M50 ignore film frame grid', T, 'round(round(t, 9)*fps)', 't*fps'),
 ('M51 allow overlapping fades', T, 'if up + down > span + 1e-9:', 'if False:'),
 ('M52 leave excess audio on picture', T, 'if edit.length <= seconds or not assemble.has_sound(edit):', 'if True:'),
 ('M53 reuse archived approvals', T, "[rec, *rec.get('history', [])]", '[rec]'),
 ('M55 delay caption arrival by its in point', T, "'duration':0.28,'start':0", "'duration':0.28,'start':local(a)"),
 ('M56 accept any craft warning', T, "issue.get('kind') == 'craft:reading-time'", "str(issue.get('kind')).startswith('craft:')"),
 ('M57 accept reading-time errors', T, "and issue['severity'] == 'warn'", "and issue['severity'] in ('warn', 'error')"),
 ('M58 accept advice without asking', T, 'if advice and not accepted:', 'if False:'),
 ('M59 let timing approval waive a blocker', T, 'if blocking:', 'if blocking and not args.accept_caption_timing:'),
 ('M60 ignore last-read timing advice', T, 'require_timing_acceptance(live_advice, args.accept_caption_timing, by)', 'pass'),
 ('M61 record stale advice', T, "row['accepted_caption_timing'] = live_advice", "row['accepted_caption_timing'] = recorded_advice"),
 ('M62 record live advice in place of checked advice', T, "row['recorded_caption_timing'] = recorded_advice", "row['recorded_caption_timing'] = live_advice"),
 ('M63 accept alternate warning spelling', T, "and issue['severity'] == 'warn'", "and issue['severity'] in ('warn', 'warning')"),
 ('M64 suggest acceptance on blocked checks', T, 'if clean and advice:', 'if advice:'),
 ('M65 accept generic approval words', T, "if advice and not re.search(r'\\bcaption\\b', by, re.I):", 'if False:'),
 ('M66 drop provider text limit', T, 'for c in value)[:240]', 'for c in value)'),
 ('M67 accept malformed recorded advice', T, 'if not isinstance(recorded_advice, list):', 'if False:'),
 ('M54 trust overwritten legacy revision', T, "rec.get('created_revision', 0)", "rec.get('created_revision', rec['revision'])"),
 ("I01 skip image gates", I, 'if blocked:', 'if False:'),
 ("I02 ignore missing identifying detail", I, 'if detail.strip() and detail not in body:', 'if False:'),
 ("I03 accept overlong prompt", I, 'if len(raw) > 16000:', 'if False:'),
 ("I04 allow a populated plate", I, "elif not re.search(r'\\bno people\\b', body, re.I):", 'elif False:'),
 ("I05 substitute the same seed", I, '1000 + number if seed is None', '1001 if seed is None'),
 ("I06 accept an out of range seed", I, 'not 0 <= seed <= 2147483647', 'False'),
 ("I07 omit upload digest", I, ", '--sha256', digest]", ']'),
 ("I08 forget style strength", I, "'--strength', str(style['strength'])", "'--strength', '1'"),
 ("I09 leave former approval on requote", I, "(folder/'approval.json').unlink(missing_ok=True)", 'pass'),
 ("I10 ignore edited quote payload", I, " or fingerprint(q['request']) != q['fingerprint']", ''),
 ("I11 accept a different approved amount", I, " or approval.get('units') != q['units']", ''),
 ("I12 treat unknown send as not sent", I, "reply.get('code') in jobs.NOT_SENT", 'True'),
 ("I13 triple the spending cap", I, "cap = jobs.cap_of(q['units'])", "cap = jobs.cap_of(3*q['units'])"),
 ("I14 ignore unaffordable quote", I, " or q['affordable'] is not True", ''),
 ("I15 permit cleartext image download", I, "urllib.parse.urlsplit(url).scheme != 'https' or ", ''),
 ("I16 omit measured size warning", I, 'if size != subject.size:', 'if False:'),
 ("I17 allow rewritten style addresses", I, 'u.href === text && ', ''),
 ("I18 send without image command support", I, "if 'video image quote seedream-5.5 krea' not in", "if False and 'video image quote seedream-5.5 krea' not in"),
 ("I19 accept people without no", I, r"r'\bno people\b'", r"r'\bpeople\b'"),
 ("I20 lose the subject from the request", I, "'subject': f'{subject.kind}/{subject.id}', ", ''),
 ("I21 follow insecure redirect", I, '        require_https(newurl)', '        pass'),
 ("I22 ignore quote expiry", I, 'if not 0 <= age.total_seconds() <= jobs.QUOTE_MINUTES * 60:', 'if False:'),
 ("I23 trust cached style URL", I, "'url': style_address(known[digest]['url'])", "'url': known[digest]['url']"),
 ("I24 publish an unmeasurable image", I, 'if size is None or min(size) <= 0:', 'if False:'),
 ("I25 ignore approval take", I, 'check_approval_binding(approval, q, number)', "check_approval_binding({**approval, 'take': number}, q, number)"),
 ("I26 ignore approval quote time", I, 'check_approval_binding(approval, q, number)', "check_approval_binding({**approval, 'quote_at': q['at']}, q, number)"),
 ("I27 continue on a closed take", I, 'if jobs.closed(folder):', 'if False:'),
 ("I28 replace closed take on requote", I, 'latest and not jobs.closed(subject.take_folder(latest))', 'latest'),
 ("I29 overwrite a concurrent creator", I, 'os.link(part, target)', 'os.replace(part, target)'),
 ("I30 allow resolved path outside film", I, ' or not Path(path).resolve().is_relative_to(Path(movie.root).resolve())', ''),
 ("I31 remove film lock", I, "with exclusive(contained(subject.movie, 'runs/.image-job.lock')):", 'if True:'),
 ("I32 overwrite existing send claim", I, "claim.open('x',", "claim.open('w',"),
 ("A01 accept a source outside the film", A, 'if not p.is_relative_to(root):', 'if False:'),
 ("A02 allow output outside post", A, " or not self.output.is_relative_to(self.root/'post')", ''),
 ("A03 allow non-MP4 output", A, "self.output.suffix.lower() != '.mp4' or ", ''),
 ("A04 accept short segments", A, 'if b-a < 0.2-1e-9:', 'if False:'),
 ("A05 allow negative starts", A, 'if a < 0 or a >= b or', 'if a >= b or'),
 ("A06 allow backwards windows", A, ' or a >= b', ''),
 ("A07 allow an overrun", A, ' or b > length + 1e-9', ''),
 ("A08 allow off-frame overlays", A, 'if p+vid[size] > d[size]:', 'if False:'),
 ("A09 accept a fade longer than the overlay", A, ' > b-a+1e-9:', ' > 100:'),
 ("A10 allow multiline captions", A, ' or not text.isprintable()', ''),
 ("A11 allow blank captions", A, ' or not text.strip()', ''),
 ("A12 allow unknown fields", A, 'if missing or unknown:', 'if missing:'),
 ("A13 allow a movie for a card", A, "if info['format']['format_name'] not in", "if False and info['format']['format_name'] not in"),
 ("A14 allow rejected verdicts", A, "startswith(('reject','redo'))", "startswith('redo')"),
 ("A15 allow redo verdicts", A, "startswith(('reject','redo'))", "startswith('reject')"),
 ("A16 trust swapped take bytes", A, "elif data['sha256'] != clip_sha256(clip):", "elif False:"),
 ("A17 skip existing-output preflight", A, 'if path.exists() or measures.exists():', 'if False:'),
 ("A18 clobber fallback publish destination", A, "destination.open('xb')", "destination.open('wb')"),
 ("A19 drop draft suffix", A, "path.with_stem(path.stem+'_draft')", 'path'),
 ("A20 omit leading word margin", A, 'min(times)-0.3', 'min(times)'),
 ("A21 omit final segment margin", A, 'end+0.4', 'end'),
 ("A22 choose oldest usable take", A, 'reversed(film.takes(scene))', 'film.takes(scene)'),
 ("A23 ignore chosen loudness target", A, "edit.data['audio'].get('loudness',-14)", '-14'),
 ("A24 accept excessive encoded true peak", A, 'PEAK_LIMIT = -1.5', 'PEAK_LIMIT = 0.0'),
 ("A25 ignore absent caption font", A, "raise Stop('Set SEEDANCE_FONT to a readable sans-serif font file for the captions.')", "return Path('missing-font.ttf')"),
 ("A26 play extras from the start", A, "round(extra['at']*48000)", '0'),
 ("A27 ignore extra gain", A, "volume={extra['gain']}", 'volume=1'),
 ("A28 amplify nearly silent mixes", A, 'if target-measured > 20 and', 'if False and'),
 ("A29 allow unbounded frame dimensions", A, 'if not 16 <= value <= upper or value % 2:', 'if value % 2:'),
 ("A30 allow excessive frame rates", A, "number(d,'fps','edit') <= 120", "number(d,'fps','edit') <= 240"),
 ("A31 allow more than 500 segments", A, "len(d['video']) > 500", "len(d['video']) > 501"),
 ("A32 allow overlong films", A, 'if self.length > 3600:', 'if self.length > 3601:'),
 ("A33 allow overlapping music windows", A, 'if any(a[1] > b[0]', 'if False and any(a[1] > b[0]'),
 ("A34 extend overlay window", A, "lt(t,{b})'[over{i}]", "lt(t,{b+0.2})'[over{i}]"),
 ("A35 swallow hard-link publish collision", A, 'except FileExistsError:\n        raise', 'except FileExistsError:\n        return'),
 ("A36 substitute loudness for true peak", A, "'true_peak_db':finite('input_tp')", "'true_peak_db':finite('input_i')"),
 ("A37 omit measured gain correction", A, 'if gain is not None and math.isfinite(gain):', 'if False:'),
 ("A38 stop peak attenuation one pass early", A, 'if attenuations == 3:', 'if attenuations == 2:'),
 # ---- machine speech is evidence, never a completed review ----
 ("R01 reject exactly 80 percent", R, 'score >= 0.8', 'score > 0.8'),
 ("R02 reject exactly 50 percent", R, 'score >= 0.5', 'score > 0.5'),
 ("R03 lose missing-line flags", R, 'if status != "heard":', 'if status == "partly heard":'),
 ("R04 lose partial-line flags", R, 'if status != "heard":', 'if status == "not heard":'),
 ("R05 lose extra speech", R, 'if leftover:', 'if False:'),
 ("R06 ignore absent speech", R, 'if script and not segments:', 'if False:'),
 ("R07 ignore speech in a silent scene", R, 'if segments and not script:', 'if False:'),
 ("R08 accept late speech", R, 'abs(at - planned) > 0.75', 'abs(at - planned) > 1'),
 ("R09 flag the timing boundary", R, 'abs(at - planned) > 0.75', 'abs(at - planned) >= 0.75'),
 ("R10 ignore failed transcriber exit", R, 'if done.returncode:', 'if False:'),
 ("R11 hide missing output", R, 'return unavailable("empty-output")', 'return unavailable("invalid-output")'),
 ("R12 drop the unavailable reason", R, 'return unavailable(data["reason"])', 'return unavailable("failed")'),
 ("R13 transcribe despite opt-out", R, 'if disabled:', 'if False:'),
 ("R14 lose written beat timing", R, 'starts.setdefault(line, []).append(start)', 'starts.setdefault(line, []).append(block.start)'),
 # ---- the user's keeper choice and the picked draft ----
 ("K01 missing keeper accepted", G, 'out["brief"].append("Ask the user how to render keepers and record the choice in keeper.")', 'pass'),
 ("K02 invalid mode accepted", G, 'out["brief"].append("Set keeper.mode to finish-draft or new-take.")', 'pass'),
 ("K03 invalid resolution accepted", G, 'if keeper.get("resolution") not in sizes:', 'if False:'),
 ("K04 short answer accepted", G, 'len(asked) < 10', 'len(asked) < 9'),
 ("K05 keeper not bound to brief approval", G, '"keeper": data.get("keeper"),', ''),
 ("K06 every keeper priced at 720p", J, "settings = {'resolution': keeper.get('resolution')}", "settings = {'resolution': '720p'}"),
 ("K07 resolution override accepted", J, "resolution is not None and resolution != keeper.get('resolution')", 'False'),
 ("K08 finish without a source becomes a new take", J, "raise Stop('Use --from-take N to name the reviewed draft the user picked.')", 'return settings'),
 ("K09 source silently ignored in new-take mode", J, "or source is not None:", ':'),
 ("K10 finish a job that was not a draft", J, "or job.get('settings') != {'draft': True}", ''),
 ("K11 finish without a job id", J, "not gates.words_of(job.get('id')) or ", ''),
 ("K12 accept a status for another job", J, " or status.get('id') != job['id']", ''),
 ("K13 finish without completion", J, "status.get('status') != 'completed' or ", ''),
 ("K14 finish without review", J, "if ', reviewed:' not in gates.take_state(folder):", 'if False:'),
 ("K15 ignore seven-day expiry", J, 'age < datetime.timedelta(days=7)', 'age < datetime.timedelta(days=70000)'),
 ("K16 trust mismatched draft settings", J, "quote.get('settings') != job['settings'] or ", ''),
 ("K17 ignore the sent job's length", J, "job.get('seconds') != scene['seconds'] or\n            quote.get('fingerprint') != fingerprint(body, refs, job['settings'], job['seconds'])", "quote.get('fingerprint') != fingerprint(body, refs, job['settings'], scene['seconds'])"),
 ("K18 skip the draft fingerprint", J, "quote.get('fingerprint') != fingerprint(body, refs, job['settings'], job['seconds'])", 'False'),
 ("K19 silently quote a draft instead of a finish", J, 'if args.draft and args.from_take is not None:', 'if False:'),
 ("K20 send a quote after the keeper choice changed", J, "if not isinstance(keeper, dict) or resolution != keeper.get('resolution'):", 'if False:'),
 ("K21 quote omits unsupported finish explanation", J, 'if "finish" in settings and answer.get("code") == "KREA_BAD_REQUEST":', 'if False:'),
 ("K22 send omits unsupported finish explanation", J, 'if "finish" in quote["settings"] and answer.get("code") == "KREA_BAD_REQUEST":', 'if False:'),
 ("K23 changed source job still sent", J, "if source['job_id'] != draft['job_id']:", "if source['job_id'].lower() != draft['job_id'].lower():"),
 ("K24 stale file does not prompt a fresh draft", J, "if args.from_take is not None:", 'if False:'),
 ("K25 accept a future draft", J, 'datetime.timedelta() <= age <', 'age <'),
 ("K26 allow an eighth day", J, 'age < datetime.timedelta(days=7)', 'age < datetime.timedelta(days=8)'),
 ("K27 fold manifest resolution case", G, 'if keeper.get("resolution") not in sizes:', 'if str(keeper.get("resolution")).lower() not in sizes:'),
 ("K28 fold quote resolution case", J, "or resolution != keeper.get('resolution'):", "or str(resolution).lower() != keeper.get('resolution'):"),
 ("K29 ignore extra draft keys", J, "keys == {'draft'}", "'draft' in keys"),
 ("K30 allow draft in finish shape", J, "keys == {'finish', 'resolution'}", "keys - {'draft'} == {'finish', 'resolution'}"),
 ("K31 omit source identity comparison", J, "if source['job_id'] != draft['job_id']:", "if False:"),
 ("R15 accept multiple output lines", R, 'if len(lines) != 1:', 'if False:'),
 ("R16 accept negative times", R, '0 <= value <= sys.float_info.max', 'value <= sys.float_info.max'),
 ("R17 accept reversed segment", R, 'and s["start"] <= s["end"]', ''),
 ("R18 accept non-list words", R, 'and isinstance(s.get("words"), list)', ''),
 ("R19 accept malformed word records", R, 'isinstance(w, dict) and time(w.get("t")) and text(w.get("text"))', 'True'),
 ("R20 accept unprintable text", R, 'and value.isprintable()', ''),
 ("R21 lose deeply nested output fallback", R, 'except (ValueError, RecursionError):', 'except ValueError:'),
 ("K32 plain keeper ignores its mode", J, " and keeper.get('mode') == 'new-take'", ''),
 ("K33 finish ignores its mode", J, " and keeper.get('mode') == 'finish-draft'", ''),
 ("K34 picked draft accepts integer one", J, " or job['settings']['draft'] is not True", ''),
 ("K35 boolean accepted as a take number", J, "type(source['from_take']) is int", "isinstance(source['from_take'], int)"),
 ("R22 allow scattered matches in a three-times span", R, '<= 2 * len(line)', '<= 3 * len(line)'),
 ("R23 never join adjacent segments", R, 'if i + 1 < len(segments) and', 'if False and'),
 ("R24 join at the pause boundary", R, "< segment['end'] + 1.5", "<= segment['end'] + 1.5"),
 ("R25 give short lines first choice", R, 'key=lambda n: -len(lines[n])', 'key=lambda n: n'),
 ("R26 ignore hyphenated compound numbers", R, 'compound(*parts) if len(parts) == 2 else None', 'None'),
 ("R27 ignore two-word compound numbers", R, 'number = compound(word, clean[i])', 'number = None'),
 ("R28 accept words that disagree with segment text", R, "and spoken_tokens(' '.join(w['text'] for w in s['words'])) == spoken_tokens(s['text'])", ''),
 ("J22 allow arbitrary resolution in clip names", J, " and settings['resolution'] in ('480p', '720p', '1080p', '4k')", ''),
 ("J23 allow an approval from another take number", J, "approval['take'] != quote.get('take') or ", ''),
 ("J24 allow an approval with another quote time", J, " or approval.get('quote_at') != quote['at']", ''),
 ("J25 ignore actual take folder when checking approval", J, " or approval['take'] != take", ''),
 ("J26 allow integer-like approval take", J, "type(approval.get('take')) is not int", "not isinstance(approval.get('take'), int)"),
 ("J27 ignore missing quote time on approval", J, '    quote_time(quote)\n', ''),
 ("J30 send a finish without the draft's length", J, 'settings["resolution"], "--duration", str(int(scene["seconds"]))]', 'settings["resolution"]]'),
 ("G44 claim to know what an old approval covered", G, 'this approval does not say that it did.', 'this approval did not cover it.'),
 # ---- the job driver ----
 ("J01 send without an approval", J, 'raise Stop("No approval is recorded for this take. Show the quote to the user, then `approve`.")', "pass"),
 ("J02 approval not bound to the quote", J, 'if approval.get("fingerprint") != quote["fingerprint"] or approval.get("units") != quote["units"]:', "if False:"),
 ("J03 a changed prompt is still sent", J, 'if quote.get("fingerprint") != fingerprint(body, refs, quote.get("settings", {}), scene["seconds"]):', "if False:"),
 ("J04 resend after job.json", J, 'raise Stop(f"Take {args.take} was already sent (job.json exists). Nothing was sent now.")', "pass"),
 ("J05 the claim is not exclusive", J, "os.O_CREAT | os.O_EXCL | os.O_WRONLY", "os.O_CREAT | os.O_WRONLY"),
 ("J06 quote before the prompts gate", J, 'raise Stop(f"No quote: {blocked}")', "pass"),
 ("J07 upload before the plates gate", J, 'raise Stop(f"Nothing uploaded: {blocked}")', "pass"),
 ("J08 send ignores the gates", J, 'raise Stop(f"Not sent: {blocked}")', "pass"),
 ("J09 a new quote keeps the old approval", J, "            os.remove(os.path.join(folder, stale))", "            pass"),
 ("J10 every failure counts as not sent", J, 'if answer.get("code") in NOT_SENT:', "if True:"),
 ("J11 cap ten times the quote", J, "return str(Decimal(str(units)).quantize(", "return str((Decimal(str(units)) * 10).quantize("),
 ("J12 a stale reference is accepted", J, "        if not entry:\n", "        if False:\n"),
 ("J13 the quote's age is not checked", J, ".total_seconds() > QUOTE_MINUTES * 60:", ".total_seconds() > 10 ** 12:"),
 ("J14 cap rounded to nearest", J, "rounding=ROUND_CEILING", 'rounding="ROUND_HALF_EVEN"'),
 ("J15 references left out of the fingerprint", J, "[list(r) for r in references]", "[]"),
 ("J16 no answer counts as not sent", J, 'NOT_SENT = {"KREA_LOGIN_REQUIRED"', 'NOT_SENT = {"", "KREA_LOGIN_REQUIRED"'),
 ("J17 approve on a sent take", J, 'raise Stop("This take was already sent, or a send of it was started. A new take needs a new quote.")', "pass"),
 ("J18 a clip address that is not https is fetched", J, 'if urllib.parse.urlparse(str(url)).scheme != "https":', "if False:"),
 ("J19 an unaffordable quote is accepted", J, ' or quote.get("affordable") is not True:', ":"),
 ("J20 the next take is sent before the review", J, "        if pending:\n", "        if False:\n"),
 ("J21 a quote lands on a sent take", J, "next((n for n, folder in takes if not closed(folder)), None)",
  'next((n for n, folder in takes if not os.path.isfile(os.path.join(folder, "submit_started.json"))), None)'),
 # ---- the gates ----
 ("G01 a gate passes without approval", G, "out.append((gate, not found[gate] and bool(film.approval(gate)), found[gate], film.approval(gate)))",
  "out.append((gate, not found[gate], found[gate], film.approval(gate)))"),
 ("G02 identifying details not checked", G, "if str(detail).strip() and str(detail) not in line:", "if False:"),
 ("G03 linter errors do not block", G, '            if level == "ERROR":\n                out["prompts"].append(f"{sid}: {code}: {message}")', "            pass"),
 ("G04 a plate lit differently does not block", G,
  'if loc.get("light") in STYLES and loc.get("plate_matches_light") is not True and len(str(loc.get("light_exception", "")).strip()) < 10:', "if False:"),
 ("G05 sheet ratio not checked", G, "elif size[0] / size[1] > MAX_SHEET_RATIO:", "elif False:"),
 ("G06 length mismatch does not block", G, 'if length is not None and length != s.get("seconds"):', "if False:"),
 ("G07 a blank review counts", G, "    if blank:\n", "    if False:\n"),
 ("G08 a cut-down review counts", G, "if len(answers) < REVIEW_ANSWERS or len(verdicts) != 1:", "if not answers or not verdicts:"),
 ("G09 reference order not checked", G, 'elif "location reference" not in line.lower():', "elif False:"),
 ("G10 files outside the film accepted", G, "return full if inside else None", "return full"),
 ("G11 plate ratio not checked", G, "elif abs(size[0] / size[1] - 16 / 9) > 0.03:", "elif False:"),
 ("G12 a missing bible does not block", G, 'if not film.exists(c.get("bible")):', "if False:"),
 ("G13 any lighting style accepted", G, '        if loc.get("light") not in STYLES:\n            out["creative"]', '        if False:\n            out["creative"]'),
 ("G14 a film without plates needs no reason", G, 'if not listed("locations") and len(str(data.get("no_plates_reason", "")).strip()) < 10:', "if False:"),
 ("G15 changed files keep their approval", G, "recorded is not None and recorded != files_fingerprint(film, gate):", "False:"),
 ("G16 bad ids accepted", G, "        if not IDENT.match(str(sid)):\n", "        if False:\n"),
 ("G17 approve out of order", G, "        if not passed_before[gate]:\n", "        if False:\n"),
 ("G18 the same photo counts twice", G, 'photos = {film.file(p) for p in strings(c.get("photos")) if film.exists(p)}', 'photos = [p for p in strings(c.get("photos")) if film.exists(p)]'),
 ("G19 an approval typed by hand counts", G, '        return ""\n\n    def approved_files',
  '        return words_of(value.get("by")) if isinstance(value, dict) else words_of(value)\n\n    def approved_files'),
 ("G20 approve while an earlier approval is stale", G, "passed_before = {gate: passed for gate, passed, _, _ in gate_report(film)}",
  "passed_before = {gate: not found[gate] and bool(film.approval(gate)) for gate in GATES}"),
 ("G21 approve ignores the gate's own problems", G, "    if found[args.gate]:\n", "    if False:\n"),
 ("G22 a scene filter narrows the creative gate", G, '    for s in listed("scenes"):\n        sid = s.get("id", "?")\n        seconds = s.get("seconds")',
  '    for s in scenes:\n        sid = s.get("id", "?")\n        seconds = s.get("seconds")'),
 ("G23 a one-letter slot passes", S, 'SLOT = re.compile(r"<[^<>\\n]+>")', 'SLOT = re.compile(r"<[^<>\\n]{2,}>")'),
 ("G24 references that are not a list pass", G, 'if not isinstance(s.get("references"), list) or not all(isinstance(ref, str) for ref in s["references"]):', "if False:"),
 ("G25 the creative file is not covered by its approval", G, 'fields, files = creative_fields(film), [data.get("creative")]', "fields, files = creative_fields(film), []"),
 ("G27 whose sheet is whose is not covered", G, 'fields = {"characters": pick("characters", ("id", "sheet", "sheet_padded"))}', "fields = {}"),
 ("G28 the plate decisions are not covered", G, PLATES, "fields = {}"),
 ("G29 the casting decisions are not covered", G, CASTING, "fields = {}"),
 ("G30 which prompt and look belong to which scene is not covered", G, 'fields = {"look": data.get("look"), "scenes": pick("scenes", ("id", "prompt", "look", "references"))}', "fields = {}"),
 ("G31 the title is not covered", G, '"title": data.get("title"), ', ''),
 ("G32 a quote with no speaker is left out", S, "            out.append((speaker, line))", "            if speaker:\n                out.append((speaker, line))"),
 ("G33 a second speaker on a row is ignored", S, "            if label:\n                speaker = speaker_name(label.group(1))", "            if label and not speaker:\n                speaker = speaker_name(label.group(1))"),
 ("G34 an approval with no words is recorded", G, '    if len(args.by.strip()) < 10:\n', "    if False:\n"),
 ("G35 an id used twice passes", G, "        elif len(set(ids)) != len(ids):", "        elif False:"),
 ("G36 a missing or bad id passes", G, "        if any(not isinstance(i, str) or not IDENT.match(i) for i in ids):", "        if False:"),
 ("G37 a note in the script's speaker breaks the match", G, 'scenefile.speaker_name(words_of(item.get("speaker")))', 'words_of(item.get("speaker")).casefold()'),
 ("G38 a flipped plate flag is not covered", G, PLATES, PLATES.replace('"plate_matches_light", ', "")),
 ("G39 an exception note is not covered", G, PLATES, PLATES.replace(', "light_exception"', "")),
 ("G40 the reason to work without plates is not covered", G, PLATES, PLATES.replace('"no_plates_reason": data.get("no_plates_reason")', '"x": 0')),
 ("G41 the identifying details are not covered", G, CASTING, CASTING.replace(', "identifying_details"', "")),
 ("G42 the rights note is not covered", G, CASTING, CASTING.replace('"rights", ', "")),
 ("G43 a broken approvals entry crashes approve", G, '    if not isinstance(film.data.get("approvals"), dict):\n', "    if False:\n"),
 ("G26 a missing creative file passes", G, 'out["creative"].append("the creative file is missing")', "pass"),
 # ---- the creative gate ----
 ("C01 a missing idea passes", G, 'for key, least in (("idea", 20), ("style", 10), ("style_reason", 20)):', "for key, least in ():"),
 ("C02 a scene without a beat passes", G, 'if len(words_of(s.get("beat"))) < 10:', "if False:"),
 ("C03 a script that cannot fit passes", G, "if whole and words / seconds > MAX_WORDS_PER_SECOND:", "if False:"),
 ("C04 a claim in the script passes", G, r'if re.search(r"\[\s*claim\b", item["text"], re.I):', "if False:"),
 ("C05 the prompt may change the script", G, "if approved is None or scenefile.dialogue_script(text) != approved:", "if False:"),
 ("C06 the prompt may change the cut plan", G, "if planned is None or planned != scenefile.cut_times(text):", "if False:"),
 ("C07 changed decisions keep their approval", G, 'fields, files = creative_fields(film), [data.get("creative")]', 'fields, files = {}, [data.get("creative")]'),
 ("C08 a length of any size passes", G, "whole = type(seconds) is int and 4 <= seconds <= 30", "whole = type(seconds) is int"),
 ("C09 a length that is not a whole number passes", G, "whole = type(seconds) is int and 4 <= seconds <= 30", "whole = isinstance(seconds, (int, float)) and 4 <= seconds <= 30"),
 ("C10 a character without a role passes", G, 'if not words_of(c.get("role")):', "if False:"),
 ("C11 a character without a name passes", G, 'if not words_of(c.get("name")):', "if False:"),
 ("C12 quote marks in the script pass", G, r'''if re.search(r'["“”„«»‘’{}]', item["text"]) or re.search(r"(?<!\w)'[^'\n]+'(?!\w)", item["text"]):''', "if False:"),
 ("C13 straight single quotes in the script pass", G, r'''if re.search(r'["“”„«»‘’{}]', item["text"]) or re.search(r"(?<!\w)'[^'\n]+'(?!\w)", item["text"]):''',
  r'''if re.search(r'["“”„«»‘’{}]', item["text"]):'''),
 ("C14 a line without a speaker passes", G, 'words_of(item.get("speaker")) and words_of(item.get("text")) for item in lines', 'words_of(item.get("text")) for item in lines'),
 ("C15 a line without a text passes", G, 'words_of(item.get("speaker")) and words_of(item.get("text")) for item in lines', 'words_of(item.get("speaker")) for item in lines'),
 ("C16 cut times of any type pass", G, "if not isinstance(cuts, list) or not all(type(c) in (int, float) for c in cuts):", "if not isinstance(cuts, list):"),
 ("C17 cut times outside the scene pass", G, "elif whole and (cuts != sorted(set(cuts)) or any(not 0 < c < seconds for c in cuts)):", "elif False:"),
 ("C18 a line given to another speaker passes", G, "scenefile.dialogue_script(text) != approved",
  "[line for _, line in scenefile.dialogue_script(text)] != [line for _, line in approved]"),
 ("C19 values that are not text pass as text", G, 'return value.strip() if isinstance(value, str) else ""', 'return str(value).strip() if value is not None else ""'),
 ("C20 a missing description passes", G, 'if len(words_of(loc.get("description"))) < 10:', "if False:"),
 # ---- what the creative approval covers ----
 ("F01 lines not covered", G, FIELDS, FIELDS.replace('"lines", ', "")),
 ("F02 cuts not covered", G, FIELDS, FIELDS.replace('"cuts", ', "")),
 ("F03 references not covered", G, FIELDS, FIELDS.replace(', "references"', "")),
 ("F04 seconds not covered", G, FIELDS, FIELDS.replace('"seconds", ', "")),
 ("F05 beat not covered", G, FIELDS, FIELDS.replace('"beat", ', "")),
 ("F06 light not covered", G, '"locations": pick("locations", ("id", "description", "light")),', '"locations": pick("locations", ("id", "description")),'),
 ("F07 description not covered", G, '"locations": pick("locations", ("id", "description", "light")),', '"locations": pick("locations", ("id", "light")),'),
 ("F08 role not covered", G, '"characters": pick("characters", ("id", "name", "role")),', '"characters": pick("characters", ("id", "name")),'),
 ("F09 name not covered", G, '"characters": pick("characters", ("id", "name", "role")),', '"characters": pick("characters", ("id", "role")),'),
 ("F10 idea not covered", G, 'return {"idea": data.get("idea"), "style"', 'return {"style"'),
 ("F11 style not covered", G, '"style": data.get("style"), "style_reason"', '"style_reason"'),
 ("F12 style reason not covered", G, '"style": data.get("style"), "style_reason": data.get("style_reason"),', '"style": data.get("style"),'),
 # ---- the scene linter ----
 ("L01 a quoted fragment is allowed", L, "            if quote not in spoken:", "            if False:"),
 ("L02 a different look is allowed", L, "if look is not None and _squash(look_block.text) != _squash(look):", "if False:"),
 ("L03 an open claim is allowed", L, r'if re.search(r"\[\s*claim\b", lower):', "if False:"),
 ("L04 a gap in the timeline is allowed", L, "if timed[0].start != 0 or not joined:", "if False:"),
 ("L05 an unfilled slot is allowed", L, "    if scenefile.SLOT.search(body):", "    if False:"),
 ("L06 a repeated block is allowed", L, "        if names.count(name) > 1:", "        if False:"),
 ("L07 hidden characters are allowed", L, "    if HIDDEN.search(body):", "    if False:"),
 ("L08 an undeclared reference is allowed", L, "        if number not in declared:", "        if False:"),
 ("L09 references out of order are allowed", L, "if declared and declared != list(range(1, len(declared) + 1)):", "if False:"),
 ("L10 a dialogue line nobody speaks is allowed", L, "        if count == 0:", "        if False:"),
]


# Run the directly relevant Motion regression first. If it passes, the whole suite
# still gets a turn before the mutation is called a survivor.
MOTION_FIRST = {f'M{number:02}': 'MotionTest.test_'+case for case, numbers in {
    'upload': (1, 2, 3), 'build': (4, 5, 6, 7, 8), 'create': (9, 11, 44),
    'unknown_create': (10,), 'check': (12, 13), 'export_gates': (14, 15, 16, 27, 28),
    'export': (17, 18, 19, 22), 'unknown_export': (20,), 'old_gateway_export': (21,),
    'collect': (23, 47), 'collect_refusals': (24, 25, 26, 46), 'overlapping_exports': (29, 45),
    'whole_film': (30,), 'unknown_archived_create': (31,), 'fades_straddling_cut': (32,),
    'hand_edited_doc': (33,), 'last_lint_warning': (34,), 'cut_boundaries': (35, 36),
    'measures_already_exists': (37,), 'collect_wrong_job': (38,), 'collect_wrong_project': (39,),
    'lint_wrong_project': (40,), 'upload_address': (41,), 'mux_no_overwrite': (42,),
    'refused_create_retries': (43,), 'insecure_redirect': (48,), 'created_revision': (49,),
    'timeline_frames': (50,), 'overlapping_fades': (51,), 'sound_within_picture': (52,),
    'approval_words': (53,), 'legacy_revision_zero_only': (54,), 'caption_arrivals': (55,),
    'export_caption_option_blocks': (56, 57, 59, 63), 'export_recorded_caption_advice': (58, 62),
    'check_mixed_caption_issues': (64,), 'caption_approval_words': (65,),
    'check_caption_advice': (66,), 'caption_advice_bad_record': (67,),
    'export_live_caption_refusal': (60,), 'export_changed_caption_advice': (61,),
}.items() for number in numbers}


def run_tests(copy: str, *cases: str, suite='test_scene_pipeline.py', expected_assert=None) -> tuple[bool, str]:
    """(all passed, the first failing test) for one suite in a disposable copy."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run([sys.executable, os.path.join(copy, "scripts", suite), "-f", *cases],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    failed = [line.split(" ")[1] for line in done.stderr.splitlines() if line.startswith(("FAIL:", "ERROR:"))]
    first = failed[0] if failed else ''
    if expected_assert and done.returncode:
        method = cases[0].split('.')[-1]
        if (failed != [method] or f'FAIL: {method} (' not in done.stderr or
                expected_assert not in done.stderr.partition('\nAssertionError:')[2]):
            return False, 'unexpected failure (wrong test, crash or different assertion)'
        return False, method
    if cases and suite == 'test_motion.py' and first:
        reason = next((line for line in done.stderr.splitlines() if line.startswith('AssertionError:')), '')
        if reason: first += ' ('+reason[:160]+')'
    return done.returncode == 0, first


def main() -> int:
    args = sys.argv[1:]
    workers = min(6, os.cpu_count() or 2)
    if "--workers" in args:
        at = args.index("--workers")
        workers = int(args[at + 1])
        del args[at:at + 2]
    prefix = args[0] if args else ""
    chosen = [m for m in M if m[0].startswith(prefix)]
    if not chosen:
        print(f"No mutant's name starts with {prefix!r}.")
        return 1
    base = tempfile.mkdtemp(prefix="skill-mutants-")
    copies: queue.Queue = queue.Queue()
    try:
        for index in range(max(1, min(workers, len(chosen)))):
            copy = os.path.join(base, str(index))
            shutil.copytree(SKILL, copy, ignore=shutil.ignore_patterns("__pycache__", ".git"))
            copies.put(copy)
        first = copies.get()
        def suite(name, file):
            if name.startswith('V'):
                return 'test_voice_reference.py'
            return {A: 'test_assemble.py', I: 'test_image_job.py', T: 'test_motion.py'}.get(file, 'test_scene_pipeline.py')

        for tests, cases in sorted({(suite(name,file), (CINE_CASE[name[:3]],) if name[:3] in CINE_CASE else ()) for name,file,_,_ in chosen}):
            passed, failing = run_tests(first, *cases, suite=tests)
            if not passed:
                print(f"The tests fail before any change ({failing}); nothing to learn from mutants.")
                return 1
        copies.put(first)

        def one(mutant) -> tuple[str, str]:
            name, file, find, replace = mutant
            copy = copies.get()
            path = os.path.join(copy, "scripts", file)
            try:
                with open(path, encoding="utf-8") as handle:
                    original = handle.read()
                if original.count(find) != 1:
                    return name, f"SETUP ERROR ({original.count(find)} matches)"
                try:
                    with open(path, "w", encoding="utf-8", newline="\n") as handle:
                        handle.write(original.replace(find, replace))
                    first_case = MOTION_FIRST.get(name.split()[0]) if file == T else None
                    if name[:3] in CINE_CASE:
                        passed, failing = run_tests(copy,CINE_CASE[name[:3]],suite=suite(name,file),expected_assert=CINE_ASSERT[name[:3]])
                        if not passed and failing != CINE_CASE[name[:3]].split('.')[-1]:
                            return name,'SETUP ERROR (expected behavioral test did not fail)'
                    elif first_case:
                        passed, failing = run_tests(copy, first_case, suite=suite(name, file))
                        if not passed and '(AssertionError:' not in failing:
                            return name, f'SETUP ERROR (no assertion failure in {first_case})'
                        if passed: passed, failing = run_tests(copy, suite=suite(name, file))
                    else:
                        passed, failing = run_tests(copy, "TranscriptReviewTest") if file == R else run_tests(copy, suite=suite(name, file))
                finally:
                    with open(path, "w", encoding="utf-8", newline="\n") as handle:
                        handle.write(original)
                return name, "SURVIVED" if passed else f"caught by {failing or 'a failing run'}"
            finally:
                copies.put(copy)

        results = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=copies.qsize()) as pool:
            for name, outcome in pool.map(one, chosen):
                results[name] = outcome
                print(f"{name}: {outcome}", flush=True)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    survived = [n for n, o in results.items() if o == "SURVIVED"]
    broken = [n for n, o in results.items() if o.startswith("SETUP")]
    print(f"mutants: {len(results)}; caught: {len(results) - len(survived) - len(broken)}; survived: {len(survived)} {survived}; setup errors: {len(broken)} {broken}", flush=True)
    return 0 if not survived and not broken else 1


if __name__ == "__main__":
    sys.exit(main())
