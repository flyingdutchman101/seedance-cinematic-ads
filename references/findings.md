# Findings: what our own clips showed

This file is the part of the skill no public guide has. Read it before writing prompts. Add to it after every generated take, including the ones that worked.

A finding is one observation with its evidence. It becomes a rule in the other files only when a second clip agrees with it. If a new clip contradicts a finding, record the contradiction next to it; do not delete the old entry.

## Observed

Source for F1 to F12: seven Seedance 2.5 clips made for a comic product ad on 2026-12-03, as measured in that production's edit notes (scene-cut detection, per-frame reading, audio levels). Those clips were fast, comic and multi-cut, not film-style, so they show what the model does under load. Re-checked on 2026-12-04: F5 and F13 on the contact sheet of clip `clip-4`, and F12 plus one loudness figure of F4 by running ffprobe and ffmpeg on that clip. The others are taken from the edit notes as written.

| # | Observation | Evidence | What we do about it |
|---|---|---|---|
| F1 | Asked for rapid cuts, the model cuts inside a five-second clip: two to five cuts per clip, shots 0.3 to 1.4 s long. | Cut times per clip in the edit notes, e.g. `clip-3`: 1.33, 1.83, 2.54, 3.38, 4.21 s | Possible, but each shot is too short to read as film. One shot per clip; cut in the edit. |
| F2 | Short quoted text can render correctly, and can also misspell. Four chat messages of three to five words and the product's one-word logo were right; a two-word call to action came out with its last letter wrong in all four panels; text we did not specify (window titles, a second chat) was gibberish. | `clip-2a`, `clip-2b`, `clip-3`, `clip-5` notes | Never depend on generated text. Words the viewer must read go in the edit. |
| F3 | A spoken line is generated with matching mouth movement. A seven-word line took about 2.6 s. | `clip-6`: speech 1.0 to 3.6 s | Dialogue is available. In five seconds there is room for one short line and nothing else. |
| F4 | Music asked for in a clip is generated in the asked style, but it starts fresh in every clip and the levels differ: mean loudness ran from -23.5 to -27.4 dB across seven clips, and a choir came out too quiet to use as delivered. | Loudness table and `clip-4` audio note | Ask for no music in clips; lay one bed in the edit and normalise levels. |
| F5 | Describing what precedes the clip gets it rendered. "A hard smash cut out of frantic, fast-cut chaos into instant, total stillness" produced 1.4 s of blur montage, including a red frame with garbled letters, before the still shot began. | `clip-4` sheet, frames 0.00 to 1.25 s | Describe only what is inside the clip. No "cut from", "after", "following the previous". |
| F6 | Placement instructions are followed sometimes. "On the left third, right side empty" held for four message close-ups and failed for a close-up of food, which sat centred. | `clip-2a`, `clip-2b`, `clip-6` notes | Ask for clean space, check it on the frames, and plan the card position after seeing the clip. |
| F7 | Nothing carries between clips. With the same wording for the woman and the kitchen, clips 1 and 2a showed a different kitchen and a slightly different face. | `clip-2a` note | Structure the film around this (film-craft section 3). |
| F8 | A hand near a face produced a glowing red fingertip. | `clip-2b` at 4.5 s | Keep hands away from faces in close-ups. ByteDance documents a related failure, glowing eyes under intense emotion words. |
| F9 | Events tied to "the moment the line ends" drifted: party lights went off at 2.7 s while speech ran to 3.6 s. | `clip-6` note | Do not rely on tight ordering of several events; give one event per clip, or accept and trim. |
| F10 | An ending packed behind other events gets almost no screen time: a closing smirk was visible for 0.4 s. | `clip-6` 4.04 to 5.04 s | The final frame needs at least the last 1.5 s of the clip to itself. |
| F11 | With about six actions requested in one clip, one was dropped (typing the address) and one extra was invented (a chat window of gibberish). | `clip-3` note | Too much content is omitted or padded. One action per clip. |
| F12 | Output on this route was 1280x720, 24 fps, 121 frames (5.04 s), AAC stereo at 32 kHz. | the edit notes' header (unpublished) | Edit at 24 fps; expect a frame over five seconds. |
| F13 | The most film-like clip of the seven was the only one asked for as a single locked-off shot with one named light source (a sunbeam through a window): stable framing, coherent light and haze for 3.6 s. | `clip-4` sheet from 1.50 s | Supports one shot, one light, locked off or one slow move. One clip only; confirm with the next film. |
| F14 | Two submissions sent in the same step on 2026-12-04: the first was offered for approval and declined, the second failed with "could not be asked". Nothing was sent or charged. | Tool results of that session (unpublished) | Submit one job at a time and wait for its result. |

