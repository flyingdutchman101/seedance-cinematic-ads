# Writing a clip prompt

This file is for the text-only route: one prompt makes one five-second clip, and nothing matches between clips. For a film whose people and places must stay the same, use the scene route and `scene-prompts.md`. Model behaviour is in `route-and-model.md`.

## The template

```
<One sentence: who, where, what happens, in what kind of film.>

Audio policy: only the natural sounds described below, at a low constant level. No music, background music, score, instrumental, melody, synth, ambient pad, drone, swelling tone or musical sting at any moment.

<The look bible, pasted unchanged: Look / Palette / Light / Camera / World.>

<Name> (<age, skin with its texture, three or four facial details, hair, clothing with one worn detail>).

One continuous shot, no cuts. <Size>, <angle>, <lens in mm>, <locked off, or the one move with its speed and what starts it>.

0-5s: <What happens, in order, as physical facts: the pressure from the place, the small action of the body or object, the motif.>
Final frame: <what the last second and a half holds, and where the empty space is>.

Audio: <one ambience>, <one physical sound on the action>. No music.
No subtitles, no on-screen text, no logos, no watermark.
```

Why each part is there:

- **The opening sentence** is what ByteDance calls the one-sentence summary: subject, place, event and kind of film, before any detail.
- **The audio policy sits at the top and is echoed at the bottom** because music appearing despite "no music" is a documented failure, and that is ByteDance's own workaround.
- **The look bible is pasted, never paraphrased.** Identical words are the only thing shared between clips.
- **The person is described once, in brackets after a name,** then referred to by name. Leave the description out of a clip where the face is not seen; describe the silhouette and wardrobe instead.
- **"One continuous shot, no cuts"** because the model otherwise cuts freely.
- **The final frame** is what the model steers toward and what the edit holds on.

## Variations

A two-beat clip, for an action and its reaction that must share a face. Whole seconds, starting at 0 and ending at 5:

```
0-3s: Medium shot, locked off. <Name> reads the letter at the table; her thumb stops moving on the paper's edge.
3-5s: Cut to a close-up of <Name> in the same light. Her eyes lift from the page and hold on the window.
Final frame: the close-up, her eyes still on the window.
```

A spoken line. One short line is all a clip has room for; keep delivery notes out of the line itself:

```
<Name> speaks natural American English in a low morning voice.
<Name>'s line (relieved): {Okay. Now we can start.}
```

## A worked film: fifteen seconds for a coffee roaster

Illustrative, not a formula. The brand, the pack and the line arrive in the edit over the last frame.

**Anchors.** Emotion: the minute before the house wakes belongs to her. Object: a chipped enamel mug. Motif: steam crossing the window light. Turn: the first sip stops her. Final image: her profile with eyes closed, steam rising through the light, the window empty beside her.
**Arc.** One peak moment. **Structure.** One face, once: a back in clip 1, no person in clip 2, the face in clip 3.

### Clip 1: the want

```text
A woman waits for a kettle in a small cold kitchen at first light, a quiet observational film scene.

Audio policy: only the natural sounds described below, at a low constant level. No music, background music, score, instrumental, melody, synth, ambient pad, drone, swelling tone or musical sting at any moment.

Look: 35mm film look, fine grain, shallow depth of field.
Palette: grey-blue shadows, pale gold only where the window light lands, dark brown wood; no green.
Light: one window at frame left, low first daylight, soft, the only source; no lamps on; the far side of the room falls to shadow.
Camera: 35 to 50mm lenses; locked off or one slow move.
World: winter, just after sunrise, a small lived-in kitchen; real-time motion, no slow motion.

A woman in her forties stands with her back to the camera at a worn wooden counter. Grey wool cardigan with a frayed cuff, dark hair twisted up and held with a pencil, loose strands at the neck. Her face is not seen.

One continuous shot, no cuts. Wide shot from the doorway at seated height, 35mm, locked off.

0-5s: She shifts her weight from one foot to the other and drums two fingers on the counter. Her breath shows faintly in the cold air. The kettle on the hob begins to tick, and she goes still.
Final frame: she stands motionless, and a first thin thread of steam rises from the kettle spout into the window light at frame left.

Audio: quiet room tone, two finger taps on wood, the kettle ticking as it heats. No music.
No subtitles, no on-screen text, no logos, no watermark.
```

The three details: the cold (breath in the air), the body (weight shift, fingers), the motif arriving (steam into the light). The camera is still because nothing has changed yet.

