# seedance-cinematic-ads

An agent skill for making film-look video ads with Seedance 2.5 on Krea. The user says what they want; the agent defines the idea, the scenes and their segments, the characters, the script and the lighting style, and then walks a fixed path from reviewed clips to a finished film with local sound. Every stage ends at a gate that scripts check and the user approves.

It is written for coding agents that load skills in the `SKILL.md` format. Start at [SKILL.md](SKILL.md).

## What it does

| # | Stage | What comes out | Gate |
|---|---|---|---|
| 1 | Brief | The user's [keeper mode and resolution](references/first-question.md), asked first for each film; the facts, each with a source; what may be claimed | `brief` |
| 2 | Creative | Idea, scenes and segments, people, every spoken line, a lighting style per place with its reason | `creative` |
| 3 | Casting | Real photos with rights, a character bible, two identifying details | `casting` |
| 4 | Sheets | Two casting photos to a three-panel sheet with `image_job.py`; compare and pad the pick | `sheets` |
| 5 | Plates | An empty plate per camera position plus an optional local overhead blocking sketch; check the light and camera side | `plates` |
| 6 | Prompts | One scene prompt per scene, holding the approved script and cut plan | `prompts` |
| 7 | Generate | Upload, quote, the user's approval, one send, collect | a quote and approval per take |
| 8 | Review | Measurements, a contact sheet, a checklist answered by looking and listening | review complete |
| 9 | Fix | The cheapest fix first | |
| 10 | Edit | A proposed timeline, a hand-edited cut, a local draft, then a free local render or a Krea Motion picture with animated captions and overlays, local sound and measurements ([instructions](references/post.md)) | inspect the picture; separately approve saving the revision and the unquoted export of its saved version |

## What is guaranteed and what is not

The model is not repeatable: the same prompt gives a different take each time, and some takes fail. What the skill makes repeatable is the process around it.

The scripts enforce:

- nothing is uploaded, quoted or sent before the gates in front of it pass;
- a gate passes only with its checks green and the user's approval recorded by `film.py approve`. Changing a field or file covered by that gate reopens it. For example, the creative gate covers a plate's optional style image, its path and its strength. Words typed into the manifest by hand do not count;
- a scene prompt must hold the approved script and cut plan, the film's look block, and each character's identifying details; a sheet prompt must contain both identifying details, and a plate prompt must say “no people”;
- a take is sent once, with the quoted amount as its spending cap, and only on an approval bound to that exact prompt, those reference files and those settings;
- the next scene take is not sent until the last scene take is collected and reviewed.

The scripts cannot judge whether a face matches its sheet, whether the light is right, or what was said. Those are review steps, and a take is not kept until they are answered. The scripts also cannot know whether a person really approved; the skill's rules forbid the agent from recording an approval the user did not give.

For short setups, [draw a local blocking guide](references/scene-prompts.md) before generating: the drawing command neither uploads nor changes a film. A bound guide needs fresh gates, consent for the exact references and `upload --scene ID`. [Review and post](references/post.md) cover full-raster near-black-frame flags, per-clip gain, music source pickup and timeline alignment, an original cue's story turn and measured dialogue ducking. Transcript checks accept digit/letter adjacency while still checking word order, timing and content.

## Requirements

