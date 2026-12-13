# Design system: GR assistant

Read this file before building or changing any screen. It is the single source of truth for how the app looks, moves and speaks.

## Rules for the agent (read first)

1. Use only the values in this file. Never type a hex colour, a spacing value or a font size anywhere else. Always use the tokens in `tokens.css` below.
2. If something is missing, ask before inventing a new value.
3. Before writing code, state a short plan: what you will build and why.
4. Build one piece at a time, for example the panel slide first and the highlight second. Never "build the whole UI" in one go.
5. After creating each file, add three plain-language lines at the top explaining what it does, so the student can follow it.

## Principles

- **Trust over personality.** This app tells people what a government order says. It must feel calm, clear and official.
- **Colour carries meaning, never decoration.** Almost everything is paper and ink. Colour appears only when it tells the user something.
- **Neel (the accent) appears only on things the user can press.** If something is Neel, it is clickable.
- **Green means one thing: "verified against the GR".** Never use green anywhere else.
- **Yellow means one thing: "this is the cited text".** Never use yellow anywhere else.
- **Personality lives in the quiet moments** (empty states, errors, the start screen). Answers and the PDF stay plain.

## Colour tokens

Neel is the accent. It has two jobs in dark mode: the original Neel for filled buttons (the white label carries the contrast), and a lighter shade for thin things (links, small icons, the focus ring), which would nearly vanish otherwise.

| Token | Light | Dark |
|---|---|---|
| `--bg` page | `#FAF7F0` | `#0F0E17` |
| `--surface` cards | `#FFFDF8` | `#17161F` |
| `--surface-raised` panels, PDF panel | `#FFFFFF` | `#1F1E2A` |
| `--border` | `#E7E2D8` | `#2B2A38` |
| `--text` | `#1C1917` | `#ECEAF5` |
| `--text-secondary` | `#6B645E` | `#9A97A8` |
| `--accent` filled buttons, selected items | `#3B2FE0` | `#3B2FE0` |
| `--on-accent` label on accent | `#FFFFFF` | `#FFFFFF` |
| `--accent-thin` links, small icons, focus ring | `#3B2FE0` | `#8B83FF` |
| `--accent-pressed` | `#1E1A80` | `#2A21B0` |
| `--accent-soft` hover and soft backgrounds | `#ECEAFC` | `#1C1A45` |
| `--verified` | `#15803D` | `#4ADE80` |
| `--verified-bg` | `#E4F2E8` | `rgba(74, 222, 128, 0.14)` |
| `--caution` | `#B45309` | `#FBBF24` |
| `--caution-bg` | `#FBEFD9` | `rgba(251, 191, 36, 0.14)` |
| `--error` | `#B91C1C` | `#F87171` |
| `--error-bg` | `#FBE4E4` | `rgba(248, 113, 113, 0.14)` |
| `--cite-highlight` | `rgba(255, 210, 0, 0.45)` | `rgba(255, 210, 0, 0.28)` |

Dark mode follows the user's device setting (`prefers-color-scheme`). Surfaces rise by getting lighter, never by shadows. No pure black, no pure white.

## Typography

- **Interface:** Poppins (it includes Devanagari). Weights 400, 500 and 600 only. Used for titles, buttons, labels and status messages.
- **Answer text and anything long to read:** Noto Serif, with Noto Serif Devanagari as the Marathi partner.
- Never more than these two families.
- Sizes: `--text-sm` 14px (secondary text, page numbers, dates), `--text-base` 16px (body and answers, never smaller), `--text-title` 24px (titles).
- Answer text: line height 1.6, and a maximum line width of 68 characters (`max-width: 68ch`).
- Numbers (GR numbers, dates): `font-variant-numeric: tabular-nums`.

## Spacing and shape

- Spacing scale only: `--space-1` 4px, `--space-2` 8px, `--space-3` 16px, `--space-4` 24px, `--space-5` 32px, `--space-6` 48px.
- Space inside a group is smaller than space between groups. Example: 8px between an answer and its citation chips, 24px between one question and answer pair and the next.
- When unsure, add more space.
- Corner radius: `--radius-card` 12px for cards and panels, `--radius-control` 8px for buttons and chips. Nothing else.
- Separate things with 1px borders, not heavy shadows.