### Clip 2: the object

```text
Hot water meets ground coffee in a paper filter at first light, a macro film insert.

Audio policy: only the natural sounds described below, at a low constant level. No music, background music, score, instrumental, melody, synth, ambient pad, drone, swelling tone or musical sting at any moment.

Look: 35mm film look, fine grain, shallow depth of field.
Palette: grey-blue shadows, pale gold only where the window light lands, dark brown wood; no green.
Light: one window at frame left, low first daylight, soft, the only source; no lamps on; the far side of the room falls to shadow.
Camera: 35 to 50mm lenses; locked off or one slow move.
World: winter, just after sunrise, a small lived-in kitchen; real-time motion, no slow motion.

A ceramic dripper with a paper filter sits on a chipped white enamel mug on the worn wooden counter. No hands and no person in frame.

One continuous shot, no cuts. Macro close-up at counter height, 100mm, locked off.

0-5s: A thin stream from a kettle spout at the top edge of the frame lands on the dry grounds. The grounds darken, swell and dome upward, and small bubbles break on the surface. Steam lifts off the dome and drifts left to right through the band of window light.
Final frame: the stream has stopped, the swollen grounds settle slightly, and steam still crosses the light.

Audio: quiet room tone, a soft steady hiss as the stream lands. No music.
No subtitles, no on-screen text, no logos, no watermark.
```

The action is written as its consequences (darken, swell, dome, bubbles), which gives the model physics to render and gives the reviewer a chain to check. The mug is plain: the real pack is a separate clip in the edit. If the audio comes back with bubbling artifacts, remove the hiss from the audio line and add the sound in the edit.

### Clip 3: the turn and the final image

```text
A woman takes the first sip of coffee at a kitchen window at first light and goes still, a quiet observational film scene.

Audio policy: only the natural sounds described below, at a low constant level. No music, background music, score, instrumental, melody, synth, ambient pad, drone, swelling tone or musical sting at any moment.

Look: 35mm film look, fine grain, shallow depth of field.
Palette: grey-blue shadows, pale gold only where the window light lands, dark brown wood; no green.
Light: one window at frame left, low first daylight, soft, the only source; no lamps on; the far side of the room falls to shadow.
Camera: 35 to 50mm lenses; locked off or one slow move.
World: winter, just after sunrise, a small lived-in kitchen; real-time motion, no slow motion.

<Mara> (a woman in her forties, olive skin with natural texture and visible pores, faint lines at the eyes, a small scar through one eyebrow, normal human eyes, dark hair twisted up and held with a pencil, grey wool cardigan with a frayed cuff).

One continuous shot, no cuts. Medium close-up in profile at eye level, 85mm. <Mara> is in the left third of the frame facing the window; the right two thirds are the pale, empty window. The camera is locked off until her eyes close, then makes one slow push-in.

0-5s: <Mara> lifts a chipped white enamel mug by its handle with one hand and takes one sip. She lowers the mug below the frame. Her eyes close, her shoulders drop, and she lets out one long breath through her nose. Steam from the mug below the frame rises past her face through the window light.
Final frame: her profile is still, eyes closed, mouth relaxed, steam crossing the light, and the right two thirds of the frame are empty pale window.

Audio: quiet room tone, one soft sip, one long breath out. No music.
No subtitles, no on-screen text, no logos, no watermark.
```

This is the only clip that shows her face, so nothing has to match it. The move has a reason: it starts when her eyes close. The emotion is three cues on the body (eyes, shoulders, breath). The hand holds the mug by the handle and leaves the frame after the sip, because fingers held at a face have glowed before (F8). The empty window is where the edit puts the pack, the line and the logo, after checking the real frame.

Check the three with the linter from the skill directory: `python scripts/lint_prompt.py references/clip-prompts.md`.

## Before sending a text-only clip

Clear every linter ERROR and read every WARN. Then read the prompt once against what the linter cannot judge:

1. **Does this shot have a job?** It changes the emotion, advances the action or raises the pressure.
2. **Are the three details there and physical?**
3. **Does the camera move for a reason that happens in the clip?**
4. **Is everything in the prompt inside this clip?** (F5)
5. **Does the final frame have the last second and a half to itself?** (F10)
6. **Is the look bible identical, character for character, to the other clips?**
7. **Does anything depend on matching another clip?** If so, use the scene route.
8. **Does anything depend on readable text, a logo or a real product?** Move it to the edit.
9. **Is every claim real?**
