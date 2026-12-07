# The edit

Fill `edit-plan.md` from the delivered clips. Use it for the choices; `edit.json` holds the cuts the local renderer will make.

## Assemble the film

Run these commands from the skill folder. Replace `FILM` with the film folder.

1. `python scripts/assemble.py propose FILM/film.json` writes `edit.proposed.json`. For each scene it picks the newest collected, reviewed take whose verdict does not start with reject or redo. It leaves 0.3 s before the first timed word and 0.4 s after the last transcript segment ends, without going past the clip. Without words it keeps the whole take. Read the missing-scene list; fix omissions before export.
2. Copy the proposal to `FILM/edit.json`, or copy the cuts into your existing edit. See `templates/edit.json` for a complete example. Use paths relative to the film folder. Set the frame size, frame rate and an unused `.mp4` name under `post/`.
3. List the picture in order under `video`. Clip `in` and `out` are times in that source. A `card` is a still, held for `seconds` with no sound. Each segment must last at least 0.2 s. Make cards and overlay images yourself or ask the user for them. The script does not draw interfaces or animate layouts.
4. All other times are seconds from the **start of the edit**. An overlay fits at `x`, `y` pixels from the top left. Give it `start`, `end` and optional opacity fades in seconds. A caption is one line with a start and end. Its font size is 5.5% of frame height, rounded to the nearest pixel. The width estimate allows 90% of the frame at 0.55 font sizes per character. If it does not fit, split it into shorter timed lines. Characters beyond the Basic Multilingual Plane (including most emoji) are not supported. Check the actual type in the draft.
   Set `SEEDANCE_FONT` to a font file to override the system font. To search just one folder, set `SEEDANCE_FONT_DIR` instead. It looks there for `arial.ttf`, `DejaVuSans.ttf`, `LiberationSans-Regular.ttf` or `segoeui.ttf`.
5. Set `audio.clips` to the gain of the clips' own sound (1 leaves it alone; 0 mutes it). Music loops from start to finish. Each `loud` window (`from`, `to`, `gain`) ramps to its gain and back over 0.05 s at each edge. Do not overlap windows on the same track. An `extra` plays once, at `at`, at its own `gain`; leave room for its whole length. Gains are multipliers, not dB. Omit unused lists. The encoded sound has a hard true-peak limit of -1.5 dBTP. `audio.loudness` (normally -14 LUFS) is a best-effort target. The script only raises gain if the full increase leaves another 1 dB for the encoder. It measures each encode. If the peak is too high, it turns the sound down and encodes again. If the measured peak is still above the limit after three attenuation passes, no file is published. A true `loudness_limited_by_peak` in the measures file means peak protection left the film more than 1 LU below target. To make that film louder, tame the peaks in the sources first. If the mix needs more than 20 dB of gain, check the source levels or lower the target. An edit with all sound muted renders silent.
6. `python scripts/assemble.py check FILM/edit.json` prints the timeline. Compare edit and planned lengths. `python scripts/assemble.py render FILM/edit.json --draft` makes a half-size `_draft.mp4`. Watch once muted and listen once with eyes closed. Adjust the edit and choose a fresh name for the next export.
7. `python scripts/assemble.py render FILM/edit.json` makes the full-size H.264/AAC film. A final needs `film.json` beside the edit. The proposal and final use the same rule: each clip must be collected and reviewed, and its verdict must not start with reject or redo, regardless of case. The final compares the clip with the SHA-256 recorded at review. If the bytes changed, review the replacement before exporting. A review made before hashes were recorded gets a warning; the final can continue, but the bytes are unverified. A draft can run without a manifest, warns about unusable takes, and does not check hashes. Read the `.measures.json` beside the export for the actual length, size, fps, sound, loudness and true peak reached, not just the targets. A silent mix has no finite loudness or peak; these read `null`.

## Choose the picture route

Both routes use the same checked `edit.json` and the same local sound mix. Use the local render above by default: it is free and keeps all media on the machine. Choose Krea Motion for word-by-word captions and eased overlay fades. Its export may cost money and cannot be quoted. A fade that crosses a cut is split into two ramps that meet at the same opacity; a cut during a full-opacity hold adds no fade keys. The script does not design other animations. Overlay fade keys use scene time, but Krea may count from the layer's start as it does for a text arrival; until this is verified, check any overlay that starts mid-scene on the contact sheet.

Run `python scripts/motion.py STEP FILM/edit.json` for each step below. Set `DSHPROXY_ROOT` to a gateway checkout with Motion support. If it lacks the commands, use `assemble.py render` instead.

