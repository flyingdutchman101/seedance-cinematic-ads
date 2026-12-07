# Generate, review, fix

## Generating one take

Every paid step follows the same five commands. Nothing here is skipped or reordered; the scripts refuse.

1. ✋ **Ask before the first upload and the first quote of a film.** Both are free, but `upload` sends the user's images and any selected voice recordings to their Krea workspace and `quote` sends the prompt to Krea (only the draft job id, resolution and length for a finish).
2. `scene_job.py upload` puts the scene's sheet and plate in the Krea workspace. It needs the `plates` gate.
3. `scene_job.py quote --draft` (for the keeper flags, see below) asks Krea what the take costs. It needs the `prompts` gate.
4. ✋ **Show the user the quote and the take:** scene, seconds, draft or resolution, units, balance. Wait for their answer.
5. `scene_job.py approve --by "<who, when, their words>"` records that answer, bound to this quote. Run it only after the user said yes to this quote, and write their words. A changed prompt, reference or setting, or a new quote, cancels it.
6. `scene_job.py submit` sends the take once, with the quote as the spending cap. It refuses while an earlier paid take is not yet collected and reviewed. `scene_job.py collect` waits and saves the clip under `clips/`.

**With the Harness tools.** For scenes without voice references, when the tools support the chosen keeper and `video_upload` is available, steps 2 to 6 are tool calls instead: `video_upload`, `video_quote`, `video_submit`, `video_status` (`route-and-model.md`, "The scene route through the Harness tools"). The tools ask the user themselves, so steps 1, 4 and 5 fall away; the gates, the one-take-at-a-time order and the review do not.

If `submit` prints **OUTCOME UNKNOWN**, the take is closed. Do not try again; ask the user to check their Krea history, and write what they found into `outcome.txt` in the take's folder. A new take needs a new quote and a new approval.

**Draft, then the keeper.** Start every take as a 480p draft. Judge only blocking, timing, light and whether lines are spoken. Faces are small at 480p and mouths look rubbery; that is not a finding. Ask the user to pick a reviewed draft. Follow `keeper.mode` in the approved manifest:

- `finish-draft`: use the script for the draft as well as the keeper so the draft's quote and job id are on file. Run `scene_job.py quote --film <film.json> --scene ID --from-take N`, where N is the picked draft. Finish within seven days. The keeper is the same shot. Use a DSHProxy whose `video` command takes `--finish` with `--duration`. The script states the draft's length, so the quote covers the whole draft.
- `new-take`: run `scene_job.py quote --film <film.json> --scene ID`. The quote is for a different take of the prompt at the chosen resolution.

On the script route, only the agent sees which draft the finish names. State the draft's take number and job ID when asking the user to approve the finish. Show the keeper quote and ask for approval of that separate charge. Only after a yes, run `approve`, `submit` and `collect` with the new take number. Review its clip too. If a finish is unavailable, stop; never substitute a new take.

**Take records are editable files.** The script notices a record that does not describe a job it makes, records that disagree, and a scene that changed. It cannot detect a set of records rewritten consistently by hand. On the script route, never write or edit a job record under `runs/` by hand. If a record looks wrong, stop and get a new quote; do not repair the file. The review checklist and the user's note about an unknown outcome are not job records.

**Order.** The scene most likely to fail first, alone. The others only after it is reviewed.

## Reviewing a take

Judge the clip from what it contains, never from the prompt.

```text
python scripts/review_clip.py <film>/clips/<clip>.mp4 --out <film>/runs/<scene>/take<N> --prompt <film>/prompts/<scene>.txt
```

It writes the contact sheet, a still from each shot, the last frame, the measurements and `review.md`. Then:

