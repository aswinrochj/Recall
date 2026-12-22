# Recall — Design System

"A student's study desk": warm paper, ink, yellow highlighter. Calm, editorial and human.
No indigo or purple, no neon glow, no gradients (the highlighter swipe is the one allowed
hard-stop gradient). Plain words over ML jargon.

Designs were made in Stitch (project `8678413297434822486`) in the light **Paper** theme first.
**Study desk** is the dark partner. The theme follows `prefers-color-scheme`, and there is a
manual toggle.

---

## 1. Colour tokens

Colour always means something. It is never decoration.

| Token | Paper (light) | Study desk (dark) | Used for |
|---|---|---|---|
| `--page` | `#F6F3EC` | `#15130F` | page background |
| `--card` | `#FFFDF8` | `#1E1B16` | cards (only two surface levels: page + card) |
| `--inset` | `#F1ECE1` | `#26221B` | chips, inset rows, input fill |
| `--border` | `#E7E1D4` | `#2E2A22` | hairline borders, dividers |
| `--ink` | `#1F1D1A` | `#EDE6D6` | main text |
| `--muted` | `#5F5850` | `#A89F8C` | secondary text (never lighter than this) |
| `--track` | `#ECE6DA` | `#2E2A22` | empty part of probability bars |
| `--blue` | `#2F5BD3` | `#5B8DEF` | interactive, selected, **Medium** chance, "asked" dots/bars |
| `--blue-soft` | `#E3EAFB` | `#1E2A47` | selected backgrounds, "Processing" chip |
| `--high-bar` | `#E8B90F` | `#E8B90F` | **High** chance bar |
| `--high-swipe` | `#FCE98A` | `#5A4A12` | highlighter swipe behind text, High chance pill |
| `--high-text` | `#7A5600` | `#F2CC4C` | High chance % and label (never yellow text on light bg) |
| `--high-wash` | `#FFF6CC` | `#2A2410` | predicted column, notices |
| `--low` | `#B9B1A3` | `#6E675B` | **Low** chance bar |
| `--success` | `#2E7D4F` on `#E3F1E8` | `#7BC79A` on `#17291F` | "Done" status only |
| `--danger` | `#9A3412` on `#FBE7DF` | `#F0A07F` on `#2E1A12` | "Failed", destructive actions |

Heatmap scale (marks share, ink-blue, sequential): `#EEF2FC` (≤15%) → `#E3EAFB` (17%) →
`#C9D6F6` (19%) → `#2F5BD3` (30%+, white text). The predicted column uses `--high-wash`.

Chance labels come from the probability: **High** ≥ 65%, **Medium** 40–64%, **Low** < 40%.
The cut-offs are product choices, not model results. They are kept in one function so they
are easy to change.

## 2. Typography

| Role | Font | Notes |
|---|---|---|
| Headings, topic names | **Newsreader** (serif) 500–700 | page H1 32–40px, card titles 20–24px |
| Body, labels, buttons | **IBM Plex Sans** 400–600 | **16px minimum** for body text |
| Every number | **JetBrains Mono** | percentages, years, marks, subject codes, counts, ids |

## 3. Shape, depth and spacing

- Radius: cards 16px, inner blocks and inputs 12px, chips 6–8px, pills full.
- Card shadow (light): `0 1px 2px rgba(60,45,20,.06), 0 6px 16px rgba(60,45,20,.05)` plus a 1px `--border`.
  In dark mode: no shadow, border only.
- Glass/blur **only** on the top navigation (`backdrop-blur`, page colour at 85%).
- Tap targets are ≥ 44px. Inputs are 48px tall with a visible label above.
- Layout: max width 1280px; 16px gutters on mobile, 32px on desktop.

## 4. Signature components

| Component | Spec |
|---|---|
| **Highlighter swipe** | `background: linear-gradient(to bottom, transparent 40%, var(--high-swipe) 40%, var(--high-swipe) 96%, transparent 96%)`, padding `0 3px`, `box-decoration-break: clone`. Only for High-chance topic names and the key word of a summary. |
| **ProbabilityBar** | mono % (coloured by chance) + chance pill/label + 8px bar on `--track` + the "Likely, not guaranteed" line |
| **LikelyNote** | unboxed muted line: info icon + "Likely, not guaranteed". It appears with **every** prediction. |
| **TopicRow** | rank (mono) · topic name (Newsreader) · chips (marks, unit, "5/8 yrs") · ProbabilityBar · chevron. Selected = 1.5px `--blue` border. |
| **AskedDots** | 8 dots, one per year: filled `--blue` = asked, hollow `#A69E90` = not asked. Two-digit mono year below each dot. Comes with a legend. |
| **ReasonList** | icon + short student-language reason ("Skipped last 2 exams, may be due") |
| **Chip** | `--inset` background, 12–13px, mono when the content is a number |
| **StatusChip** | Needs review (ochre on swipe), Processing (blue on blue-soft), Done (success), Failed (danger) |
| **Stepper** | Uploaded → Reading (OCR) → Questions found → Your review → Done |
| **EmptyState** | muted "—" values, dashed placeholder bars of equal height, and a plain sentence saying what will appear and when. **Never fake numbers.** |

## 5. Layout patterns

- **Top nav (desktop):** logo (blue square + chart icon) and "Recall", then
  Dashboard · Search · Model performance · Upload (· Admin for admins). On the right: search,
  theme toggle, profile button (generic person icon; no initials taken from personal data).
  The active link has a blue underline.
