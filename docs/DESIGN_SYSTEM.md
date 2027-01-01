# Design system

How the site at `site/` is drawn, and the rules a new part has to follow. The research behind it is in
[DESIGN_INTELLIGENCE.md](DESIGN_INTELLIGENCE.md); the checks are in [QA_REPORT.md](QA_REPORT.md).

## 1. The idea

An auditor's working paper. Ledgerline compares answers with an exact truth and shows its work, so the
site looks like the desk where that work is done: manila paper, black ink, a red pencil, an orange stamp.

Three rules follow from it.

1. **Real or absent.** A picture, a number or a name comes from the public record or from a file that a
   script wrote from it. There is no placeholder data, and nobody is quoted.
2. **Each colour has one job.** Orange is the verdict and the main button. Red pencil is "look here" and
   "this digit is wrong". Green is a tick. None of them is decoration. The live desk is an instrument with a scale: there, orange is also uid 16's
   line and the heat of a score, never a control.
3. **One object survives.** On the home page the same sheet stays on the desk from the first screen to
   the last. The words change round it.

## 2. Tokens

All tokens live in `site/app/globals.css`. Three blocks, in this order:

| Block | Holds | Rule |
|---|---|---|
| First and second | The legacy brand names, `--ink`, `--paper`, `--rule` … | Pinned by `tests/test_brand.py` against `ledgerline/brand.py`. Do not add to them |
| Third | `--color-*`, `--space-*`, `--fs-*`, easings, radii, shadows | New parts use these names only |

### Colour

| Token | Value | For |
|---|---|---|
| `--color-paper` / `-2` / `-3` | `#F5F1EA` / `#FFFDFA` / `#E9E4D9` | The page, a raised sheet, a quiet band |
| `--color-ink` | `#14110F` | Text, the header, the live desk |
| `--color-accent` | `#FC6B33` | The MATCH stamp and the main button, both with ink text |
| `--color-accent-text` | `#A83A00` | Orange words on paper |
| `--color-green` / `--color-error` | `#246E3A` / `#BE2323` | Right and wrong, always beside a tick, a cross or a word. The red is also the pencil |
| `--color-desk` / `-lit` / `-deep` | `#494A31` / `#5D5D40` / `#34361F` | The olive desk a sheet lies on |
| `--color-on-ink` / `-muted` | `#F2EEE6` / `#BBB7AF` | Text on the dark desk |

`npm run contrast` reads the file and checks the text pairs the pages use and the control borders. The colours of the lines on the
live desk are in `site/components/live/color.ts`; a miner keeps its colour in every chart, whatever its
rank. The story's own bars use ink, grey and a hatch, so that no miner wears the colour of the verdict.

### Type

Red Hat Display for headings, Red Hat Text for reading, Red Hat Mono for anything a machine wrote: a
hash, a field, a command, a time in a table. The three are self-hosted.

| Token | Size | For |
|---|---|---|
| `--fs-display` | 44 to 84 px | The one headline of the home page |
| `--fs-section` | 32 to 56 px | Section titles of the home page |
| `--fs-2xl` | 31 px | Section titles of every other page, under a 64 px page title |
| `--fs-title` | 20 to 26 px | A card or a step |
| `--fs-lead` | 18 to 22 px | The paragraph under a title |
| `--fs-md`, `-sm`, `-xs` | 16, 14, 13 px | Reading, notes, labels. Two exceptions, both figures: 12 px on the live desk, 11 px for the round numbers of the strip |

### Space

Steps of 2, 4, 8, 12, 16, 24, 40, 64 and 96 px. Sections are 120 px apart on a desktop, 80 px at 60rem and
56 px at 40rem. The gutter is 64, 24 and 16 px.

## 3. Layout

- The home page is a frame of at most 1440 px. Text columns stop near 60 characters.
- Two layouts carry the story. Above 60rem the text is on the left and the desk on the right. Below, the
  desk stays at the top of the screen and the text passes under it. A short, wide screen (a phone on its
  side) gets the two columns as well, so the page is never squeezed to a strip.
