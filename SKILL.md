---
name: seedance-cinematic-ads
description: Make film-look video ads with Seedance 2.5 on Krea through a gated process - from the user's request the agent defines the idea, scenes, segments, characters, script and lighting style, then casting from real photos, character sheets, location plates, scene prompts, one approved paid job at a time, measured review and a film edit with local sound. Load when asked to create, plan, cast, light, prompt, generate, review or fix such an ad or one of its scenes.
---

# Cinematic ads on Seedance 2.5

A film made with this skill is people who want something, in real places, under one motivated light, cut from scenes that were each generated once and reviewed. The look comes from decisions written as physical facts: sides, stops, surfaces. It never comes from the word "cinematic".

## What is guaranteed and what is not

The model is not repeatable: the same prompt gives a different take each time, and some takes fail. What this skill makes repeatable is everything around the model. The scripts refuse to quote or send a scene until its inputs exist, pass their checks and are approved; they send a take once; and they record every step. Whether a face matches, whether the light is right and what was said are review steps, done by looking and listening, and a take is not kept until they are answered.

## Every new creative starts at stage 0

The first question of every project is the keeper resolution: ask the user which render mode and resolution they want for this film, before writing the brief. Never assume the answer or carry it over from another film. Use `references/first-question.md`.

When the user says what they want, create a film folder and walk the path below in order, for every creative, however small. Do not skip a stage because the request looks simple, and do not ask the user to design the film: you define the scenes, segments, people, script and lighting style, and they approve or change them at the gate. To change one thing in an existing film, copy its plan into the creative file unchanged and change only that.

## Two routes

| | Scene route (default) | Text-only route |
|---|---|---|
| Use for | a film whose people and places must stay the same | a film designed so nothing has to match |
| Sends | a prompt, a character sheet, a location plate; 4 to 30 s; draft or new take up to 1080p; finish by job id at 1080p or 4K | a prompt; five seconds |
| Through | the Harness tools when available and able to honor the keeper choice, otherwise `scripts/scene_job.py`; both need a DSHProxy build with scene jobs (`references/route-and-model.md`) | the `video_submit` tool |
| Read | this file, then the stage files below | `references/clip-prompts.md`, `references/film-craft.md` |

## Hard rules

1. ✋ **No paid generation without a quote the user has seen and approved. Motion export is the sole exception: no quote or cap exists. Explain the balance risk and get fresh approval for that export.** One job at a time. Never send a take twice; if an outcome is unknown, stop and ask the user to check their Krea history.
2. ✋ **Nothing leaves the machine unasked.** `upload` sends the user's casting photos, style images, sheets, plates or voice recordings to their Krea workspace and `quote` sends the prompt to Krea (for a finish, only the draft job id, resolution and length). Motion upload sends clips, cards and overlays; create sends the picture document. None has cost units in the runs so far (observed, not promised); ask before the first of each in a film all the same.
3. **An approval is the user's, never yours.** Run `film.py approve`, `image_job.py approve` or `scene_job.py approve` only after the user said yes in this conversation, to this gate or this quote, and record their words. If they have not answered, the gate stays open.
4. **No stage starts before the gate in front of it passes.** `scripts/film.py status` is the judge, not memory.
5. **People start from real photos** with rights on file. The film shows a new face that keeps the photos' age, skin, build and hair. No real person's likeness, no public figures.
6. **Never invent a claim, number, price or testimonial.** Write `[CLAIM — to supply]`. The gates refuse a script or a prompt that still holds one.
7. **Nothing readable is generated.** Words, logos, screens and product shots come from real assets in the edit. A screen in a scene faces away from the camera.
8. **Only dialogue goes in quotes** of any kind, braces included. Anything else in quotes gets spoken (F16).
9. **Never name a light source that must stay unseen.** Describe what the light does. A named window gets drawn (F17).
10. **No placeholder words, no director or film names.** The list is in `scripts/lint_prompt.py`.

## The path

Each stage ends at a gate. A gate passes when its checks pass and the user's approval is recorded.

| # | Stage | Do | Gate |
|---|---|---|---|
| 0 | Set up | `python scripts/film.py init <dir> --code X --title "..."` | |
| 1 | Brief | Record the user's keeper choice in `brief.md` and `film.json`. Fill the brief from the user's request and materials, a source on every line. | `brief` ✋ |
| 2 | Creative | Define the idea, the scenes and their segments, the people, every spoken line, and the lighting style of each place with its reason (`references/creative-development.md`). Write `creative.md`, `look.txt` and the manifest. Remove the `plate_style` example unless using an earlier image. Show it on one page. | `creative` ✋ |
| 3 | Casting | Two or three real photos of one person per character, rights noted, a board for the user's pick; write each bible from the photos; name two identifying details (`references/cast-and-sheets.md`). | `casting` ✋ |
| 4 | Sheets | Use `image_job.py --sheet` with the two picked photos. Quote and approve each take separately. Compare likeness, pick and pad to 2.4:1. Omit `voice` until the first good speaking take. Cut and play the reference; if the user picks it, add it and approve sheets again. Use the script route for scenes with voices. | `sheets` ✋ |
| 5 | Plates | Use `image_job.py --plate` for an empty 16:9 set in the approved light. Quote and approve each take separately (`references/locations-and-plates.md`). | `plates` ✋ |
| 6 | Prompts | One scene file per scene from `templates/scene.txt` (`references/scene-prompts.md`), holding the approved script and cut plan. Lint, then read the warnings. | `prompts` ✋ |
| 7 | Generate | Per scene: ✋ ask, upload, quote, ✋ ask, approve, submit, collect. Draft first, riskiest scene alone. Review; ask which draft to keep. Quote and approve its finish or a new take as the manifest specifies. | a quote and approval per take |
| 8 | Review | `review_clip.py` on every take; answer every line of its `review.md`; add an entry to `references/findings.md`. The next take is not sent until this is done. | review complete |
| 9 | Fix | Cheapest first: trim, then one changed sentence, then a new plate or style. After three failed takes of one scene, redesign it (`references/review-and-fix.md`). | |
| 10 | Edit | Fill `edit-plan.md` from the delivered clips. Use `scripts/assemble.py` to propose cuts, edit `edit.json`, check it, render a draft, watch and listen, then render locally for free. For animated captions and fades, use `motion.py`: ask before upload and create, inspect the checked sheet, ask to pin that revision, then ask separately before the unquoted export of that saved version, then collect and mix sound locally (`references/post.md`). | |

