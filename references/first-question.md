# First question: how should keepers be rendered for this film?

At the start of every new film, before writing the brief, ask the user one question. Use the question tool if available: “For this film, which resolution do you want, and should we finish your picked draft or make a new take?” Offer all five choices with their costs. Finishing preserves the picked draft. A new take uses the same prompt but gives a different shot.

These estimates are per second, from the dated quotes in `route-and-model.md`. The 480p draft is paid separately. Every keeper needs its own quote; prices change.

| Keeper | What the user gets | Compute units per second |
|---|---|---|
| Finish at 1080p | Same take | 421.2 (two finishes charged on 2026-12-06: 2,106 for 5 s, 2,527.20 for 6 s) |
| Finish at 4K | Same take | About 676.8, never charged here (the price check gave 3,384, which covers 5 s) |
| New at 480p | Different take | About 76.07 at the 480p rate |
| New at 720p | Different take | About 171.2 |
| New at 1080p | Different take | About 421.2 (one quote, 2026-12-03); get a fresh quote |

**The price check for a finish covers five seconds, whatever the draft's length.** A 5 s draft and a 6 s draft were both quoted 2,106 units at 1080p; the 6 s one was charged 2,527.20. So multiply by the scene's seconds: a 10 s scene finished at 1080p costs about 4,212 units, though its quote says 2,106. `scene_job.py quote --from-take` prints the expected charge; tell the user that figure.

Never choose for the user or reuse another film's answer. If they do not choose, wait before writing the brief.

Record the answer in `brief.md` and in `film.json` under `keeper`: `mode` (`finish-draft` or `new-take`), `resolution` (write `4k` for 4K), and `asked` (who answered, when, and their words). Changing any of these reopens the brief gate.