- **Bottom tab bar (mobile):** Home · Search · **Upload** (raised round blue button, with a
  visible text label) · Model.
- **Master-detail (screen 3):** a ranked list grouped High/Medium/Low on the left (~55%) and a
  sticky "Topic inspector" on the right. On mobile the inspector becomes a **bottom sheet** with
  a scrim, drag handle and a 44px close button.
- **Topic view / Unit view** switch on the subject page.

## 6. Accessibility rules

- Text contrast is ≥ 4.5:1 (`--muted` on `--card` passes; don't go lighter).
- Never use colour alone: chance always has a text label, and dots have a legend.
- Everything works with the keyboard: rows are buttons or links, visible focus ring is
  2px `--blue`, sheets trap focus and close on `Esc`.
- Every form field has a `<label>`, and icon-only buttons have `aria-label`.
- Respect `prefers-reduced-motion` (no bar or count-up animation).

## 7. Screens

All screenshots are in [`screens/`](screens/); earlier iterations are in `screens/drafts/`.
The sample data in the mocks (EC3401, 84% RSA and so on) is **illustrative**. Real values come
from the API.

| # | Screen | Desktop | Mobile | Stitch screen id (HTML file id) |
|---|---|---|---|---|
| 1 | Landing | `01-landing-desktop.png` | `01-landing-mobile.png` | `aab8bba4f846467e9aa007b8da312cc6` (`aad9c8f908604eccb15f8749bed84fb8`) · m `3068dfae9e7940cfb36332d52e3460c5` (`f2bb74a2fbc24d058ccee03807176682`) |
| 2 | Dashboard | `02-dashboard-desktop.png` | `02-dashboard-mobile.png` | `0f26bcb4f1be4b92a8524253221c2b1c` (`ad364c74ffca49dead9078b88ec539d5`) · m `63406e738d904b45adc4fcfaa5ee0360` (`854bc3016f914b81a93ea22ecffd8436`) |
| 3 | Subject prediction | `03-subject-prediction-desktop.png` | `03-subject-prediction-mobile-list.png`, `-sheet.png` | `82935637e26d4b59a0ebec0428b5e632` (`40446fc1a3894d08aa527bc80ff7543d`) · m `362d9ff2b9f7466c8c9d25ddda98b4b2` (`e25f75ba5e604ec2ad60dfe4df881919`), `08b0022cf4c047bd858f9aa96cb9955b` (`35036588374749c69ff38c72e23489ee`) |
| 4 | Unit heatmap | `04-unit-heatmap-desktop.png` | `04-unit-heatmap-mobile.png` | `bb91760017d74278b9f03277ff3ae1f3` (`29b8e789767b4f9d8391ca9084173438`) · m `e8ba9021535f441491a5e634143fdec4` (`c8b5eed6750643d88cf2bf85c4fe5167`) |
| 5 | Topic detail | `05-topic-detail-desktop.png` | `05-topic-detail-mobile.png` | `efed7b18e6e846309834bdcc0efbb2f8` (`18404a381849405bb86e9cb421e490bf`) · m `e42d35881806469988e2fc06af48f931` (`45bc752ba3b64430991c3d0884638f87`) |
| 6 | Model performance | `06-model-performance-desktop.png` | `06-model-performance-mobile.png` | `52801f85fa084bfbb932a112340e9817` (`9133492857c34f14a9aa8fd279604257`) · m `90e72d66bfe3493f932b2adf730541cc` (`c48acfc78a1c43af92b47df1d3bcb21d`) |
| 7 | Upload | `07-upload-desktop.png` | `07-upload-mobile.png` | `9233ca32eab5439abb095dd9fe145dcf` (`644d95ee91064321888f57b7412312e7`) · m `cb86688282ee4daca2113d71dfa48aac` (`633d16f2cbc64343b4d9691f497d28ef`) |
| 7b | Review extracted questions | `07-review-desktop.png` | (stacks: scan above questions) | `2ea4aaa96191446b89ab3fa2ac0938ce` (`ddb83e35b0dd409180b267da0a3f129a`) |
| 8 | Search results | `08-search-desktop.png` | `08-search-mobile.png` | `ce2240278e89417e9653127e8011afee` (`601d8ac01b4840119ae9ee649806f864`) · m `115589408fad4d82a22cc007c08bd502` (`c1c4d95582fa4a3c8ae38799fb863c71`) |
| 9 | Admin | `09-admin-desktop.png` | (responsive table → cards) | `a42c19025a3e44c189c7e5e266f5a68d` (`531911b9186349fc88d9f39d797ac302`) |

Dark reference: `screens/drafts/03-theme-A-study-desk.png`.

To fetch a screen's HTML, use the Stitch MCP `download_file` with
`projects/8678413297434822486/files/<HTML file id>`, or open the project in Stitch and
export it there.

## 8. Known mock inconsistencies to fix in code (not in Stitch)

1. The logo icon differs between screens. Use one shared `<TopNav>` with the blue square and chart icon.
2. Some mocks show "AS" avatar initials. Use a generic person icon until a real profile photo or name is available.
3. Screen 3's Stitch JS renders reasons as chips after a click, but as icon rows on first load. Use one `ReasonList`.
4. Screen 6's table is tight at the right edge. In code it becomes a scrollable table on desktop and the stacked list (as in the mobile mock) below `md`.
5. Screen 7b's scan image is AI-generated and doesn't match the question list. The real page shows the uploaded page image.
6. Keep math expressions from breaking across lines (use `white-space: nowrap` on short formulas such as `M = 10`).