## Motion

- Animate only `transform` and `opacity`. Never animate width, height, top or margin.
- Enter with ease-out `cubic-bezier(0.2, 0, 0, 1)`. Exit with ease-in. Never linear. Exits are shorter than entrances.
- Durations: 100ms for tiny things, 150 to 250ms for panels.
- Acknowledge every action in under 100ms (optimistic UI): the message appears the instant Enter is pressed, the input clears, focus stays in the box.
- Loaders: do not show one for responses faster than about 300ms. Once a status message is shown, keep it visible for at least 1 second so it never flashes.
- Respect `prefers-reduced-motion`: turn off all non-essential animation.

## Signature interaction: the citation click

Clicking a citation chip such as `[p.2]`:

1. The PDF panel slides in over 250ms.
2. It jumps to the cited page.
3. The yellow highlight fades in about 150ms after the page settles.
4. Esc closes the panel and returns focus to the chip.

Hovering a chip shows a small preview of the cited passage. The backend supplies the page and the position of each chunk, so the highlight does not depend on text matching.

## Identity (small and quiet)

- A simple mark: a page with a check or a marker line, in Neel. Used in the header, the browser tab and the report.
- One illustration style, used only for the start screen, empty states and errors: simple line drawings in ink, with at most one touch of Neel or yellow.
- No mascots, no big hero artwork, no decoration next to answers or the PDF.

## Accessibility

- Body text contrast at least 4.5:1. Icons, focus rings and borders of controls at least 3:1.
- Everything works with the keyboard.
- Follow the spirit of the GIGW guidelines for Indian government websites.
- Check Marathi (Devanagari) text rendering on a real GR before building anything that depends on text matching.

## tokens.css

```css
:root {
  --bg: #FAF7F0;
  --surface: #FFFDF8;
  --surface-raised: #FFFFFF;
  --border: #E7E2D8;
  --text: #1C1917;
  --text-secondary: #6B645E;
  --accent: #3B2FE0;
  --on-accent: #FFFFFF;
  --accent-thin: #3B2FE0;
  --accent-pressed: #1E1A80;
  --accent-soft: #ECEAFC;
  --verified: #15803D;
  --verified-bg: #E4F2E8;
  --caution: #B45309;
  --caution-bg: #FBEFD9;
  --error: #B91C1C;
  --error-bg: #FBE4E4;
  --cite-highlight: rgba(255, 210, 0, 0.45);

  --space-1: 4px;  --space-2: 8px;  --space-3: 16px;
  --space-4: 24px; --space-5: 32px; --space-6: 48px;
  --radius-card: 12px;
  --radius-control: 8px;

  --text-sm: 14px; --text-base: 16px; --text-title: 24px;
  --font-ui: 'Poppins', sans-serif;
  --font-answer: 'Noto Serif', 'Noto Serif Devanagari', serif;

  --ease-out: cubic-bezier(0.2, 0, 0, 1);
  --dur-fast: 100ms; --dur-panel: 250ms;
}

@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0F0E17;
    --surface: #17161F;
    --surface-raised: #1F1E2A;
    --border: #2B2A38;
    --text: #ECEAF5;
    --text-secondary: #9A97A8;
    --accent-thin: #8B83FF;
    --accent-pressed: #2A21B0;
    --accent-soft: #1C1A45;
    --verified: #4ADE80;
    --verified-bg: rgba(74, 222, 128, 0.14);
    --caution: #FBBF24;
    --caution-bg: rgba(251, 191, 36, 0.14);
    --error: #F87171;
    --error-bg: rgba(248, 113, 113, 0.14);
    --cite-highlight: rgba(255, 210, 0, 0.28);
  }
}

@media (prefers-reduced-motion: reduce) {
  * { animation: none !important; transition: none !important; }
}
```