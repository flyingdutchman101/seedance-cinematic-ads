# The edit

The film is finished here. Fill `edit-plan.md` from the delivered clips.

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
