# FILM_TITLE · creative

Written by the agent from the brief, then approved by the user. What is decided here is copied into `film.json`, and the scripts hold every later stage to it: the script and the cut plan in each prompt, the lighting style of each plate.

## The idea

<One or two sentences: who wants what, what stands in the way, what changes, and the last image.>

| Anchor | |
|---|---|
| One emotion the viewer is left with | <...> |
| One object that stands for what is advertised | <...> |
| One motif, a recurring image or sound | <...> |
| One turn, the moment something changes | <...> |
| One final image | <...> |

Arc: <one peak moment / turn without conflict / causal chain / hook and open end>, because <one sentence>.

## Scenes

One row per generated scene. A scene is one person in one place under one light, 4 to 30 whole seconds.

| # | Scene id | Person | Place and time of day | Seconds | Beat: what happens and what changes | What the edit adds |
|---|---|---|---|---|---|---|
| 1 | <id> | <who> | <where, when> | <seconds> | <...> | <overlay, caption, card> |

### Segments

For each scene, its shots. No segment under two seconds; cut times are plans, the model lands them late.

| Scene | Segment | Seconds | Shot: size, angle, move | Action | Line spoken in it |
|---|---|---|---|---|---|
| <id> | 1 | 0.0–<end> | <...> | <...> | <...> |

## People

| Id | Name | Role in the film | Age, build, hair | Wardrobe in material and condition | Voice | Casting brief for the photo search |
|---|---|---|---|---|---|---|
| <id> | <name> | <role> | <...> | <...> | <...> | <...> |

The two identifying details of each person are chosen at the casting stage, from the photos.

## Script

Every spoken word of the film, exactly. Nothing is added later.

| Scene | Speaker | Line | Spoken words | How it is said |
|---|---|---|---|---|
| <id> | <name> | <the line, without quote marks> | <count> | <...> |

Words the viewer reads (captions, cards, end line): <...>. Each claim and number, with who approved it: <...>.

## Lighting decision

| Place | Lighting style | Why this one | What the plate must contain for it |
|---|---|---|---|
| <id> | <one id from lighting-styles.md> | <time of day, mood, what the style gave when tested> | <a window behind, a lamp near the face, a dark background> |

Family and arc: <the film's light in one sentence; its two states and the moment the light changes>.

## Keeper

<Finish the picked draft or make a different take? Which resolution? Record who answered, when, and their words.>

## Look

The film's `look.txt` in one sentence, and what makes it different from the default: <...>.
