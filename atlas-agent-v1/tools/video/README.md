# Video toolkit

Makes Atlas's short pitch film: a narrated walk through the app, recorded live with a pointer and scrolling that move
like a person, then laid out with cards, captions and sound. The current film runs 1:45. A silent opening card sets
up the use case: a Montney completions engineer checking three new wells. The narration then covers:

- the map: layers, filters, the table and a well's details;
- Benchmarks, Snapshot and Compare;
- sharing a file;
- opening a peer's file from the Library.

Company names are swapped for made-up ones while recording, and the shared files are samples. Satellite imagery,
operator lists and account lists never appear on screen. AER and BCER data are for internal use, so ask before
showing the film outside Chirality.

## Files

| File | What it holds |
|---|---|
| `script.py` | The beats: narration, caption, and which take each one uses. Run it to check the length (limit 1:45). |
| `voice.py` | The narration, one WAV per spoken beat (Kokoro, voice `am_michael`, speed 1.1). `--voice <name>` picks another voice; `--samples` writes one line in every English voice to `out/voice_samples/`. |
| `motion.py` | The hand: aimed pointer moves (Fitts's law timing, minimum-jerk speed, a slight arc, overshoot and correction on long reaches, a rest before each click) and wheel scrolling in 60 Hz steps with a momentum curve. |
| `record.py` | The take: signs in off camera, runs each beat's page actions, and records the browser's screencast. The narration sets the pace, and loading waits are cut. |
| `layout.py` | The graphics in the app's fonts and colours: hook and end cards, one caption bar per beat, and the corner notice. |
| `sfx.py` | Synthesized effects (click, key, whoosh, zoom, chime) and the audio mix. |
| `compose.py` | The film: cards, the take with its close-ups, captions, sound, and the MP4. |
| `check.py` | Looks for real company names in the page text saved at each beat, and prints every match for a person to judge. Places such as Sunrise or Mica match too. |
| `serve.py` | The recording server on :8002. It uses a data copy, never the real database, and swaps company names (`anon.py`). |
| `config.py` | Paths and sizes. |

Work files go in `out/` (git-ignored). Large files live in the video home folder `~/atlas-video` (or
`ATLAS_VIDEO_HOME`):

- `data/`: a copy of `atlas-agent-v1/data`;
- `build/`: the frontend built for recording;
- `ffmpeg.exe`;
- `anon_map.json`: the made-up names, kept so they stay the same from take to take.

## Making the film

Run these from `atlas-agent-v1/`.

1. **Set up once.**
   - Copy `data/` to `~/atlas-video/data`. Copy it with Atlas stopped.
   - Add `data/sample/completion_stages_WA49366.csv`, the sample upload.
   - Put `ffmpeg.exe` in `~/atlas-video`.
   - Build the frontend:
     ```
     cd frontend && BUILD_PATH=~/atlas-video/build npx react-scripts build
     ```
   - Rebuild it after any frontend change.
2. **Edit the script** in `script.py`, then run `py tools/video/script.py`.
3. **Make the voice:** `C:/Users/ZaineAncheta/kvenv/Scripts/python.exe tools/video/voice.py`. Rerun it after any line
   changes.
4. **Start the server:** `py tools/video/serve.py`. Leave it running; it takes about a minute to start.
5. **Record:** `py tools/video/record.py`. It prints each beat's start and any missed controls ("MISS ..."). A page
   change can move a control; fix that beat's function in `record.py`.
6. **Draw the graphics:** `py tools/video/layout.py`. Rerun it after a caption or card changes.
7. **Check the layout** with `py tools/video/compose.py --sheet` (a frame every 2 s).
8. **Render** with `py tools/video/compose.py` (writes `~/Videos/atlas-pitch.mp4`), or add a path for another file.
9. **Check the film.** Run `py tools/video/check.py` and judge each match. Then play the film with sound.

A new beat needs three things:

- an entry in `script.BEATS`;
- a function in `record.py`'s `TAKES`;
- the graphics from `layout.py`, which picks up new captions by itself.