Source for F15 to F28: our first reference-based film: five dialogue scenes of 6 to 10 seconds, each with a character sheet and a location plate. F15, F16, F18, F19, F23 to F25, F27 and F28 are taken from that film's own notes of 2 and 3 December 2026 (its unpublished workflow notes, sync notes and prompt pack) as written, and were not re-measured. F17, F20 to F22 and F26 were measured on the office-scene take of 2026-12-04 (the entry below). Each rests on one or two takes.

| # | Observation | Evidence | What we do about it |
|---|---|---|---|
| F15 | Seedance refuses a reference image wider than 2.5:1. A 3:1 character sheet has to be padded. | the film's workflow notes, learning 1; the padded 3072x1280 sheets ran | `film.py pad` to 2.4:1; the `sheets` gate checks the ratio. |
| F16 | Quoted words outside the dialogue get spoken. A stress note written as a quoted word made the model speak those words a second time. Rewritten without quotes on 4 Dec, the extra words were gone (a person listened). | an earlier draft of the office scene; the office-scene take of 4 Dec | Only dialogue in quotes. The linter refuses any other quoted string. |
| F17 | A light source described as out of frame was drawn in frame: "windows out of frame at the left" produced a bright window at the left of every wide shot. | office-scene take of 4 Dec, stills 1 and 3 | Never name an unseen source; describe what the light does. The linter warns. |
| F18 | Speech starts 0.5 to 1 s later than written, and the body moves on to the next action meanwhile. | the film's workflow notes, learning 6 | Place the body where it must be while speaking; "mouth stays closed until the first word". |
| F19 | Seedance copies the plate's composition and props even when told the plate does not control the camera. A desk and monitor in a plate's foreground appeared in every wide shot. | the film's workflow notes, learning 2 | Plates with a clean foreground and nothing unwanted in them. |
| F20 | When the written light and the plate's light disagreed, the written light won and the plate's layout was lost: bookcase, plant and door were replaced by a plain wall. | office-scene take of 4 Dec against its plate | Light the plate the way the scene is lit; the `plates` gate asks for it. |
| F21 | A 9,965-byte prompt with two reference images ran, and every written action happened once and in order. | office-scene take of 4 Dec | Long scene prompts are usable; the linter warns above 10,000 bytes and refuses above 16,000. |
| F22 | Cuts do not land where they are written. Written at 3.6 and 7.0 s, they came out at 4.58 and 7.21 s on 4 Dec (up to a second late), and at 3.42 and 7.04 s in an earlier final of the same scene (one of them early). | Scene detection on both clips | Take edit points from the clip. Do not retake for cut timing. |
| F23 | Strong inner tasks overact. "Searching for the catch" gave a scowl at good news; adding "attentive, not upset" did not prevent a scowl on 4 Dec. | the film's workflow notes, learning 7; office-scene take of 4 Dec at 6.6 s | Give the face a neutral physical task; soften the motive. Still open. |
| F24 | A person who speaks to nobody reads as talking to an empty desk; an out-of-focus shoulder in the foreground fixed it. A screen placed out of frame, shown only as light on the face, works. | the film's workflow notes, learnings 3 and 4; the monitor glow on 4 Dec | Show who is spoken to. Place every screen and turn it away. |
| F25 | Words that ask for nothing to happen (holds, waits, stares, freezes) render as still frames. | The film's prompt pack, as its pinned rule | Write the action that fills the time. The linter warns. |
| F26 | A 10 s scene with two references cost 1,712 units at 720p and was quoted at 760.67 as a draft; the balance fell by exactly the quote; the job took about 175 s. | Krea preflight and balance, 4 Dec | Plan with these; always quote. |
| F27 | A take that opens on a start image mid-word comes back with the sound 200 to 300 ms late. | the film's sync notes | No start images; the first frame has the mouth closed. |
| F29 | Without a location plate the room and the framing change in every take. Seven takes with the same written room and the same camera line gave seven different offices, with the foreground colleague at the left edge in two, the right in five, and the woman anywhere from a close-up to a small figure. | Lighting rehearsal, 4 Dec, all seven sheets | A plate is what holds the place and, in practice, the framing. A film without plates is a rehearsal. |
| F30 | A character sheet alone did not hold identity across seven 480p drafts. Wardrobe held in all seven. The claw clip was missing and the hair worn down in three (overcast, lamps-in-frame, screen); one take showed a heavier, older-looking woman (low-sun); the face differed visibly between takes. | Lighting rehearsal, 4 Dec | Unsolved. Check identity on every take; compare faces at 720p before relying on a sheet across scenes. |
| F31 | Lighting blocks that put their source in the picture were followed best. `lamps-in-frame` and `backlit-window` gave what they describe. `low-sun` gave warm directional light with soft, not hard, shadow edges. `window-side` gave soft side light but left the room as bright as the face. `overcast` was flat, as described. `screen` gave the glow but ignored the dark room. `two-colour` put both colours in the room and little warm light on the face. | Lighting rehearsal, 4 Dec; brightness and spread in each take's `measures.json` | See the status of each style in `lighting-styles.md`. A stated number of stops for the background was not obeyed without a visible reason for the darkness. |
| F32 | A line written for 1.0 to 2.8 s was spoken later and faster in all seven takes: the sound of the line began between 1.5 and 2.25 s and lasted 1 to 1.5 s. The first word came with a very wide open mouth in at least four takes. | Sound events in the seven `measures.json`; the contact sheets at about 2 s | Supports F18. Leave a second before a line and expect it short. The wide mouth is unexplained. |
| F33 | An action written as leaning onto her forearms ended, in four of seven takes, with her head almost down on the divider. | Lighting rehearsal, 4 Dec, the last second of window-side, overcast, screen and two-colour | State where a movement stops: how far she leans and where her head ends. |
| F34 | A five-second 480p draft with one reference image cost 380.33 units, took 67 to 85 s, and seven of them lowered the balance by exactly seven quotes (2,662.33). | Krea preflight and balance, 4 Dec | 76.07 units a second for a draft, as for the 10 s scene (F26). |
| F28 | Character sheets from GPT Image showed skin patches and hair smears that carried into the video; sheets from Seedream 5.5 replaced them. | the film's workflow notes, stage 1 (a side-by-side we have not seen) | Sheets from Seedream 5.5. |
| F35 | A local transcript got both lines of a ten-second scene right, but invented words on a clip without speech. | Speech trial, 6 Dec: the two segments were 1.67–3.31 s and 5.03–7.66 s. Voice-activity detection did not prevent the invented words on the other clip. | Compare the transcript with the script. Listen to disagreements; never let a transcript pass a take. |

