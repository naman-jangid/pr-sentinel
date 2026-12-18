# DESIGN.md — PR Sentinel UI

The visual language for the frontend. Read it before writing or restyling UI. The palette and type scale started from a [getdesign.md](https://getdesign.md) template and were adapted for an analysis tool: calm indigo and warm greys for chrome, and colour reserved for meaning.

Tokens live in `frontend/app/globals.css` (shadcn CSS variables). Components use the semantic classes (`bg-primary`, `text-muted-foreground`, `border`), not raw hex values.

## Palette

| Token | Light | Dark | Use |
|---|---|---|---|
| `--primary` | `#1b1938` indigo navy | `#c9b4fa` soft violet | Primary buttons, hero headline |
| `--foreground` | `#292827` warm ink (never pure black) | `#f4f3f1` | Body text |
| `--muted-foreground` | `#73706d` | `#bcbac9` | Secondary text, captions |
| `--background` / `--card` | `#ffffff` | `#0e0c1f` / `#17152f` | Page and card surfaces |
| `--secondary` | `#f2f0ec` | `#252242` | Secondary buttons, selected segment |
| `--accent` | `#f1edfd` | `#2a2650` | Hover, highlighted rows |
| `--border` / `--input` | `#e8e4dd` warm hairline | `#3f3a52` | 1px borders |
| `--ring` | `#8b78e6` | `#c9b4fa` | Focus ring |

The landing hero has a soft violet-to-sky radial wash (teal in dark mode) behind a bordered card. Nothing else uses gradients.

## Meaning colours

Colour is semantic in the report. Keep these mappings; do not use orange or yellow.

| Meaning | Colour family | Where |
|---|---|---|
| `BLOCK`, critical, gate | red | Verdict header, severity badge, gate badge |
| `HIGH_RISK`, high, floor, stale dependents | pink (magenta) | Verdict header, severity badge, floor badge, dimension bars ≥ 70 |
| `REVIEW_REQUIRED`, medium, needs investigation | violet | Verdict header, severity badge, dimension bars ≥ 30 |
| `LOW_RISK` | teal | Verdict header (still never "secure") |
| Heuristic provenance | teal outline | `ProvenanceBadge`, heuristic notice in the finding sheet |
| AI hypothesis, AI panel, AI escalation | indigo, dashed border | Must stay visibly different from scanner findings |
| Simulated (fixture) data | indigo tint | Synthetic disclosure, simulated badge |
| Human-confirmed | sky | `HumanConfirmedBadge` |

The four provenance types (scanner, heuristic, AI hypothesis, human-confirmed) must stay distinguishable by more than colour: icon, label and border style differ too.

## Typography

- **Inter** (variable, via `next/font/google`) for UI; **Geist Mono** for code, paths and rule ids.
- Headings use the in-between weight **540** (`font-[540]`), slightly negative tracking; the hero headline is `text-primary`, 56px on desktop, line-height 1.
- Body text 14–16px at the default weight; secondary text in `text-muted-foreground`.

## Shape and spacing

- Radius base `0.5rem` (8px): buttons and inputs 8px, cards 12px, hero card 16px. Pills only for badges.
- 8px spacing grid; sections separated by 48px on the landing page.
- Flat surfaces with 1px warm hairlines; no heavy shadows.

## Rules

- Render untrusted text as plain text (never `dangerouslySetInnerHTML`).
- Every colour change must keep WCAG AA contrast in light and dark mode (dark mode follows the OS setting).
- After a visual change, retake the README screenshots in `docs/images/`.
