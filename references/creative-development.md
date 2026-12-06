# From a request to a film: scenes, people, script, light

The user says what they want. The agent writes the film: it does not hand the user a questionnaire. This stage produces `creative.md` and the matching fields of `film.json`, and ends at the `creative` gate, where the user sees the whole plan on one page and says yes or changes it.

After the gate the plan is binding. `film.py` holds every prompt to the approved script (speaker by speaker, word for word) and cut plan, and every plate to the approved lighting style; changing a line reopens the gate.

## 1. Read before writing

Read everything the user pointed to and the brief. Then write down, before any idea:

- what is advertised and the one thing the viewer should take away;
- who watches it, where, and whether it starts muted;
- the length and the frame;
- which claims and numbers are approved, and which are not;
- which real assets exist, because words, logos and screens come from them.

Ask at most three questions, each with a recommended answer, and only for what the materials cannot tell you and a wrong guess would waste a gate: usually the length, whether there is dialogue, and the claims. Decide the rest of the creative yourself, except for the keeper choice below.

If the user asks to change one thing in an existing film, do that and nothing else. Copy the existing film's scenes, people and script into the creative file unchanged and mark what is carried over.

## 2. The idea

Five anchors and one arc, as in `film-craft.md` sections 1 and 2. One test: say the film in two sentences without naming the product. If you cannot, there is no film yet.

Design for what the model can hold:

- **One person per scene, one place, one light.** A second person is a voice or an out-of-focus shoulder.
- **A person appears in as few scenes as the story allows.** A sheet alone did not hold a face across seven drafts (F30). Where a person must return, plan the return in the same generated scene as two segments.
- **Nothing readable is filmed.** Plan every word, number and screen as an overlay, and say in the scene row what the edit adds.

## 3. Scenes and segments

A scene is one generation: 4 to 30 whole seconds, one location, one lighting state. Ten seconds has held a question, an answer and a reaction with two cuts (F21).

For each scene decide:

- **the beat:** what happens and what changes, in one sentence;
- **the segments:** two or three shots with planned cut times; no shot under two seconds (F1); a close-up for the moment that matters;
- **an action for every second,** because a second with nothing in it renders as a still (F25);
- **where a movement ends** (F33);
- **the space the overlay needs.**

Length: add the seconds you will use from each scene, not the seconds generated. A ten-second scene usually gives two or three seconds of each beat to the cut.

## 4. People

For each person: a name, a role, an age and build, hair, wardrobe in material and condition, a voice, and a brief for the photo search. Ordinary faces. The two identifying details come later, from the photos (`cast-and-sheets.md`).

Give each person a motive with a deadline, a goal toward someone, an obstacle and a tactic. They become the ACTING TASK of the scene prompt.

## 5. Script

Write every spoken line now, exactly. The prompts may not change a word afterwards.

- **Speech is short.** A six-word line took 1 to 1.5 seconds and started up to a second later than written (F32). Plan one line of up to about eight words per three seconds of scene, and leave a second before it.
- **A scene carries at most two or three lines.** More than 4.5 spoken words per second of scene is refused by the gate.
- **People talk to someone,** not to the viewer, and not about the product's features. The product is the answer one of them gives.
- **No quote marks or braces inside a line,** and no claim without its approval.
- **Say how a name is pronounced** when it could be read two ways.
- **Write the film to work muted** if the player starts muted: the captions and overlays carry it and the lines are the bonus.

Count the spoken words of each line in the script table; "three-point-eight" is three.

## 6. The lighting decision

Decide a style for each place, then check that the film has one family. Use what the styles gave when they were generated (`lighting-styles.md`, F31), not what they promise.

| The scene is | Choose | Because |
|---|---|---|
| A daytime interior that can have a window behind the person | `backlit-window` | Followed as written; the best separation of person from room |
| An evening or night interior | `lamps-in-frame` | Followed as written; the strongest mood. The lamp must stand within a metre of the face |
| A daytime interior where the wall behind must stay plain | `window-side` | Gives soft side light. The dark background has to be in the plate; text alone did not darken the room |
| An exterior, a car, a balcony under cloud | `overcast` | Followed as written. It is flat, so separate the person by wardrobe colour and focus |
| A morning, a hopeful ending | `low-sun` | Warm and directional; do not count on hard shadow edges |
| Dusk indoors, one deliberate colour moment | `two-colour` | Both colours appear in the room; put the lamp close to the face or its light does not reach it |
| A message or a number arriving | `screen`, as a second light on one of the above | The glow works; as the only light it failed and looks threatening |

Then:

1. **One family.** If the scenes come out as a mix of daylight styles, that is one family. Do not put one neon or two-colour scene among daylight scenes unless it is the turn of the film.
2. **A light arc.** Decide the two states (for example tense and relief) and the moment the light changes. Inside one generated scene the change needs a cause on screen (a screen lights up, a lamp goes on); otherwise it is made in the grade.
3. **What each plate must contain** for its style: a window behind, a lamp near the face, a darker background. The plate stage builds exactly that.
4. Write the reason for each choice. "It looks good" is not a reason; the time of day, the mood of the beat and the test result are.

## 7. The keeper is the user's choice

Ask for this film, with the question tool when available: “When you pick a draft, should the keeper preserve that exact take, or make a different take from the same prompt? At which resolution?” Show all five options and their costs. Estimates below are per second, based on the dated 10 s quotes in `route-and-model.md`; the actual job needs its own quote. The 480p draft is paid separately.

| Keeper | What the user gets | Compute units per second |
|---|---|---|
| Finish at 1080p | Same take | About 421.2 in the quote on file |
| Finish at 4K | Same take | Unknown until quoted |
| New at 480p | Different take | About 76.07 at the 480p rate |
| New at 720p | Different take | About 171.2 |
| New at 1080p | Different take | About 421.2 for a 1080p render; get a fresh quote |

Never choose for the user or assume an earlier film's answer. If they do not choose, stop here. Record who answered, when, and their words in `keeper.asked`.

## 8. Write it down

1. Fill `creative.md`: idea, scenes, segments, people, script, lighting decision, keeper choice, look.
2. Copy the decisions into `film.json`:
   - `idea`, `style` (the family and arc in one sentence), `style_reason`;
   - `keeper`: `mode` (`finish-draft` or `new-take`), `resolution` (`4k` for 4K), and `asked`;
   - each character's `id`, `name`, `role`;
   - each location's `id`, `description`, `light`;
   - each scene's `id`, `seconds`, `beat`, `lines` (speaker and text; `[]` for a scene without speech), `cuts` (the planned cut times; `[]` for one continuous take) and `references` (the character first, then the location).
3. Write the film's `look.txt` from `templates/look.txt`.
4. Run `python scripts/film.py status <film.json> --require creative` and clear what it reports.

## 9. ✋ The gate

Show the user one page: the idea in two sentences, the scene table, the script, the lighting decision with its reasons, the chosen keeper mode and resolution, the expected number of paid takes and their rough cost (`route-and-model.md`), and what is still `[CLAIM — to supply]`. Ask for a yes or for changes.

Only after the user says yes: `python scripts/film.py approve <film.json> creative --by "<who, when, their words>"`.

If anything approved here has to change later (a line, a cut, a style), change it here first and ask again. The gate reopens by itself.
