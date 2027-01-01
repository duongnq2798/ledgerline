# Design intelligence

What we learned before rebuilding the site's home page (1 January 2027), and what we decided to use.
The result is described in [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) and checked in [QA_REPORT.md](QA_REPORT.md).

## 1. The project

Ledgerline is a Bittensor testnet subnet (netuid 697) that turns invoices and receipts into JSON. The
validator draws every page from data it already holds, so each answer is compared with an exact truth,
and every round is published so that anyone can recompute it.

- **Who comes.** People who run or judge subnets, and people who want to run a miner. Both ask the same
  first question: can I check this?
- **What the site must do.** Show that the scores can be recomputed, then lead to one of two actions:
  run a miner, or recompute a round.
- **What it had.** A real product: a live desk fed by public round logs, a page per round, an in-browser
  scorer, an upload page, docs. Also a home page that explained the mechanism in panels, told the same
  results in three places, and showed its strongest material, the documents themselves, only as a thumbnail.

## 2. The existing architecture

| Part | What it is | Kept |
|---|---|---|
| Framework | Next 16, React 19, server components, static pages revalidated every minute | Yes |
| Styling | CSS modules over the tokens in `site/app/globals.css`; no UI library | Yes |
| Type | Red Hat Display, Text and Mono, self-hosted by `next/font` | Yes |
| Data | Public round logs read on the server, plus committed JSON that scripts write | Yes, extended |
| Runtime dependencies | `next`, `react`, `react-dom`, `marked` | Yes, none added |
| Safety | Content Security Policy for this origin only, no analytics, no cookies, no third-party requests | Yes |
| Gates | vitest, TypeScript, a contrast script, a JavaScript budget, Python tests for the data scripts | Yes, extended |

Measured on the old live home page: 11,002 px tall on a desktop and 18,435 px on a phone, 153.1 KB of
gzipped JavaScript, largest paint at 928 ms (desktop) and 3,200 ms (phone width, CPU slowed four times),
no layout shift.

## 3. The references, one by one

Every repository was opened and its source or documentation read. None is installed: nothing it does here
is worth its weight, and the best ideas are a few lines of CSS or SVG.

### Integrate: what the browser already gives

| Technique | Used for |
|---|---|
| `position: sticky` | The desk stays while the text passes. No scroll hijacking |
| `IntersectionObserver` | Tells the scene which step is in the middle of the screen |
| CSS transitions on `transform` and `opacity` | The camera over the page |
| CSS `linear()` easing | The one small overshoot, when the stamp lands |
| Container query units | The sheet keeps its proportions to the desk at every width |

CSS scroll-driven animation and View Transitions were studied as well. Both work in current engines; the
scene does not need them, because a step is a state and not a position.

### Adapt: an idea taken, the code our own

| Repository | Licence | What we took |
|---|---|---|
| [rough-notation](https://github.com/rough-stuff/rough-notation) | MIT | A pencil mark is two strokes that do not quite meet. Ours are fixed paths, drawn on the server, so they exist without JavaScript and turn with the page |
| [LineHoverStyles](https://github.com/codrops/LineHoverStyles) | MIT | `pathLength="1"`, so a stroke can be drawn without measuring it |
| [torph](https://github.com/lochie/torph) | MIT | How a stamp falls, hits and settles; marking only the wrong characters of a value |
| [typewriterjs](https://github.com/tameemsafi/typewriterjs) | MIT | Keep the space of the longest text, so nothing moves. Not the typing |
| [cinetic](https://github.com/Leonxlnx/cinetic) | MIT | Camera grammar: show the whole page before a detail, and rest completely while people read |
| [hyperframes](https://github.com/heygen-com/hyperframes) | Apache-2.0 | One object survives every cut: the captions change, the page never does |
| [dimensional-drawing](https://github.com/enesozturk/dimensional-drawing) | MIT | All marks live in the page's own coordinates, so they stay on the printed value at every zoom |
| [impeccable](https://github.com/pbakaus/impeccable), [taste-skill](https://github.com/Leonxlnx/taste-skill), [hallmark](https://github.com/Nutlope/hallmark), [emilkowalski/skills](https://github.com/emilkowalski/skills), [anthropics/skills](https://github.com/anthropics/skills) | See each | Review questions: one strong idea, no stock patterns, motion that answers an action, states as carefully made as the happy path |

### Study: read, and not used

| Repository | Why not |
|---|---|
| [OnScrollTypographyAnimations](https://github.com/codrops/OnScrollTypographyAnimations) | Headings that are half formed while you read them. Our headings are claims to check |
| [gsap-skills](https://github.com/greensock/gsap-skills) | Good rules. The library would add about 45 KB gzipped, 30% more script, for what `sticky` and transitions do here |
| [ui-ux-pro-max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | General palettes and checklists; the brand already has its own |
| [logo-design-skill](https://github.com/kaankiziltug/logo-design-skill) | The mark is settled and used in published films |

### Leave out

| Repository | Why |
|---|---|
| [ScrollBlurTypography](https://github.com/codrops/ScrollBlurTypography) | Blurred copy, in a product about exact values |
| [react-text-transition](https://github.com/WinterCore/react-text-transition) | A spring engine for one vertical move, with open React 19 issues |
| [flowtoken](https://github.com/Ephibbs/flowtoken) | 68 to 108 KB to fade in text that is already known. It would make a deterministic validator look like a chatbot |
| [awesome-design-md](https://github.com/VoltAgent/awesome-design-md) | Other companies' styles. Copying one is the opposite of the task |

## 4. Direction

**Follow one page.** The thing no other subnet has is a document whose every answer is known. So the home
page opens with one real page, document 4 of round 1043, lying on a desk. It is drawn from its seed, read by
three miners, marked in pencil where they were wrong, paid, and stamped MATCH. One object, five steps,
then the live subnet.

- **Material:** an olive desk, grey scanned paper, red pencil, black ink, an orange stamp. Red marks a
  value, orange is the verdict and the main button. Neither is decoration.
- **Real or absent.** Every name, number, time and share in the scene comes from the public log of that
  round through `scripts/site_exhibit.py`, which refuses to write the file when the page's truth hash,
  the seed's commitment on chain or the round's published check disagrees.
- **Motion means something.** The page turns because the miners received it sideways. It moves closer
  because a value is being compared. The stamp lands because the recompute agreed.

## 5. Opportunities taken

1. The documents themselves are the first thing you see.
2. Results are told once. The board and evidence panels that repeated the live desk are gone.
3. The run card shows a run on a machine that is not ours, with a link to its log.
4. The live table is full from the first moment and replays once, instead of starting empty and looping.
5. Miners run by other people are named as such wherever miners are listed.

## 6. Risks, and what holds them

| Risk | What holds it |
|---|---|
| A tall scene tires people on a phone | Plain scrolling, five short steps, the page always visible above the text |
| A frozen round looks stale beside a live subnet | The scene names its round; the live desk follows directly |
| The picture slows the first paint | One WebP of about 100 KB, preloaded, with its size fixed in the HTML |
| Motion gets in the way | Nothing waits for it. With reduced motion, without JavaScript and in print, the finished page is there |
| Our own miners are taken for customers | Every reader of the page is labelled ours or not ours |
| The data file drifts from the public log | The script checks hashes, the parser refuses a bad file at build time, and tests cover both |