What the `creative` gate fixes is binding: a prompt whose dialogue or cut times differ from the approved script and cut plan is refused, and changing a line, a scene or a lighting style reopens the gate.

## Commands

Run from this skill's directory. `image_job.py` and `scene_job.py` need `--dshproxy <folder>` or `DSHPROXY_ROOT`.

```text
python scripts/film.py status <film.json> [--scene ID] [--require GATE]
python scripts/film.py approve <film.json> GATE --by "<who, when, their words>"
python scripts/film.py pad <sheet.png> <out.png>
python scripts/film.py board <out.jpg> <image> <image> ...
python scripts/lint_prompt.py --look <look.txt> --references 2 <scene.txt>
python scripts/scene_job.py upload  --film <film.json> [--scene ID]
python scripts/scene_job.py quote   --film <film.json> --scene ID [--draft | --from-take N]
python scripts/scene_job.py approve --film <film.json> --scene ID --take N --by "<who, when, their words>"
python scripts/scene_job.py submit  --film <film.json> --scene ID --take N
python scripts/scene_job.py collect --film <film.json> --scene ID --take N
python scripts/review_clip.py <clip.mp4> --out <film>/runs/<scene>/take<N> --prompt <scene.txt>
```

The `approve` commands record what the user said; they are not the approval (hard rule 3). `film.py approve` also fingerprints what the gate covers: change it afterwards and the gate reopens. Words typed into `film.json` by hand do not count as an approval.

## What the scripts cannot do yet

- **Motion.** The script adds caption arrivals and overlay fades, not custom animation. A latest-revision check is not pinning. Require an inspected revision bound to a verified saved version or render locally. Use scene-relative opacity keys. A mid-scene shape fade was measured on a provider contact sheet; image-layer MP4 timing was not tested.
- **Choosing stills.** The script generates stills, but cannot judge likeness or lighting. Inspect the results. Without the DSHProxy image command, follow the manual Krea steps in the stage guide.
- **Finishing a draft.** Use the script for both draft and finish. DSHProxy's `video` command must take `--finish` with `--duration`. Without a length, the price check covers five seconds; the script states the draft's length so the quote covers the whole take. In builds with this change, the Harness tools `video_finish_quote` and `video_finish` take `draft_seconds`. Do not use them for a film: they keep no take record and check no gate.
- **Listening.** With the Harness's local speech model, the review compares a machine transcript with the script. It cannot measure whether a voice matches its reference. Ask the user to listen to both. It has no speaker labels and can invent words on a clip without speech. If the words disagree, or the model is unavailable, someone has to listen.
- **Identity.** A sheet alone did not hold a face across seven drafts (F30). Check it on every take.

## Files

| Read | When |
|---|---|
| `references/route-and-model.md` | Once per session: what each route sends, what Seedance 2.5 reads, costs |
| `references/first-question.md` | Before writing the brief: ask how to render keepers and at which resolution |
| `references/creative-development.md` | Stage 2: from a request to scenes, people, script and light |
| `references/film-craft.md` | Stage 2: anchors, arcs, shot design |
| `references/lighting-styles.md` | Stage 2 (the choice), stages 5 and 6 (the blocks) |
| `references/cast-and-sheets.md` | Stages 3 and 4; after a speaking take use `scripts/voice_reference.py` to cut or check a character's voice |
| `references/locations-and-plates.md` | Stage 5 |
| `references/scene-prompts.md` | Stage 6 |
| `references/review-and-fix.md` | Stages 7 to 9 |
| `references/post.md`, `templates/edit.json` | Stage 10: local or Motion picture, local sound, approval steps and a complete edit file |
| `references/findings.md` | Before writing prompts; after every take |
| `references/clip-prompts.md` | The text-only route |
| `templates/` | The film folder's starting files |
| `CREDITS.md` | Sources and the attribution this skill must keep |

Check the scripts with `python scripts/test_lint_prompt.py`, `python scripts/test_scene_pipeline.py`, `python scripts/test_image_job.py` and `python scripts/test_assemble.py`. Also run `python scripts/test_motion.py` and `python scripts/test_voice_reference.py`.
