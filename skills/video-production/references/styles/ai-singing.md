# Style Module: AI Singing / Story Song Ad (`--style ai-singing`)

A sung video sales letter (1–5 min) over any visual style (load `pixar-3d.md`, `photoreal.md`, `claymation.md`, or `medical-cgi.md` for sheets, stills and clips; `ai-singing` is the audio/timing format, not the visual style). The chosen song take is the timing spine: picture is cut to it, it is never sped up or stretched, and only its silent head may be trimmed.

## 1. Lyrics

1. **Real song craft, never prose:** rhymed couplets (4–10 words a line, one visual beat = 2–4 s), steady meter, one refrain that returns 2–4 times and flips meaning at the payoff (if the client supplies locked lyrics or a finished song take, follow their words and skip Suno).
2. **Write lines a picture can show.** Every line becomes a shot that pictures it literally ("before the kettle's boiled" → the kettle on the hob, not Jo looking sad). A line with two ideas becomes two shots, so write lines that hold one idea where you can.
3. **The hook is the brief's hook.** The first 3–5 s decide whether anyone watches: take the opening the brief asks for, picture it literally, motion in the first second, no one introducing themselves to camera (if the brief itself asks for a talking-to-camera opener, flag it in **Open questions** with a literal-action alternative).
4. **Before/after arc** locked in `PROJECT_STATE.json` before any still, so the picture follows the product logic.
5. **Check:** `python3 <skill-dir>/scripts/song.py lyrics video-N/song/lyrics-hook-1.txt --video video-N` flags lines too long or short for a shot and writes the lead lines to `voiceover/script.md`.

## 2. Suno: one main take, hook variants by Edit lyrics (or fresh take fallback)

Hook 1 is the main song. When the brief asks for multiple hooks, first try making Hooks 2 and 3 in Suno with **Edit → Edit lyrics (replace section) on the hook lines only**, so the body is sung the same way and the edit can be cloned (skip if the brief asks for 1 hook only). **Fallback:** Suno's Edit lyrics feature is sometimes buggy (garbles words or messes up the vocal); if it fails after a couple of tries, generate a fresh full-song take for that hook using the full lyrics with the swapped opening — `fc_hooks.py clone` still aligns the body by word timestamps.

Give the user, in this order, each in its own fenced copy box (and save them in `video-N/song/`):

1. **Style** (`style.txt`): short positive keywords matching the brief's voice/accent/genre, never section structure, never a real artist. Name the accent of the brand's market (Suno drifts American otherwise): `northern English accent`, `Australian accent`, `soft Irish accent`.
   ```text
   theatrical pop-rock, Broadway storytelling, 104 BPM, expressive mature female vocal, Australian accent, conversational talk-singing verses, belted choruses, driving piano, strings, punchy drums, vocals at 00:00, tight ending
   ```
