# Lighting styles

Light is what makes generated footage read as a film. This file is the menu, the block for each style, and how to use them.

## What this rests on

- **Awards.** Of 34 films that won the Oscar, the ASC award or the BAFTA for cinematography for film years 2006 to 2025, 17 used natural or motivated light, 7 stylised colour, 5 black-and-white and 3 simulated light. The lists are sourced; the classification is mostly from memory (`research/winners_lighting.md`). Awards show what cinematographers admire, not what viewers respond to.
- **Viewers.** The little research there is says bright, soft light reads as calm and trustworthy, and dark, high-contrast light as tense. Nothing links a lighting style to how well an ad works. Choose light for the mood a scene needs.
- **Our clips.** Naming one source, its side and what falls to shadow gave directional light where "flat overhead panels" gave flat light (F13, and the office-scene take of 4 Dec).

**Each style has been generated once** as a five-second 480p draft of the same scene without a location plate (4 Dec 2026, findings F29 to F31). `window-side` and `screen` were also seen in one earlier ten-second take with a plate. One or two takes prove little: the status under each heading says what that take gave. None has been tested with a plate lit to match.

## Rules for every style

1. **Light the face first.** Say which side the light comes from, how far it wraps, and how many stops darker the other side is. Both eyes stay visible.
2. **The face is the brightest thing in the frame,** unless the style says otherwise (`backlit-window`).
3. **The background is darker than the face** by a stated amount.
4. **Never name a source that must stay unseen** (F17). Describe what the light does. Name a window or a lamp only when it may be in the picture. The linter warns.
5. **One light logic per scene.** A second source arrives only on a named action: a screen lights up, a lamp is switched on.
6. **The plate is lit the same way** (F20). Then the reference line says "layout, materials and light".
7. **Sides and stops, not adjectives.**

## The styles

The id goes in `film.json` as the location's `light`. The block replaces a scene's LIGHTING block; fill the slots.

### `window-side` · soft side light — two takes: side light yes, dark room no

For pressure, offices, homes; one person who needs something.

```text
Soft daylight reaches <Name> from <frame left|frame right>, at about head height. It lights that side of the face, both eyes and the near shoulder, and wraps as far as the nose. There is no fill light: the other side of the face is about two stops darker, with detail still visible. The room behind is a stop and a half darker than the lit side of the face and falls darker with distance. The light is neutral to slightly cool. Nothing that emits light is visible in frame. No light from behind, no top light, no even ambient brightness.
```

Risk: the model draws a window. Keep the word out of the whole prompt; with it gone, none was drawn. Without a plate the room stayed as bright as the face: the darker background has to come from the plate.

### `overcast` · soft grey daylight — one take: as described, and flat

For exteriors, cars, balconies; calm endings.

```text
Soft grey daylight from a broad area above and in front of <Name>. Shadows are soft and open: a gentle shadow under the brow and chin, the far side of the face about one stop darker. No hard shadow edges anywhere. The background is at a similar level but cooler, less saturated and out of focus, so <Name> separates by colour and focus, not by brightness. No sun, no flare.
```

Risk: reads flat. The separation has to come from wardrobe, focus and a duller background.

### `low-sun` · hard warm sun — one take: warm and directional, shadow edges soft

For mornings, optimism, a final image.

```text
Hard, warm sunlight from low on <side>, about fifteen degrees above the horizon. It lights that side of the face and draws a clear shadow edge down the nose and across the wall behind. The shadow side is two to three stops darker and slightly cool. Long shadows on every surface. A thin warm edge on the hair. Highlights keep their detail. No flare, no haze, no shafts of light.
```

Risk: sunbeams, flare and squinting appear unasked (none did in the one take). The hard shadow edge on the wall did not appear.

### `lamps-in-frame` · warm pools — one take: as described, the strongest mood of the seven

For evenings, homes, late work.

```text
The only light comes from one lamp that is visible in frame: a <desk lamp with a fabric shade> on <side>. Its warm light falls off quickly. <Name>'s face, about a metre from it, is lit on the lamp side; the far side is three stops darker with detail still visible. Beyond the lamp's reach the room is near black but readable. The shade is bright without burning out. No other light.
```

Risk: the face goes too dark for the mouth to read; skin turns orange.

### `screen` · light from a screen — two takes: the glow yes, a dark room no

For a message arriving or a number being read. Usually the second source of a scene.

```text
<Name>'s face is lit from in front and slightly below by a screen whose face is never visible: a small, soft, cool-white light on the chin, lips, nose and under the brow, with both eyes catching it. It comes up at the moment <the action that brings it>, not before. The room is three stops darker and neutral in colour.
```

Risk: it arrives early (it did on 4 Dec). Tie it to an action and say "not before". As the only source it failed: the room stayed evenly lit, and the light from below made her look threatening. Use it as a second light.

### `backlit-window` · a bright window behind — one take: as described, the best separation of the seven

For calm, reflective beats.

```text
A bright window is visible behind <Name> on <side>; its blinds and the sky keep their detail and are not pure white. <Name> is in open shade: the face is lit softly by daylight returning from the room, about one stop darker than the window, with both eyes readable. A thin bright edge runs along the hair and the shoulder. The wall beside the window falls to mid grey.
```

Risk: the face falls to silhouette. Here the window may be the brightest thing in frame; the face must still read.

### `two-colour` · cool daylight and one warm lamp — one take: two colours in the room, little warm light on the face

For interiors at dusk; one colour moment per film.

```text
Two sources of different colour. Cool blue-grey daylight from <side> lights one side of <Name>'s face and the background. One warm lamp, visible in frame on the other side, lights the other cheek and the hands. Where the two meet, skin stays natural. The warm light reaches no further than <Name>; everything beyond is cool and a stop and a half darker.
```

Risk: colour casts on skin and teeth. Keep the brand's colour out of the light. The lamp has to stand close to the face, or its light does not reach it.

### Black-and-white

A decision for the grade, not for generation. Generate in `window-side` or `lamps-in-frame` with the shadow side three stops under and wardrobe in clearly different tones, then convert. Not for a film whose overlays carry meaning by colour.

## Using a style in a film

1. **One family per film.** Rooms differ in their source; the contrast and the colour logic stay the same. Write the family and its numbers in `creative.md` and in the manifest's `style`.
2. **Give the film a light arc.** Two states of the same style, changing at the story's turn and nowhere else. For tension then relief: tense is two stops on the shadow side and two on the background; relief is one and one, slightly warmer. If one generated scene holds both halves, the change has to be motivated inside it (a screen comes up) or made in the grade.
3. **Light the plate first** (`locations-and-plates.md`). A still costs about 26 units; a video draft about 761.
4. **Paste the block, fill the slots, then search the whole prompt** for any other mention of a light source and remove it.
5. **Judge a draft on light alone,** with `review_clip.py`'s brightness lines beside the frames:
   - Is the face the brightest part of the frame?
   - Is the shadow side dark but readable?
   - Is every visible light source one the block allows?
   - Is the light the same across the cuts?
   - Do both eyes carry a small reflection?
   - Did a second source arrive on its action?
6. **Finish in the grade:** match black level and white balance across scenes, one grade, one grain layer.

The stop values are starting points from one take, not measured targets.