## Not yet known: test before relying on

Each of these is a disagreement between sources, or a claim nobody here has checked. Settle one by generating two clips that differ in that one thing, and make both clips shots the film can use.

| # | Question | Why it is open | Default until tested |
|---|---|---|---|
| T1 | Does the word "cinematic" help, hurt or do nothing when the look block is already specific? | ByteDance's own examples use it; three craft guides ban it. | Leave it out. It decides nothing, and leaving it in hides missing detail. |
| T2 | Do real camera and lens names steer the look more than describing the visible result? | One guide builds its method on naming a camera body and lens; another says the described result is what steers. | Describe the result; give a focal length as a number; no camera brand. |
| T3 | Are sound-marker brackets read? | A third-party summary of the Dreamina guide gives `( )` for music and `< >` for effects. The ByteDance guide we read writes sound as sentences and uses `<Name>` for subjects. | Sound in plain sentences. A spoken line goes in double quotes in a scene prompt and in `{ }` in a text-only clip; the scene linter treats both, and every other kind of quote mark, as speech. |
| T4 | In a two-beat clip (0-3 s, 3-5 s), does the cut land on the second and does the face hold across it? | The official guide says whole-second timestamps are honoured; our multi-cut clips were not written that way. | Use two beats only where a match is needed. |
| T5 | How reliably does "no music" hold here? | ByteDance lists music appearing despite the instruction as a known issue, with a workaround. | Text-only clips: the full audio policy line from `clip-prompts.md`, at the top and the bottom. Scenes: "No music." under AUDIO; replace the audio in the edit if music appears. |
| T6 | Does a skin-texture clause change faces? | Borrowed from a summary of the Dreamina guide; not in the page we read. | Include it for close-ups; compare when a retake is needed anyway. |
| T7 | Is Krea's prompt enhancement applied? | Answered for the scene route on 2026-12-04: the live schema has `enhance_prompt` with default false and the route does not set it. Still open for the `video_submit` tool. | Scene route: off. |
| T8 | What does one Seedance 2.5 clip cost? | Answered for scene jobs (F26). A five-second text-only clip through `video_submit` is still unquoted. | See F26. |
| T9 | Do the lighting styles give what their blocks describe? | Answered once each, at 480p and without a plate (F31): two yes, three partly, one flat as described, one no on its dark room. With a matching plate it is still untested. | See each style's status in `lighting-styles.md`. |
| T10 | Does a plate lit like the scene keep the room's layout? | F20 is one take in which they disagreed; the matching case is untested. | Light the plate; check the room object by object in review. |
| T11 | Does a character sheet hold a face across several scenes? | Not at 480p draft quality with the sheet as the only reference (F30). Untested at 720p and with a plate. | Compare faces at 720p; restate the hair and the two identifying details in the segment text as well as in the reference line. |

