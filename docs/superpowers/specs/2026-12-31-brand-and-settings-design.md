# Brand, Settings and the start page: design

Approved by the operator on the design canvas, 2026-12-30 and 2026-12-31:
https://claude.ai/artifact/39HHVkZLRtnGkJkGTGkMqY (boards V3, SettingsLight, WelcomeC,
WelcomeLight, Dashboard, Palettes, Backgrounds) and the logo canvas
https://claude.ai/artifact/MEnuL51RxzfmU5SwRcDmkL (Round five). Issues: #693 (Settings, children
#694–#703) and the brand issue #704.

## Why

The settings page is about 6,000 px of identical rows, the start page has no way into Settings,
and the product still wears a temporary mark and a blue that the operator does not want. The
operator will use the app on real analyses next and change things as they go, so this lands the
agreed look and structure first.

## Decisions

### Brand

- **Logo.** Lowercase `comeni`, drawn (not typed): every letter is a monoline stroke of one weight;
  the `o` is a lens (ring, centre dot, a glint inside the glass); `c` and `e` are cut from the
  lens's circle with the same opening. `co` is in the accent: the name keeps it from Comenius, and
  it is how the tool works, an analysis made together with every choice checkable. Products add a
  monospace suffix: `comeni/labs`, `comeni/code`. The lens alone is the app icon and favicon; under
  24 px it drops the glint.
- **Two palettes, one system.** Dark is **Graphite** (neutral greys `#111111`, `#161616`,
  `#1A1A1A`, lines `#2B2B2B`, ink `#EDEDED`); light is **Paper** (warm white `#F5F2EA`, white
  surfaces, lines `#E3DED1`, ink `#16181D`). The accent appears on the logo and the one main action
  only: cyan `#5FD9D9` on Graphite, deep teal `#0B7F86` on Paper. Links are plain light ink on
  Graphite, teal on Paper. The other meanings (done, measured, needs you, AI) keep their hues,
  retuned to sit on the new grounds.
- **Type.** Headlines are Inter semibold; no second display face competes with the drawn logo.

### Start page (issue #702, revised)

Option C, not B: the question is the headline, centred on the page; one large question box; the
`comeni/labs` lockup in the top bar with Settings, theme and Help; examples collapsed under "Not
sure what to ask? See examples". The start button is the lens with a `>`: an outlined grey lens
while the box is empty, a filled accent lens once there is text. The background is a quiet grey
pipeline: input files fan in from the left to the question box, the steps run in order down the
right and end in a grey lens; its labels follow the example question in the box, and it lights up
(a brighter grey) while you type. Nothing in the background uses the accent. Home with analyses:
the top bar says it starts a new analysis and New analysis makes it glow; the side menu and the
analysis cards are unchanged.

### Settings (#694–#701)

As board V3, in plain words: one heading level; a small icon per section echoed in the side menu;
three summary tiles; search; each setting draws the control that fits it from one registry of
control kinds; a (?) hover card per setting with what it is, *If you change it*, and the default;
status shown only when a value was changed or is locked; Data storage as one time axis; the forge
and Dev mode hidden where the forge cannot run.

## Ownership (where each piece of knowledge lives)

- Colours, faces, curves: `frontend/src/tokens.css` only (guarded by `tokens.test.ts`); the rules
  in `docs/explanation/visual-identity.md`.
- The logo's geometry: one frontend module; the favicon is generated from the same numbers.
- A setting's label, description, consequence, control kind, section, section icon and order: the
  settings catalogue in `comeni-core`, served by the API. The page keeps no copy and switches on no
  key; each control kind is one component in one registry.

## Not in scope

The plain-wording pass over the rest of the app (later, as the operator uses it); the analysis
cards (the operator has their own ideas); Comeni Code.
