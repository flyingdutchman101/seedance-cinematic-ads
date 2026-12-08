# Locations and plates

A plate is an empty picture of the place. It tells the model the layout, the materials and the light, so it stops inventing the rest of the room. The prompt specifies the camera, but the plate often pulls the take back to its own viewpoint. Match the plate to the planned camera.

## What the model does with a plate

- **It copies the plate's composition and props** even when told the plate does not control the camera (F19). Anything in the plate's foreground turns up on screen.
- **When the written light and the plate's light disagree, one wins and the other is lost.** On the one take where they disagreed the written light won and the plate's furniture disappeared (F20). So the plate is lit the way the scene will be lit.

Plan a plate per camera position, not one universal view per room. Use one `locations[]` entry per camera setup: for example `id: bench_wide` and `id: bench_reverse`, each with its own `plate` (as well as the usual description and light). Bind `location:bench_wide` or `location:bench_reverse` in the matching scene’s `references`. These are ordinary location IDs; there is no separate `setup_id` field. Match the fixed landmarks, time and light; change the camera height, side and foreground to the intended frame. Attach the matching plate to that setup. Describe only what should appear: *a clear stretch of plaster above the bench* rather than listing items to remove. Inspect the pixels; a negative list can introduce the very prop it names.

## 1. Scout

Collect real photos of comparable places and study the layout and the practical light. Borrow cues; never use a source photo as the plate.

## 2. Make the plate

Image model: Seedream 5.5 on Krea, 16:9, at least 1920 x 1080. Rules:

- **No people,** no reflections of people, no silhouettes.
- **Nothing readable:** no text, logos, lit screens or interfaces.
- **Three-quarter view so two walls show.** A head-on view hides half the room.
- **A clean foreground.** No desk, monitor, phone or keyboard near the camera unless every shot should contain it.
- **Lit in the scene's lighting style,** with the same side, contrast and colour the LIGHTING block will state.
- **Nothing random:** no drinks cans, posters or clutter that could become a prop.

```text
An empty <place>, photographed as a location reference. <The room, object by object: walls, floor, ceiling, furniture, door, what is on the far wall>. Three-quarter view from <where>, so that two walls are visible; the foreground is clear floor. <The light, taken from the lighting style: where it comes from, what it reaches, what falls darker and by how much, its colour>. Photographed on a full-frame camera with a 35 mm lens, honest exposure, fine grain. No people. Unlettered surfaces, clear air, soft shadow edges.
```

Make two takes, pick one, and keep the other as an alternate. To keep a room across versions, attach the earlier plate as a style image at 0.5 to 0.7.

Write the filled prompt to `prompts/plates/<id>.txt` in the film folder. Include the words “no people”. The `creative` gate must pass. Omit `plate_style` from the location for a text-only plate (remove the template example). To use an earlier plate, set `"plate_style": {"image": "plates/earlier.png", "strength": 0.6}`. Use a film-relative file and 0.3 to 1.0, at most two decimals. Adding or removing a style image, editing its contents, or changing its path or strength reopens the creative gate. Show the change to the user and record their fresh creative approval before uploading or quoting.

From the skill folder, set `DSHPROXY_ROOT` to the DSHProxy checkout. Ask before uploading a style image and before sending the prompt for a quote. Run the first two commands. Show the user the prompt, any style image, size, take number, quoted units and balance. Wait for their yes to that charge before the remaining commands. Replace `N` with the quoted take number.

```text
python scripts/image_job.py upload --film <film.json> --plate <id>
python scripts/image_job.py quote --film <film.json> --plate <id>
python scripts/image_job.py approve --film <film.json> --plate <id> --take N --by "<who, when, their words>"
python scripts/image_job.py submit --film <film.json> --plate <id> --take N
python scripts/image_job.py collect --film <film.json> --plate <id> --take N
```

Collect again if still running. If the send is uncertain, check Krea history with the user; never resend it. Inspect `plates/<id>_take<N>.png` before quoting another take. The default seed changes with each take. For a deliberate seed, use `quote --seed N`.

Without DSHProxy's image command, use Seedream 5.5 in the Krea web app. Paste the same prompt, choose 1920 x 1080 and a distinct seed per take. Ask before attaching the optional style image, use the chosen strength, and show the price before asking to generate. Save under a new name and review at the same gate.

## 2a. Design the place as a film set

Light is half of a film look; the other half is what the light falls on. Because the model copies the plate (F19), the plate is the set: design it before it is generated. None of the points below has been generated and compared yet; they are standard production design, written as things a plate prompt can state.

- **Depth in three layers.** Something near and soft at one edge of frame, the place where the person will stand, and a background that goes on behind them: a doorway into another room, a corridor, a far wall. A flat wall straight behind the face is what makes a frame look like a webcam. Anything in the near layer will be in every shot, so choose it on purpose.
- **A background darker than the person, with one small bright thing in it:** a lamp, a lit doorway, a far window. It gives the eye depth and separates the head from the wall.
- **Surfaces that take light.** Wood, fabric, brick, brushed metal, glass with something behind it. Large plain white walls bounce light everywhere and flatten the face. Name the material and its wear: scuffed, sun-faded, chipped at the corner.
- **A narrow palette.** Two or three colours for the room, chosen against the wardrobe so the person separates by colour. Keep the brand's colour out of the room if the overlays use it to mean something.
- **A place that belongs to this person.** Three or four objects that say who lives or works here, placed where they will be out of focus. Ordinary, used, slightly untidy; nothing that looks arranged for a photograph.
- **Windows that shape light:** half-closed blinds, a sheer curtain, a frame that breaks the light into areas. The view outside pale and soft.
- **A quiet area for the overlay:** mid-toned or dark, without detail, in the part of the frame the edit needs.
- **One weather and one time of day** for the film, unless the story moves.

Add these to the plate prompt as plain description, between the object list and the light. Then check the result as before: no people, nothing readable, the foreground as intended.

Changing a plate changes the film. When the brief says the film stays as it is, ask the user before redesigning a location.

A film may also be made without plates, for a lighting rehearsal or a single test: the room is then written in the prompt and comes out different every time. Say why in the manifest's `no_plates_reason`.

## 3. Relight an existing plate

When the room is right and only the light is wrong, keep the room:

```text
The same <place> as the attached image: the same layout, the same furniture, the same materials and the same camera position, with no people. Change only the light. <The new light: source side, what it reaches, how the room falls off, colour. Describe the light on the existing surfaces.> No people. Keep the unlettered surfaces and the existing furnishings.
```

Style image: the current plate at 0.7. Check the result against the old plate object by object.

A plate can also be regraded locally (darker, with a fall-off toward one side) when no image model is at hand. That changes exposure, not the direction of the shadows, so record it as such in the manifest and expect less from it.

## 4. Check and record

For each location in `film.json`:

- `plate`: the file. The gate checks that it exists and is 16:9.
- `light`: the lighting style of the scene, one of the ids in `lighting-styles.md`.
- `plate_matches_light`: `true` only when you have looked at the plate and its light is the scene's light.
- `light_exception`: if it does not match and the user accepts that, their reason, in their words.

Look at each plate and answer: no people; nothing readable; two walls; clean foreground; the light as written; the space the overlay needs is empty. Build a board of all plates and ✋ ask the user. Record the `plates` approval.

## 5. How the plate is used in a scene

```text
@Image2 — location reference: <what is in the room, object by object>. Use it for layout, materials and light, 100% match. It does not control camera angle or framing.
```

The object list matters: on the 4 Dec take the room was replaced by a plain wall, and a list gives the review something to check against.