## Entry template

Copy this for every generated clip.

```text
### <film> / clip <n> / take <k> — <date>
Prompt: <path or the text>
Asked for: <one line: shot, move, light, final frame>
Got: <what the frames show, with times; what the audio does>
Kept or cut: <used whole / trimmed to a–b s / retake / dropped>
Cost: <units>
Finding: <new F-number, or which F or T it confirms or contradicts>
```

## Entries

### Motion / captions timed to speech — 2026-12-07

Krea counts a text arrival's start from the layer's in point, not the start of its scene. Use zero to start the arrival when the caption comes on. Krea advises about 0.6 seconds plus 0.3 seconds per word for reading. In the first film with captions timed to speech, 11 of 13 were on screen for less time than that. Do not transfer that text-arrival rule to opacity keyframes.

### Motion / opacity on an overlay with a nonzero in point — 2026-12-08

Two white shape layers both entered a black scene at 1 s. The left opacity keys ran 1→1.5 s, the right 0→0.5 s. On the provider’s 16-frame contact sheet, left/right brightness was 64/255 at 1.125 s and 191/255 at 1.375 s; the fixed white control stayed 255. Scene-relative timing predicted both ramps across all samples to within 0.25 of a luma level. Layer-relative timing was wrong by as much as 255. Keep the existing scene-relative `anim.opacity` keys; do not subtract the layer in point. This was a shapes-only preview, not a direct test of image-layer sampling or an MP4 export.

### Voice reference / one draft — 2026-12-07

A five-second draft with one sheet was quoted at 380.33 units both with and without a reference recording. One draft was made through DSHProxy's command line directly, not through the skill scripts. It included the sheet and a 2.1-second WAV of the character's earlier line. It was charged exactly the quoted amount. The prompt said: `@Audio1 is a recording of her voice: give her speech that voice, its pitch and its accent; do not reuse the words of the recording.` The machine transcript heard the new line, with one extra word before it, not the recording's words. Nobody has listened yet. Whether the voices match is not established; the skill has no measure of a voice.

Krea publishes no audio reference limits. The maker specifies WAV or MP3, 2–30 seconds each, at most 30 seconds combined, up to 15 MB each. Tags follow upload option order, starting at `@Audio1`.