2. **Hook 1 lyrics, the whole song** (`lyrics-hook-1.txt`): plain `[Verse]`, `[Chorus]`, `[Outro]`, `[End]` tags only; no `{music cues}` or `(backing answers)`; spell the brand name phonetically if Suno mispronounces it.
3. **Then, once hook 1 is chosen: only the hook 2 and hook 3 opening lines** (`lyrics-hook-2.txt`, `lyrics-hook-3.txt`), each labelled with the hook-1 lines it replaces (only send full lyrics for hook 2/3 if Suno's Edit lyrics bugs out and you fall back to a fresh generation).

**The client's own song or lyrics.** A take the client supplies goes straight to `song/takes/hook-1.*`: skip Suno and go on to §3 and §4. Lyrics the client has locked are sung as written: `song.py lyrics` will flag long lines, so plan two shots on a long line instead of rewriting it.

Save the chosen takes as `video-N/song/takes/hook-1.mp3` (or `.wav`; and `hook-2.*`, `hook-3.*`). Check the take's total runtime against the brief's target duration before timing shots — if it runs far over target, flag it before planning.

**Size shared body clips to the longest hook (`max(H1, H2, H3)`):** transcribe all locked takes (`transcribe --vocals`) before generating clips. When `hook-2.words.json` / `hook-3.words.json` are present in `song/takes/`, `prompts.py` automatically aligns every body shot across all hooks and sizes each clip from `max(slot_H1, slot_H2, slot_H3) + 2 s`, so a shot that needs 4 s in H1/H3 and 6 s in H2 is generated at 6 s once and reused cleanly across all three hooks without remakes or slow-downs.

## 3. Check the take before planning on it

Suno drops lines, half-sings them and repeats phrases. Catch it before shots are timed:

```bash
transcribe --vocals video-N/song/takes/hook-1.mp3          # writes hook-1.vocals.wav + hook-1.words.json
python3 <skill-dir>/scripts/song.py check video-N --take hook-1
```

`check` lists each lyric line as DROPPED, PARTLY sung, or with EXTRA words (and when). Always verify every hook take's **first 10 s** and any **quiet spoken breaks** (run faster-whisper fallback where vocal-stem Parakeet drops soft speech/bridges). Fix a bad line with Suno's phrase-level edit (replace that section) rather than a new song, then check again. Report what you found and what you changed.

**Silent head / intro trim:** by default for short-form sung ads, trim any `>0.5 s` instrumental intro off the start of Suno tracks so the first vocal hook lands within `0.2–0.3 s` (instant scroll-stop). Record the trim (`song_trim` in `PROJECT_STATE.json`, a dated line in `AGENTS.md`); PLAN times stay in take time, and every edit position is PLAN time minus the trim.

## 4. Time every shot from the sung onsets

Cuts land where the voice comes in, one frame early, measured on the vocal stem: never on brief times or a guess.

```bash
python3 <skill-dir>/scripts/song.py onsets video-N --take hook-1            # table: planned vs sung start
python3 <skill-dir>/scripts/song.py onsets video-N --take hook-1 --write    # rewrite PLAN.md's Time column (backs up PLAN.md)
```

`--first 15c=foam` names the first sung word when the row's lyric starts mid-phrase; `--pin 1f=7.07` holds a hand-set time; instrumental rows start where the voice stops. Re-run after any shot is added, split or merged.

**Music map (optional).** `song.py map video-N --take hook-1` asks Gemini (through `agy`) to listen and writes `song/music-map-hook-1.md`: sections, instrumental gaps, drops, the climax. Use it to place reveals, transitions and the end card on the music; it never replaces `onsets` for cut times. Skip it when `agy` is not installed.

## 5. Pictures

- **One literal idea per shot, cut every 2–4 s,** following `pixar-3d.md` for sheets, references and clips. Instrumental gaps get a picture that moves (a reveal wipe, a camera drift), never a frozen still.
- **On-camera singing: about 5–15% of clips,** in Flow with the line quoted in the clip (`pixar-3d.md` §4, `says=(who, line, "sings")` in the spec). Pick the lines that land a turn: the friend's verdict, the product reveal, the last line. The clip's own voice is muted in the edit; its in-point is moved so the mouth moves on the song's word (`make.py speech` says where each line starts).
- **Audio-driven lip-sync (fallback, on request):** when the user wants a mouth locked to the song itself, cut the song slices with `song.py slice video-N 14 38-39` and route still + sheet + slice to a lip-sync model via `elevenlabs-creative` (credits need the user's yes).

## 6. Edit, hooks and captions

- **Labeled FilmCraft still-animatic before clip spend (default gate on 40+ shot ads):** once stills pass QA, run `filmcraft-edit`'s `fc_hooks.py animatic --trim <song_trim>` (each still on its exact sung cut with its shot number top-left) so the user can scrub pacing and verify every still matches what's sung before paying for 1080p clips. (`make.py animatic --trim <song_trim>` renders a quick MP4 preview.)
- **Hook 1** is built in FilmCraft from the 1080p finals over the full take on A1 (`filmcraft-edit`). Never run silence removal on a song ad.
- **Hooks 2 and 3:** `fc_hooks.py clone video-N --take hook-2 --opening edit/open-2.json` puts hook 1's body on the new take, moving every cut onto the same sung word and keeping each clip at 100% speed. Re-run after every hook-1 change.
- **Captions** (`captions-filmcraft`) are timed on each take's vocal stem and use the lyric sheet's lead lines.
