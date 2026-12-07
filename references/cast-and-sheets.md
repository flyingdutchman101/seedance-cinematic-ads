# Casting and character sheets

A character stays the same across scenes only because every scene is sent the same sheet and the same words. Both are made here, once, before any video.

## 1. Cast from real photos

Nobody is written from text alone. A face invented from a description comes out smooth and generic; a face built from photos keeps a real age, weight and skin.

1. For each character collect two or three photos of **one** real person: a face (front on, window light, no filter), a body (full length, standing naturally), and a candid (mid-sentence or mid-laugh).
2. **Rights first.** A team member or friend who has agreed in writing, or stock whose licence covers advertising and derived images. Never a photo from someone's social media, never a public figure. Write the source and the licence in the character's bible and a one-line summary in `film.json` under `rights`.
3. The mode is **look reference**: the film shows a new person who keeps the photos' age, skin tone, build, hair colour and hair length, with a different face.
4. Build a board for the user: `python scripts/film.py board cast/_board.jpg <photos...>`. ✋ The user picks. Record the pick as the `casting` approval.

A brief for whoever finds the photos: role, age, build, hair, wardrobe, and "ordinary faces, ordinary builds; no model looks".

## 2. Write the bible from the photos

Copy `templates/character.md` to `characters/<id>.md` and fill it by looking at the picked photos.

- **Four imperfections that are actually there:** a lower eyelid, a mole, a receding temple, a gap between the teeth, uneven stubble.
- **Wardrobe in material and condition:** "heather-grey cotton crewneck, worn soft, the left sleeve pushed up higher than the right", not "casual top".
- **Two identifying details.** The two things a viewer would use to recognise this person. They go into `film.json` and, word for word, into every scene prompt that shows the person. `film.py status` blocks a prompt that lacks one.

## 3. Make the sheet

Image model: Seedream 5.5 on Krea, 3072 x 1024, the picked photos attached as style images at strength 0.8. Sheets from GPT Image added skin patches and hair smears that carried into the video (F28).

The prompt is three parts, joined in this order.

```text
Photorealistic character reference sheet, one horizontal row of three views on a plain solid medium-grey seamless studio background that fills the entire sheet edge to edge, no floor line, no gradient. Even, soft, shadowless studio light from the front, the same in all three views, no key light, no rim light, no glow. Left to right: 1) head-and-shoulders portrait in a three-quarter view, the head turned about 30 degrees from the camera, both eyes visible, neutral mouth, eyes on something just off the lens; 2) full-body front view standing straight, arms relaxed at the sides, feet visible, THE HEAD CROPPED OUT at the neck by the top edge of the panel; 3) full-body back view in the same stance, head cropped out the same way. Identical outfit in both body views. Real skin with visible pores, fine lines and uneven tone, no retouching, no smoothing, no sharpening halo. Consistent scale between the two body views. Sharp, clean, documentary photographic realism, shot on a full-frame camera with a 50 mm lens. No text, no labels, no logos, no watermark, nothing else on the sheet.
```

```text
The attached photos are a LOOK REFERENCE: build a new fictional person who keeps the photos' age, skin tone, build, hair colour, hair length and general type exactly, with a different face. Ignore the photos' clothing, background, pose and lighting entirely.
```

```text
THE PERSON: <the bible's build, hair, face and skin lines, then "Wardrobe:" and the wardrobe line>.
```

Why this layout: the face panel is three-quarter because that is how the person is filmed; the body panels have no head so the model takes identity from one place only; the flat grey and flat light are there to be ignored, and every scene prompt says so.

Write the three parts to `prompts/sheets/<id>.txt` in the film folder. Include both identifying details word for word. Put the two picked photos first in `photos`; the script uses those two, in order. The `casting` gate must pass.

From the skill folder, set `DSHPROXY_ROOT` to the DSHProxy checkout. Ask before uploading the photos or sending the prompt for a quote. Run the first two commands, show the user the photos, prompt, size, take number, price and available balance, then wait. Run the remaining commands only after their yes to this charge. Use the take number the quote printed for `N`.