- The scene measures its own container, not the window, so the sheet keeps its proportions at every width.

## 4. Motion

Plain CSS transitions. The story, the run card and the round sheet each have one `IntersectionObserver`; the
tape fades an answer in with the Web Animations API. No motion library.

**How the story works.** `StoryBeats` writes the number of the last step that passed the reading line to
`data-step` on the section. The CSS has one position of the sheet per step and moves between them. React
renders nothing while you scroll, and nothing takes over the scroll.

| Movement | Says | Length |
|---|---|---|
| The sheet turns on its side | The miners received it sideways | `--dur-story`, 800 ms |
| The sheet comes closer | Two values are being compared | `--dur-story` |
| A pencil mark is drawn | Here is the value we mean | 420 ms |
| The stamp falls and settles | The recompute agreed | `--ease-stamp`, one small overshoot |
| A row lights up on the live desk | This answer has just been read from the log | 220 ms |

Rules:

- Only `transform`, `opacity` and the stroke of a small drawing move.
- A movement has a meaning that can be written in the table above, or it is removed.
- Nothing waits for a movement. Every link works from the first paint.
- **With reduced motion, without JavaScript and on paper** the finished state is shown: the whole page,
  all its marks, the stamp. The rule is at the end of `globals.css`; print rules are beside each part.

## 5. Components

| Component | What it is | States |
|---|---|---|
| `home/Story` | The sheet, its marks and five steps | Six steps, still, print |
| `home/StoryBeats` | Tells the story which step is being read | Renders nothing |
| `home/Close` | The last scene: the sheet, stamped | Still |
| `rounds/SheetHead`, `RoundHead`, `Results` | A round's page: the sheet or the stamp first, then the scores, then the hashes | Log not readable |
| `leaderboard/Leader` | The leader's row as one paper strip on the desk | Not drawn without data |
| `Stamp` | The one stamp: word, round, one border | Match, mismatch, not checked, not confirmed |
| `home/RunCard` | A verify run recorded on GitHub's machine | Still, replay |
| `live/LiveDesk` | The subnet now: clock, shares, skills, a round's answers | Loading, live, late, feed down, replay (starts when scrolling has been quiet for 150 ms) |
| `live/LongChart` | Every published round, with a range you can drag | Hover, keyboard, touch (a tapped value stays), empty range |
| `MatchStrip` | The verdict of each recent round | One tab stop, arrow keys; match, mismatch, not checked |
| `StatusChip` | The newest verdict in a line | The same three, and server down |
| `CommandBlock`, `CopyButton` | A command and its copy button | Idle, copied, refused |
| `DemoVideo` | The demo film in a dialog | Closed, open. The film is fetched when asked for |
| `SectionHead`, `PageHead` | Titles of every page | |

`site/lib/pencil.ts` draws the loops and underlines as fixed paths on the server. `site/lib/exhibit.ts` reads the worked
example and refuses a file with a missing or odd field at build time.

### Buttons

One filled orange button per screen. Anything else is an outlined button or an underlined link. Every
button and menu link is at least 44 px tall on a touch screen; links inside a sentence or a table are not.

## 6. Words

- Short sentences, present tense, no adjectives that cannot be checked.
- Say who runs a miner: "ours" or "not ours".
- "Drawn again from the seed", not "the image the miners saw": the pixels can differ slightly.
- A record of an old round carries its number. "Now" is used only for live data.
- A number that changes is read from data; it is not typed into a sentence.

## 7. Adding a part

1. Name the question it answers. If the page answers it already, stop.
2. Use the third token block and the components above.
3. Draw every state: loading, empty, failed, still.
4. Look at it at 1440, 1024, 768 and 390 px, with a keyboard, with reduced motion and on paper.
5. Run the gates: `npx vitest run`, `npx tsc --noEmit`, `npm run contrast`, `npm run build`,
   `node scripts/js-budget.mjs index 155`.
