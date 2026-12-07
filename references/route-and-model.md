# The routes and the model

Read once per session. Each statement is marked with where it comes from:

- **[official]** ByteDance's Seedance 2.5 prompt guide, or Krea's documentation and live schema, read 2026-12-04.
- **[observed]** our own takes; the F-numbers point into `findings.md`.
- **[borrowed]** a public craft guide, not tested here.

## The scene route

| Property | Value | Source |
|---|---|---|
| Sent by | `scripts/scene_job.py`, through DSHProxy's video command line | this skill |
| Needs | a DSHProxy build with scene jobs (`video upload krea`, `--reference`, `--duration`, `--draft`). They are on DSHProxy's `main` since 2026-12-06 ([pull request 29](https://github.com/flyingdutchman101/dshproxy/pull/29)); point `--dshproxy` or `DSHPROXY_ROOT` at a checkout of `main` from that date or later. | DSHProxy `docs/work/0035-krea-scene-jobs` |
| Model | `seedance-2.5` on Krea (`bytedance/seedance-2-5`) | live schema |
| Input | a prompt of up to 16,000 bytes and one to four reference images, as `https` URLs | DSHProxy |
| Length | 4 to 30 whole seconds, 16:9 | live schema |
| Quality | `--draft` (Krea's 480p draft) or `--resolution` 480p, 720p, 1080p | DSHProxy |
| Reference images | uploaded with `scene_job.py upload`; png, jpg or webp, 20 MB at most; no wider than 2.5:1 | DSHProxy; F15 |
| Prompt rewriting | off: `enhance_prompt` defaults to false in the live schema, and the route does not set it | [official] |
| Sign-in | the user's Krea sign-in, held inside DSHProxy's helper; this skill never sees it | DSHProxy, `docs/decisions/0003` |

**Costs, quoted by Krea on 2026-12-04 for a 10 s scene with two references** [observed]: 1,712 units at 720p (171.2 a second), 760.67 as a draft (76.07 a second). Quotes of 2026-12-03 gave about 4,212 for a 1080p render. The 720p job was billed exactly as quoted and took about three minutes. Always quote; prices change.

**Finishing a draft** [official, 2026-12-06]. Drafts are 480p and billed at the 480p rate. Once the draft has completed, and less than seven days after its creation, the script sends its job id, output resolution and length to DSHProxy to render the same shot at 1080p (the provider default) or 4K. The provider reuses the prompt, references, seed, duration and aspect ratio. This is a separate generation billed at its output resolution. Finishing the same draft at the same resolution again returns the existing job without a second charge. The script does not rely on that: a second finish of the same draft is a new take with its own quote and approval.

**Finish pricing** [observed, 2026-12-06]. Without a length, the price check covers five seconds. Two earlier 1080p finishes were both quoted 2,106 units, each with one reference. The script was charged 2,106 for 5 s and the Harness tool was charged 2,527.20 for 6 s: 421.2 units a second. Each finish kept its draft's length and frame count and matched it shot for shot (0.94 and 0.97 likeness, frame for frame).

The script now states the draft's length, so the quote covers the whole take. The new command gave two real quotes: 2,106 units for 5 s at 1080p and 4,060.8 for 6 s at 4K (676.8 a second). Asking for a quote did not change the balance. No finish has been charged through the new command, and no 4K finish has been charged here.

**Voice references** [observed, 2026-12-07]. The script checks DSHProxy's command source (`src/video/command.js`) for `--reference-audio`; it does not run help. It sends each voice by its uploaded URL after the reference images. In one five-second draft quote with one image, adding one voice left the price at 380.33 units. Always quote. A finish reuses the draft's audio and sends no audio option.

**Not reachable through this route:** reference videos, start and end frames, or a new take at 4K. To finish a draft, use a DSHProxy whose `video` command takes `--finish` with `--duration`: `main` from 2026-12-07 on ([pull request 32](https://github.com/flyingdutchman101/dshproxy/pull/32)). In builds with this change, the Harness tools `video_finish_quote` and `video_finish` take the draft's length as `draft_seconds`. Do not use them for a film: only the script checks that the draft is reviewed, under seven days old and made from the scene as it is now, and only the script keeps the take record.

## The still image route

`scripts/image_job.py` uses `seedream-5.5` on `krea` through DSHProxy's `video image` command. Sheets are 3072 x 1024 with two casting photos at 0.8 each. Plates are 1920 x 1080 with no style image or one earlier picture at 0.3 to 1.0. The script sends the exact style addresses returned by `upload krea`, and always sends a seed. Without the image command, use the Krea web app as described in the stage guide.

**Always quote.** On 2026-12-07 a 1920 x 1080 image without a style image was quoted at 14.81 units and charged 14.815. The skill's image script then made one real character sheet: 3072 x 1024 with two casting photos as style images at 0.8, quoted at 37.78 units and charged 37.7778. These are two live readings, not a price list. Apart from that one sheet the script is tested against a stub.

## The Motion picture route

`scripts/motion.py` uploads the edit's picture sources, then sends a picture-only document to Krea Motion. Ask before sending files or text. Upload, project creation, lint, preview and project reads did not move the balance in the runs so far (observed on 2026-12-07; Krea publishes no price for them). Building the document and mixing the final sound are local. Export makes an MP4 of the project and may be charged. [Observed, 2026-12-07: one 35-second export at 720p did not move the balance. One reading, not a price.] An export cannot be quoted; nothing limits its cost except the balance. The balance before is recorded and compared after. Ask for the user's words for each export; see `post.md` for the steps and limits.

## The scene route through the Harness tools

Use this instead of the script **when the scene has no voice reference, `video_upload` is among your tools and the tools can honor the keeper choice**. Use the script from the first draft for `finish-draft`: it needs the original quote fingerprint. Use the script for a new keeper if its resolution differs from the tool's listed resolution. The tool that sends a paid job then asks the user itself, showing what it sends. When `video_upload` is not there, use the script route above. Record which route a take used.

| Step | Call | What happens |
|---|---|---|
| 1 | `python scripts/film.py status <film.json> --scene ID --require prompts` | Must print READY. The gates apply on this route too, and no tool checks them |
| 2 | `video_upload` with `paths`: the scene's padded sheet, then its plate, in the order of the scene's `references` | It asks the user, showing each file's full path, size and the start of its hash. It returns one asset URL per file |
| 3 | `video_quote` with `model: seedance-2.5`, `route: krea`, `prompt` (the scene file from the line `SCENE CONTEXT` to its end), `duration_seconds`, `reference_urls` (from step 2, same order) and `draft: true` for a draft | Free. Returns the cost |
| 4 | `video_submit` with the same arguments | It quotes again, asks the user, showing the scene and each reference by file name and hash, and sends once |
| 5 | `video_status` with the job id | Read-only. When the job is completed it gives the clip's address; download it into `clips/` |

- **The tool's question is the approval.** Do not ask in chat instead, and do not run `scene_job.py approve` for a take sent this way.
- **One call at a time.** A second upload or submission is refused while one is waiting.
- **Asset URLs last for one run of the Harness.** After a restart, upload the references again; it is free.
- **Without `draft`** the job renders at the resolution DSHProxy lists for the workspace (720p for Seedance 2.5).
- **Keep the record by hand.** In `runs/<scene>/take<N>/` write `route.txt` holding the word `tools`, `job.json` with the job id, the arguments sent and the quoted units, and, once the clip is saved, `status.json` with `{"status": "completed", "clip": "clips/<file>"}`. `film.py status` then lists the take and whether it is reviewed. Review it with `review_clip.py` before the next take, as on the script route.
- **What this route does not check:** that the prompt sent is the approved scene file. The script route compares fingerprints; here the user reading the question is the check. Send the file's text unchanged.

The tools are on DSHProxy's `main` since 2026-12-06 ([pull request 30](https://github.com/flyingdutchman101/dshproxy/pull/30)); the Harness has to be restarted once after that update before they appear. They were tried against stand-ins only: no film has been made through them yet.

## The text-only route

| Property | Value | Source |
|---|---|---|
| Sent by | the `video_submit` tool, model `seedance-2.5`, route `krea` | the tool |
| Input | text only | the tool |
| Clip | five seconds, 16:9; measured at 1280x720, 24 fps, 121 frames (F12) | [observed] |
| Per job | one clip; the tool quotes and asks the user itself | the tool |

Nothing matches between two text-only clips (F7). Use this route only for a film designed that way (`film-craft.md` section 3).

## How Seedance 2.5 reads a prompt

[official] unless marked.

- **Say what should happen.** Negative instructions are supported for subtitles and audio. For anything else, describe the wanted result.
- **Timestamps.** The guide says whole seconds, continuous, no gaps. Scene prompts written to a tenth of a second ran, and their cuts landed 0.2 to 1.0 s late [observed, F22]. Too little in a range and the model improvises; too much and it cuts or drops content (F1, F11).
- **Camera terms can be used by name:** shot sizes, push in, pull out, pan, track, orbit, tilt, handheld, low angle. Scene prompts state a field of view in degrees with camera height and distance; that worked on every take so far [observed].
- **Actions** in general terms, with detail only on the one or two moves that matter. **Expressions** as plain description, no idioms.
- **Speech.** The guide writes a line as `{the words}`. Our scene prompts use double quotes, and lines were spoken with matching mouths [observed, F3, F16]. Either form speaks whatever is inside it.
- **Settings are not prompt text.** Length, ratio and resolution are set by the route.

## Known failures

[official] unless marked.

- **Misspelled text.** Never ask for readable text (F2).
- **Subtitles despite "no subtitles".** Triggered by repeating dialogue words, or by delivery notes attached to words. Keep the line clean.
- **Music despite "no music".** Possible; replace the audio in the edit.
- **Glowing eyes.** Intense emotion words can do it; a hand at a face glowed (F8). Neutral wording.
- **Bubbling or echo.** More likely when the audio line mentions water or echoes.
- **A different look from Seedance 2.0.** Do not mix versions in one film.
- **Overloaded prompts.** Results become unstable when one request combines many demands. Split the work into another scene.
- **Plastic skin** [borrowed]. State skin texture in the look.