1. Read the **flags**: length, cuts that moved or were not asked for, seconds with almost no movement, missing audio.
2. Look at `sheet.jpg`, the stills and `last.png` with the image tool, the character sheet and the plate beside them. If the tool's result says an image was omitted or could not be shown, you have not seen it: read it again before answering anything. Two reviews were once written from the measurements alone this way, and six of their answers were wrong.
3. Read **Heard (a machine's transcript)**. With the local model, the review lists speech segments by clip time. Longer lines get first choice of the words; ties follow script order. Results are listed in script order. A transcript word can serve only one line. A line may cross one pause: the next segment must start less than 1.5 seconds after the first ends. **Heard** means at least 80% matched in order within twice the line's word count. A wider match, or one below 80%, is **partly heard** if at least half the words matched. Otherwise the line is **not heard**. Numbers such as “twenty five”, “twenty-five” and “25” match. If the normalised word list disagrees with the segment text, the review reports no transcript. Adjacent single-letter words such as “I” and “a” can be mistaken for spelled letters. These are starting thresholds, not accuracy estimates. Each line is timed from its first matched word. Look for leftover words (even fillers), lines in another order, and starts more than 0.75 seconds early or late. The names come from the script, not the audio. The model can invent words even when nobody speaks. Listen to the flagged passages, or to the whole take if there is no transcript.
   With a voice reference, compare the transcript with the new line and the recording: did the take say the prompt's words or repeat the old ones? Play the recording and take to the user. **Only the user's ear judges whether the voice matches. The script does not measure it.**
4. Answer every `Answer:` line in `review.md`. For speech, listen, or ask the user to; write who listened. A transcript never answers a question or passes a take.
5. Write the `Verdict:` line: use whole, use from a to b seconds, retake with the one sentence to change, or drop.
6. Add an entry to `findings.md`, for good takes as well as bad.

`film.py status` shows a take as REVIEW OPEN until no line is blank.

Expect to use the best moments of a take, not the whole of it.

## Fixing: cheapest first

1. **In the edit.** Trim the bad second, crop the artifact, replace the sound, regrade. Free.
2. **One changed sentence,** then a draft. One variable per retake, so the result means something.
3. **A new plate or a different lighting style.**
4. **A redesigned scene.** After three failed takes of one scene this is the only option left.

If the cause is unclear, name the two likeliest and write the retake so its result tells them apart.

| What the take shows | Likely cause | Cheapest fix |
|---|---|---|
| A light source in frame that should be unseen | it was named in the prompt (F17) | remove every mention; describe what the light does |
| The room does not match the plate | the written light and the plate's light disagree (F20) | relight the plate; reference it for layout, materials and light |
| A prop or desk in every wide shot | it is in the plate's foreground (F19) | a plate with a clean foreground |
| Flat, even light | no source, side or ratio written | a block from `lighting-styles.md` |
| The face is not the brightest thing in frame | a brighter source is in shot | remove or dim it in the plate; state the background's level in stops |
| A second light arrives early | no action tied to it | "it comes up at the moment she looks down, not before" |
| Extra words spoken | quoted words outside DIALOGUE (F16) | remove the quotes; describe the delivery |
| A line cut off or late | too many words for its seconds (F18) | more time, or fewer words |
| Out of sync from the first frame | the take opens mid-word (F27) | first frame with the mouth closed |
| A still frame or a slow beat | a stall word, or an empty second (F25) | write the action that fills it |
| Overacting, a scowl at good news | a strong inner task (F23) | a neutral physical task for the face; soften the motive |
| She talks to nobody | the listener is not in frame (F24) | an out-of-focus shoulder in the foreground |
| A screen with garbled text | the screen faces the camera (F2) | turn it away; show its light on the face |
| Cuts in the wrong place | timing is approximate (F22) | re-derive edit points from the clip; do not retake for this |
| A cut that was not written, or one missing | segments too short, or too much action (F1, F11) | fewer, longer segments |
| The face drifts from the sheet | identifying details missing, or the sheet too wide | restate the details; check the padded sheet |
| Plastic skin | no texture written | the look block's skin line; a closer framing |
| Glowing eyes or fingertips | intense emotion words; a hand at the face (F8) | neutral wording; keep hands off the face |
| Subtitles or text | dialogue repeated; text asked for | "No subtitles, no on-screen text."; crop |
| Music that was not asked for | "No music" alone is not always obeyed (T5) | replace the audio in the edit |
| Slow motion | not excluded | "Real-time motion, no slow motion." in the look |
| The same failure three takes running | the scene asks for something the model does not do | redesign the scene |

## Text-only clips

For a five-second clip sent with `video_submit`, the same review applies: `review_clip.py` works on any clip. The pre-flight questions for those prompts are in `clip-prompts.md`.
