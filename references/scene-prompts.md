# Writing a scene prompt

One scene file makes one take of 4 to 30 seconds with its own cuts. Start from `templates/scene.txt`. The lines above `SCENE CONTEXT` are a header for people; only the text from `SCENE CONTEXT` down is sent.

## The blocks, in order

| Block | What it settles | The rule that came from a failed take |
|---|---|---|
| SCENE CONTEXT | Who, where, what happens, how many segments. What the edit adds later. | Say what will be overlaid, so the model leaves the space and the screen alone. |
| ACTIVE REFERENCES | What each image is, what to take from it, what to ignore. | Each line says both. The sheet line repeats the two identifying details word for word. |
| LOCATION MAP | Where everyone and the camera are; left and right of frame; where any screen is. | If someone is spoken to, show them: an out-of-focus shoulder in the foreground (F24). A screen is placed, faces away, and exists only as light on a face (F24, F2). |
| SEGMENT n | Field of view, camera height and distance, the move, timed actions, the spoken line. | See "Time" and "Speech" below. |
| DIALOGUE | Every spoken line, exactly, with who says it and how. | The only place, with the segments, where anything is in quotes (F16). |
| ACTING TASK | Motive, goal, obstacle, tactic for each person. | Stakes drive energy; strong inner tasks overact (F23). |
| PHYSICS | Three or four small physical facts. | Weight, fabric, an object that knocks or swings: they stop the scene floating. |
| LIGHTING | One block from `lighting-styles.md`. | Sides and stops; no unseen source named (F17). |
| AUDIO | Room tone and the sounds on the actions. | "No music." Music is laid in the edit (F4). |
| LOOK | The film's `look.txt`, unchanged. | Identical in every scene; the linter compares it. |
| POSITIVE CONSTRAINTS | What must hold for the whole scene. | Ends with "No subtitles, no on-screen text." |

A scene with one continuous shot uses `THE TAKE · 0.0–N s · ...` in place of the segments.

For uncertain geography start with a short, single 4–6 s setup: one camera, one physical change. Split a reverse or second action into its own approved setup rather than asking one take to solve both. Describe a literal hold: left palm under the bowl, thumb on the rim, bowl stays level through the cut. Give relief a visible consequence: fingers release the rim and the shoulders drop on an exhale. For the next character choose another reaction (a measured nod, then a step forward), not the same smile repeated.

**Local blocking sketch, optional.** From the skill directory run `python scripts/blocking.py FILM/plates/setup.png --camera 50 85 --start 25 65 --end 65 60`. Percent coordinates are overhead, origin at top left; the cone points at the filled starting mark, the hollow mark is the destination. Inspect locally. It is not a location or lighting plate. To use it, append `blocking:plates/setup.png` to that scene’s ordered `references`, declare the corresponding `@ImageN` in the header and write `@ImageN — blocking reference: take only the camera side and travel direction.` Use `scene_job.py` so gates and take records cover the reference. Review the changed creative, plates and prompts; show the exact PNG and ask before `upload --scene ID`. Quoting or approving a sketch is not upload permission. Without consent leave it local and omit its binding before approving the scene. The script only draws; it never uploads.

## Time

- **Segments run from 0.0 to a whole number of seconds with no gap.** The linter checks.
- **No segment under about two seconds.** Shorter shots come out garbled or dropped (F1).
- **Cuts land late.** Written cuts at 3.6 and 7.0 s landed at 4.58 and 7.21 s (F22). Never time the edit from the prompt.
- **Every second has an action.** Words that ask for nothing ("waits", "holds", "stares", "freezes") render as a still frame (F25). Write what fills the time: fingers drum the cap, eyes go between his two eyes, a breath in through the nose.
- **One camera move per scene, with the moment it starts and how far it travels,** or every segment locked.

## Speech

- **The line appears twice, exactly:** once in a segment at the moment it is spoken, once under DIALOGUE.
- **One speaker per DIALOGUE row, in this form:** `Name (who and where, if unseen): "the line" — how it is said`. The name before the colon must be the speaker of the approved script. A quoted line with no name and colon directly before it belongs to nobody and is refused.
- **Only dialogue is in quotes.** A stress note written as a quoted word was spoken aloud (F16). Write "the stress falls on her last two words".
- **Speech starts 0.5 to 1 second later than written** (F18). Put the body where it must be while speaking, and write "Her mouth stays closed until the first word."
- **Allow time.** Above about 4.5 spoken words a second the line spills into the next action; the linter warns.
- **Spell how a name is said** once, outside quotes: CRM said as three letters, see, ar, em.
- **First frame before speech, mouth closed.** A take that opens mid-word comes back out of sync (F27).

**Voice references.** In ACTIVE REFERENCES, name each recording in the order of the scene's character references, skipping plates and characters without a voice. The first recording is `@Audio1` regardless of its sheet's image number. For example:

```text
@Audio1 is a recording of the cook's voice: give her speech that voice, its pitch and its accent; do not reuse the words of the recording.
```

Keep the **new** line to speak in quotation marks in its timed segment and in DIALOGUE. Do not quote the recording's words. Use no audio tags when the scene sends no recording.

## Acting

Write each person as four things: a **motive** with a deadline ("her boss walks into the client meeting in five minutes"), a **goal** toward the other person, an **obstacle**, and a **tactic** the body carries out. Then:

- Add the words attentive, not upset to listening and reading beats. On 4 Dec that was not enough to stop a scowl, so also give the face something neutral to do: lips slightly parted, eyes moving along a line.
- Two to four physical cues per change of feeling. More reads as overacting.
- "Gaze always engaged, natural blink cadence, nobody looks into the lens."

## Space for the overlay

State the empty area as a constraint ("the upper right of the frame stays clear aisle and wall in every segment") and check it on the frames; placement is followed only sometimes (F6).

## Before the gate

1. `python scripts/lint_prompt.py --look <look.txt> --references 2 <scene.txt>`: clear every ERROR.
2. Read every WARN. Fix it, or write in the film's notes why it stands.
3. Read the prompt once against what the linter cannot judge:
   - Does every segment have a job in the story?
   - Is every action physically possible in its seconds?
   - Is every object the scene needs present in the plate or named in the LOCATION MAP?
   - Does anything depend on readable text or a real product? Move it to the edit.
   - Is every claim approved?
4. ✋ Show the prompts to the user. Record the `prompts` approval.

Length: the longest prompt that has run is about 10,000 bytes, and it delivered every action (F21). The route accepts 16,000.