### Film 1 / office scene / take 1 — 2026-12-04
Prompt: not published (9,965 bytes), sent with two reference images: a character sheet and an office plate.
Written under version 1 of this skill, which had only the text-only route: this take was not made through `video_submit`. It is a 10 s Seedance 2.5 scene at 720p with reference images and three written segments, sent through the DSHProxy command line, because the film needs the same character and the same flow as its earlier cut. Only the look guidance of the skill was used: one motivated light source, a named palette, lens and grain as described results, worn surfaces, no placeholder words.
Asked for: the scene as it was (a woman walks in, knocks twice on a cubicle divider, asks her seated colleague one question, leans in; hard cut at 3.6 s to a close-up for his answer and the glow of his monitor; hard cut at 7.0 s back to the wide for her grin, a slap on the divider and her exit), relit with soft window daylight from frame left as the only key, no fill, every ceiling panel off, the office behind about two stops darker, windows out of frame; one slow dolly push-in from 2.4 s to 6.4 s; large-format, anamorphic, shallow focus, fine grain.
Got: 1280x720, 24 fps, 241 frames (10.08 s), H.264 at 7.9 Mb/s, AAC stereo 32 kHz. Two hard cuts, at 4.58 s and 7.21 s (asked: 3.6 and 7.0). All actions happened once and in order. A slow push-in is visible in the wide before the first cut. Light: darker and more directional than the earlier take (mean luma 82 against 94, 10th to 90th percentile spread 152 against 100, saturation 5.0 against 8.4), soft side light and visible skin texture in the close-up, monitor glow from below. Not as asked: a window with blinds is in frame at the left and is the brightest thing in the picture, so the face is not; at least one ceiling panel is still lit; the plate's bookcase, plant and door are gone and the room behind her is a plain wall; the monitor glow is on her neck before she looks down; the reading beat is a scowl despite the words attentive, not upset; the grin is tight and squeezed. No extra people, no text, no subtitles seen. Audio: mean -28.1 dB, max -4.0 dB, -23.3 LUFS; loud passages fit the knocks, the question, the answer and the slap. A person listened and confirmed the spoken lines are right; the extra words of the earlier take are gone.
Kept or cut: not decided; one take. Usable by eye: the close-up from 4.6 to 7.2 s.
Cost: 1,712 compute units (Krea preflight, not estimated). The balance was read before and after the job and fell by exactly 1,712. The same scene as a 480p draft was quoted at 760.67 units.
Finding: F17, F20 to F22 and F26. Supports F13 on a second take.

### Lighting rehearsal / seven takes — 2026-12-04
Seven five-second 480p drafts through `scene_job.py`, one reference each (the character's sheet), no location plate. The prompts are identical except for the LIGHTING block and one sentence that places a visible lamp or window. Asked for in every take: the woman walks in from the left, knocks twice on a cubicle divider, says one six-word line standing, then leans onto her forearms; locked camera over the right shoulder of a seated colleague. Speech was measured, not listened to, in all seven. Cost: 380.33 units each, 2,662.33 in all, billed exactly.

| Take | Got | Light as the block describes? | Kept |
|---|---|---|---|
| window-side | She rises from behind the divider and does not walk in; her lanyard hangs too long; hostile look at the end | Partly: soft side light, room as bright as her face, no source drawn | lighting comparison only |
| overcast | All actions; hair down, no clip; very wide mouth on the first word | Yes, and flat (spread 81, the lowest) | lighting comparison only |
| low-sun | Speaks already leaning; a heavier, older-looking woman than the sheet | Mostly: warm light from the left, a clear darker side, soft shadow edges | lighting comparison only |
| lamps-in-frame | All actions; hair down, no clip | Yes: one warm pool, office near black, her face the brightest thing after the shade | lighting comparison only |
| screen | All actions, then her head down to the divider; hair down | No on the room, which is evenly lit; yes on the cool glow from below, which makes her look threatening | lighting comparison only |
| backlit-window | All actions; mirrored framing; an orange patch with no source on her sleeve from 3.25 s | Yes: window keeps its detail, her face in open shade, a bright edge on hair and shoulder (spread 112, the highest) | lighting comparison only |
| two-colour | All actions; she is small in frame; an invented bowl on the divider; the colleague's cheek seen | Partly: blue room and orange lamp, little warm light on her | lighting comparison only |

Finding: F29 to F34. Supports F17's fix: with no light source named, none was drawn in `window-side`.

### Motion export / one run — 2026-12-07

One export was run through `scripts/motion.py`: seven five-second clips with one caption each, 35 seconds, 1280 x 720 at 24 frames a second, exported at `720p`. The job completed within 15 seconds. The picture had 838 frames, the number built. The finished file carries that picture stream unchanged, with the sound mixed locally. The balance was read before the send, right after it, and seven times over the next five and a half minutes: it did not move. A paid draft on the same day was charged within about three minutes of its send.

What this does not show: the price of an export at another size or length, or on another plan. An export still cannot be quoted. Keep asking the user before each one and keep reading the balance before and after.