1. **Ask before `upload`.** Name the clips, cards and overlays that will go to the user's Krea workspace. This is free, but sends their files. Clips are uploaded whole, including any embedded audio; separate music and sound files stay local. Unchanged uploads are reused.
2. **`build`** is offline. It writes the picture document in `post/motion/doc.json`. Each cut or card is a scene. Cuts snap to the film's frame grid. A scene gets the frames between its rounded start and end, not a separately rounded duration. Caption and overlay windows and opacity keys use that same grid. The fade in and fade out must fit without overlapping. Clips are silent in Motion: the final soundtrack is made locally. Captions and overlays continue across cuts. Only the caption's first piece gets a word-by-word arrival.
3. **Ask before `create`** sends the document (including its text) to Krea. The project link is in `post/motion/project.json`. A change to the picture edit needs a new build and project. Earlier records are kept. After an unknown create, look in Krea Drive for the named project. Do not use `--again` until the user has checked.
4. **`check`** prints every lint issue and saves a numbered contact sheet. Open it; check placement, text, cuts and drawing errors. The report lists captions that are on screen for less time than Krea advises for reading. This is usual for captions timed to speech. Ask the user to look at the sheet and decide whether to keep that timing. Every other warning, any lint error and any drawing error still stop the export. Make corrections in `edit.json`, then `build`, `create` and `check` again. A project changed in Krea's editor is refused: the script exports only what it built. A clean report does not mean the picture looks right.
5. **Ask about one export of this project at this size.** An export cannot be quoted; nothing limits its cost except the balance. The balance before is recorded and compared after. Each clip must have a usable review whose hash matches its bytes. Record the user's answer with `python scripts/motion.py export FILM/edit.json --size 1080p --by "<who, when, their words>"`. If the user accepts shorter reading times after looking at the sheet, add `--accept-caption-timing`. Their words in `--by` must include the word “caption”. If they did not say that they accept the caption timing, ask; do not supply words on their behalf. This does not replace approval for the charge. If the last lint read raises reading-time advice for the first time, export without the flag stops before sending. Sizes: `480p`, `720p`, `1080p`, `4k`. Use at least four distinct words containing letters. Case changes do not make words distinct. Do not reuse an earlier export's approval from this film, even on a new project: case and spacing do not make it new. The script reads the revision just before sending and refuses any change since project creation. **It cannot pin the export to that revision.** Someone editing the project in Krea in those seconds could change what is exported. Do not edit during export. With an unknown outcome, check the Krea library. `--another` needs fresh approval and can incur another charge.
6. **`collect`** checks the job; repeat this step, not export, if it is still running. The verified picture is saved under `post/motion/`. A length mismatch greater than two frames stops the mix and keeps the downloaded picture for inspection. Within that tolerance, the script copies the picture stream and trims any excess sound before measuring and encoding it. It adds the locally measured sound (or keeps only picture for a silent edit), and saves the film and its measures under the edit's output name. Existing files are not replaced. The recorded balance difference includes any other spending between the two readings. Watch and listen to the finished file.

The craft notes below also cover work in a separate editor: colour grading, grain, frame freezes, moving type and upscaling are not automatic steps of this script.

## Picture

1. **Cut points come from the clips.** Take each scene's cut times from its `measures.json`; written cuts land up to a second late (F22). New takes mean new cut points.
2. **Use moments, not takes.** A ten-second scene usually yields two or three seconds of question and two or three of answer.
3. **Nothing plays faster or slower than 100%.** Trim heads and tails instead.
4. **Grade toward the look:** match black level and white balance across scenes first, then one shared grade, then one fine grain layer over footage and overlays alike. Grain is the single cheapest thing that makes separate takes sit together.
5. **Hold a final frame** by freezing it; do not ask the model for a longer ending (F10).
6. **Upscale last,** once, on the locked cut.

## Overlays and type

- Every word, number, logo and screen is a real asset placed in the space the scene left clear. Check the space on the frames; it is kept only sometimes (F6).
- Overlays are made at final size. Scale animates only while one arrives (0.4 s or less), then holds at exactly 1; small text that drifts looks like a fault.
- One arrival for the whole film: opacity, a small rise, a slight unblur, about 0.35 s. The container leads; its content follows two frames later.
- Numbers in tabular figures, counting up to land on the word that says them.
- Captions word by word, lower middle, never at the frame edge. If the player starts muted, the captions and overlays must carry the story alone.
- A brand colour that means "the answer" appears only once the answer has arrived.

## Sound

- **Room tone under everything.** Generated dialogue is too clean; a constant bed per location glues it.
- **Few and exact.** Every effect has a cause on screen. No whoosh on a cut; one transition sound in the whole film at most.
- **The same sound for the same thing** each time it appears.
- **Levels:** dialogue peaking near -12 dB, effects about 6 dB under it, music 18 to 20 dB under speech, master -14 LUFS with -1.5 dB true peak. Normalise the clips first; they arrive several dB apart (F4).
- **No music from the model.** One bed, chosen in the edit, changing at the story's turn.

## Before export

- Exact length, no black frames, no stray generated text.
- Every number and claim has its approval on file.
- Watched once muted and once with eyes closed.
- A muted copy when the player autoplays muted.