- Python 3.10 or newer, `ffmpeg` and `ffprobe` on the path, and Node.js 22 or newer. The optional local blocking sketch and fade probe use Pillow.
- Optional for offline transcripts: the Harness's local speech runtime and cached SenseVoice and Silero models. Nothing is downloaded by the review. If the installation moves, set `SEEDANCE_STT_ADDON` to the native addon and `SEEDANCE_STT_MODELS` to the models folder. Without them, the review still runs and asks someone to listen. Use `--no-transcript` to skip this step.
- A Krea account, signed in through [DSHProxy](https://github.com/flyingdutchman101/dshproxy). The paid steps call DSHProxy's video command line and need a build with scene jobs (`video upload krea`, `--reference`, `--duration`, `--draft`); see [references/route-and-model.md](references/route-and-model.md) for where that stands. The skill holds no credentials.
- For sheets and plates, use a DSHProxy with `video image quote` and `video image submit`. Without those commands, follow the manual Krea steps in the stage guides.

## Install

Clone or copy this folder into your agent's skills directory under the name `seedance-cinematic-ads`. Then ask the agent for an ad; it starts a film folder with:

```text
python scripts/film.py init <folder> --code CODE --title "Title"
python scripts/film.py status <folder>/film.json
```

Check the scripts with:

```text
python -m unittest discover -s scripts
python dev/mutation_check.py X0 --workers 2
```

## How much of this is tested

- **The scripts:** The regression suite covers prompts, scene gates and review, image jobs, local assembly, Motion and voice references. The mutation checker defines 362 changes to guards. The targeted `X0` series checks nine cinematic behaviors at their public interfaces; a crash or an unrelated assertion in the same test is not a kill. Use the prefix `M` for the 67 Motion mutations and `V` for the 39 voice mutations.
- **Voice references:** The script path is tested against a stub. Run `python dev/mutation_check.py V` for its 39 guard mutations. An independent review's findings were fixed with tests. The fixes have not been independently reviewed again. If no transcript is available, `cut` keeps the recording and asks the user to listen; a completed transcript with no words discards the cut. On 2026-12-07 one real draft was made through DSHProxy's command line directly, not through these scripts. It was charged its quote. The transcript heard the new line with one extra word. Nobody judged the voice match; that needs the user's ear.
- **Motion:** On 2026-12-07 `motion.py` ran upload, build, create and check on seven real clips. The contact sheet showed all seven in order with their captions and no drawing errors. The balance did not change. `get` and `edit` were run separately through DSHProxy's command line; the script uses neither. One real export was then run through `motion.py`: the same seven clips with captions, 35 seconds, at 720p. It completed within 15 seconds. The exported picture had the frames that were built, and the finished file carries it unchanged with the local sound. The balance had not changed five and a half minutes later. That is one reading at one size on one plan, not a price. For that export the maintainer re-measured seven earlier reviews to record their hashes and put their written answers back by hand, because re-measuring blanks a review. That is against this skill's own rule not to edit records by hand; a film reviewed with the current script needs no such step. An independent review's findings were fixed with tests against a stub and synthetic media. Those fixes have not been independently reviewed again.
- **Opacity clock:** A later shapes-only contact sheet tested two overlays with nonzero in points: provider pixels followed scene-relative `anim.opacity` keys, not layer-relative keys. No image upload or MP4 export was used for that measurement; see [findings](references/findings.md).
- **Spoken captions:** The first film with captions timed to speech exposed two problems: later captions started their arrivals late, and Krea's reading-time advice stopped the export. Tests against a stub cover the corrected arrivals and the user's choice to accept that advice. No real export has been made with these fixes.
- **Image jobs:** The script made one real 3072 x 1024 character sheet using two casting photos: 37.78 units quoted, 37.7778 charged. A 1920 x 1080 plate without a style image was made through DSHProxy's command directly on 2026-12-07: 14.81 units quoted, 14.815 charged. Always quote. The other image checks use a stand-in for DSHProxy. An independent review found gaps in style approval, download checks and tests. The findings were fixed with tests; those fixes have not been independently reviewed again.
- **Local assembly:** Seven real five-second generated clips were joined with captions. Picture and captions were inspected on a contact sheet, and loudness and true peak were measured. An independent review found faults, including a rejected take getting through to a final. After those fixes, a real final still exceeded the peak target. The assembler now enforces a hard −1.5 dB true-peak limit on the encoded sound; loudness is best effort. A new draft of the same seven clips measured −15.3 LUFS and −1.7 dBTP; the final render kept from that material measured −15.1 LUFS and −2.2 dBTP. Its `loudness_limited_by_peak` flag was true: protecting the peak left the film more than 1 LU below target. Other checks use synthetic media. The fixes were tested, not independently reviewed again.
- **Finish pricing:** Without a length, the price check covers five seconds. At 1080p the earlier script was charged 2,106 units for 5 s and the Harness tool was charged 2,527.20 for 6 s (421.2 per second). The script now uses a DSHProxy whose `video` command takes `--finish` with `--duration`, so the quote covers the picked draft's length. The new command gave two real quotes: 2,106 for 5 s at 1080p and 4,060.8 for 6 s at 4K (676.8 per second). No finish has been charged through the new command.
- **Independent review:** The first independent review covered the job driver, the gates and the linter; the second the creative gate and the approvals; the third re-checked the second's fixes and found two more holes (a spoken line with no speaker before it was never compared with the script, and giving one person another's sheet kept an approval alive). Every finding was fixed with a test. A fourth review found that a hand-edited draft record could send a finish; the script now rejects that record, and tests cover the rejection. A re-check confirmed that fix and found smaller faults; the fixes for those were checked by the tests and the mutation run, not by another review.
- **Speech:** the local transcript was tried on two clips. It caught the words of both lines in one and invented words on the other, where nobody spoke. Script comparisons are tested against a stub, not a measured accuracy rate. Someone still checks who spoke and listens to disagreements.
- **Take records:** these are files the agent can edit. The script notices a record that does not describe a job it makes, two records that disagree, and a scene that changed. It cannot notice records rewritten consistently by hand. On the script route, never write or edit job records under `runs/` by hand. If one looks wrong, get a new quote. Only the agent sees which draft the script will finish, so state the draft's take number and job ID when asking the user for approval.
- **Motion export limit:** An export cannot be quoted; nothing limits its cost except the balance. The balance before is recorded and compared after. Inspect a clean contact sheet, ask permission to save the revision (`pin`), then separately ask for one export of that positive saved-version number at the chosen size. A mutable latest check is not a pin. No verified receipt or no immutable-version capability means no export. A known unsent save can be requested again after fixing the refusal; an uncertain save or export is not automatically retried. The pin/export path is tested offline; the historical export above predates pinning.
- **Known gaps in the checks:** a number written in digits counts as one spoken word; an open claim is only recognised in square brackets.
- **The process:** used end to end once, for seven five-second lighting drafts. The creative stage has not yet been used to start a film from a bare request.
- **The lighting styles:** each generated once, at 480p and without a location plate. Two came out as written, three partly, one flat as described, one failed on its dark room. Details are in [references/lighting-styles.md](references/lighting-styles.md).
- **Character consistency:** not solved. A sheet alone did not hold a face across seven drafts (finding F30).
- **The award research** behind the lighting menu classifies most films from memory; see [research/winners_lighting.md](research/winners_lighting.md).

Everything the takes showed is logged in [references/findings.md](references/findings.md), with what it rests on.

## Layout

```text
SKILL.md        the entry point: rules, the path, the commands
references/first-question.md  the keeper options to offer before writing the brief
references/     one file per stage, the lighting styles, the findings log
templates/      the film's starting files, including a complete example edit.json
scripts/        the linter, gates, image and scene job drivers, clip review, local assembler, Motion picture route and tests
scripts/voice_reference.py    cut or check a character's optional voice recording before approving sheets
research/       cinematography award winners 2006 to 2025 and their lighting
dev/            the mutation check
```

## Licence and credits

Licensed under [CC BY 4.0](LICENSE). Parts of the craft text are adapted from Serge Shima's `visual-skills` (CC BY 4.0); [CREDITS.md](CREDITS.md) lists every source and must stay with any copy.