```text
python scripts/image_job.py upload --film <film.json> --sheet <id>
python scripts/image_job.py quote --film <film.json> --sheet <id>
python scripts/image_job.py approve --film <film.json> --sheet <id> --take N --by "<who, when, their words>"
python scripts/image_job.py submit --film <film.json> --sheet <id> --take N
python scripts/image_job.py collect --film <film.json> --sheet <id> --take N
```

If still running, collect again. Never repeat an unknown send; check Krea history with the user. The collected sheet is `sheets/<id>_take<N>.png`. Compare one take before quoting the next; each gets a different default seed and needs a fresh approval. Use the picked take's actual filename below and set `sheet` and `sheet_padded` in the manifest.

Without DSHProxy's image command, use Seedream 5.5 in the Krea web app. Ask before uploading the two photos, apply the same strengths, paste the file's prompt, set the size and a different seed per take. Show the price and wait for approval before generating. Save each take under a new name. The same checks and gate apply.

## 4. Check, pick, pad

1. **Two takes per character.** Pick one.
2. **Likeness check.** Put the sheet's face beside the photo: `python scripts/film.py board sheets/_likeness_<id>.jpg cast/<photo> sheets/<id>.png`. Same age, same weight, same skin. Younger, smoother, slimmer or prettier is drift: regenerate with the build restated, in a fresh request.
3. **Consistency check.** The two body panels wear the same clothes in the same state (a shirt tucked in on one and out on the other failed a sheet).
4. **Note the misses.** What the sheet got wrong and cannot be seen at sheet scale goes in the bible and is restated in every prompt ("he is heavier than the reference's body panels suggest").
5. **Pad for Seedance.** Seedance refuses a reference wider than 2.5:1 (F15): `python scripts/film.py pad sheets/<id>.png sheets/<id>_2.4x1.png`.
6. ✋ The user sees the sheets beside the photos. Record the `sheets` approval.

## 5. How the sheet is used in a scene

Every scene prompt declares it the same way:

```text
@Image1 — <Name>, <age, build, hair, the two identifying details, wardrobe>. Face from the left panel; body and wardrobe from the body panels. Identity and wardrobe 100% match. Ignore the reference's grey background, pose and studio light.
```

The description repeats what the sheet shows. The sheet alone drifts; the words alone invent; together they hold.

## Voice reference

A sheet tells the model which face to draw, not which voice to use. Leave `voice` out of the character until you have a recording you may use. A generated character's first good speaking take decides the voice: the recording preserves the voice that take invented. Pick a stretch with clear speech from just that character, not music or a second speaker.

```text
python scripts/voice_reference.py cut --film <film.json> --character cook --clip clips/first.mp4 --from 1 --to 3.5
```

The clip path is relative to the film folder. The script prints the words it heard and saves a numbered WAV. It never edits the manifest. Play the recording to the user and ask: **Is this the voice to use for this character?** If yes, add the field it printed to that character, for example:

```json
"voice": {"audio": "voices/cook_1.wav", "from": "First kitchen take, 1 to 3.5 seconds"}
```

Run `python scripts/voice_reference.py check --film <film.json> --character cook` to see the duration, size and transcript. Adding or changing the field or the recording reopens the sheets gate. Record a fresh sheets approval only after the user has listened. Ask before uploading the recording. Each scene referencing this character now sends that voice; update its prompt before quoting.

Krea publishes no audio reference limits. The model maker specifies WAV or MP3, 2–30 seconds and at most 15 MB per recording. A scene may send up to three distinct recordings, at most 30 seconds in total.

## What is not established

- How many scenes a sheet holds a face across has not been measured; our first film used one scene per character.
- Whether the generated speech matches the reference voice is unestablished. Nobody has listened to the trial yet; a transcript does not measure voice likeness.
