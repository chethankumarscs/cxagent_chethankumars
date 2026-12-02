# UI design system

## Concept
A bright heads up display, not a dark cockpit. The job is to let someone responsible for
forty accounts understand where the revenue risk is concentrated in under a minute, then go
deep on one account. The treatment is luminous rather than gloomy: a pale ice ground with a
cyan instrument layer, because an interface people live in for eight hours should not be a
dark room, and because a light HUD is a less travelled choice than the usual near black.

Built with Three.js r128 and GSAP 3.12.5, both pinned and loaded from cdnjs.

## Decisions and why

**Colour carries meaning only.** There is no decorative accent colour. Every colour in the
interface is one of four health bands or a neutral. If something is coloured, it means
something. This is why the book bar reads instantly.

| Token | Light (default) | Dark | Meaning |
|---|---|---|---|
| `--ground` | `#E6F0F7` | `#031B29` | page |
| `--panel` | `rgba(255,255,255,.70)` | `rgba(8,38,55,.72)` | translucent surfaces over the 3D layer |
| `--line` / `--line-strong` | `rgba(0,122,158,.26/.50)` | `rgba(45,200,234,.26/.52)` | structure and brackets |
| `--cyan` / `--cyan-lit` | `#0094B8` / `#19C3E6` | `#28C6EA` / `#6FE4FF` | the instrument layer only |
| `--ink` / `--ink-2` / `--muted` | | | three levels of text, never more |
| `--healthy` | `#009E86` | `#2BC4A8` | band |
| `--watch` | `#C98300` | `#E4A42B` | band |
| `--at_risk` | `#DB5B3B` | `#F07B58` | band |
| `--critical` | `#BF1B43` | `#F2456F` | band |

Cyan is reserved for the instrument layer: rings, hairlines, brackets, section labels. It
never carries data. Data is always a health band. That separation is what keeps a glowing
interface readable rather than festive.

**The hero is the 3D core, and it carries data.** The outer orbit holds one node per
account, radius fixed, sphere size proportional to the square root of ARR, colour by health
band. Nodes are hoverable, clickable and raycast selectable, and the selected one scales up
with a counter rotating halo. The inner arc is the selected account's health drawn as a
proportion of a full circle in the band colour, rebuilt on every selection.

This is the test a decorative 3D scene fails: remove the data and the geometry would have
nothing to draw. The rings, the 48 tick marks and the particle shell are the only elements
that are purely structural, and they exist to give the nodes a plane to sit on.

The book bar survives as a thin nine pixel strip in the masthead, because proportional ARR
by band is still the fastest read of concentration and the core cannot show it as precisely.

**Type.** Archivo at 400, 500, 600 and 800. One family, differentiated by weight and size
rather than by mixing faces. `font-variant-numeric: tabular-nums` throughout, because
columns of figures that shift as values change are unreadable.

**Structure encodes information.** The left border of each row in the rail is the health
band. The severity chip on a risk is the only coloured block in that row. Nothing is
outlined or divided unless the division means something.

**Motion, choreographed with GSAP.** One orchestrated arrival: the core scales and unwinds
from a quarter turn while a single timeline brings in the masthead, the book strip
staggered by ARR order, the two side panels together, then the readout, then the command
bar. The health score counts up to its real value rather than appearing.

After that, motion only answers an action. Selecting an account tweens the score, staggers
the dimension bars, fades the analysis blocks and pops the health arc. The core drifts
slowly and can be dragged to rotate, which is the one piece of ambient motion and the thing
that makes it feel alive rather than rendered.

`prefers-reduced-motion` is honoured completely: no timeline, no drift, no counters, final
states set immediately. The interface is identical in information, only still.

## Component inventory
- **Book bar**: proportional stacked segments, selectable, keyboard reachable.
- **Stratum row**: account, ARR, health with trend, renewal category, top signal.
- **Verdict line**: one sentence stating the position, generated from the engines.
- **Health decomposition**: weighted horizontal bars with the dominant driver beneath.
- **Risk list**: severity chip, title, evidence, recommended play.
- **Renewal ladder**: diverging bars around a zero line, one per forecast adjustment.
- **Relationship quadrant**: advocate, power to convert, supporter, blocker.
- **Value evidence**: attainment bars plus the evidence gaps, which lead.
- **Command bar**: text and voice, with the plan it would run shown before execution.

## Performance
One `requestAnimationFrame` loop, roughly 600 drawn objects, no shadows, no post
processing, `MeshBasicMaterial` and `LineBasicMaterial` throughout so there is no lighting
pass. Pixel ratio capped at 2. The scene degrades to nothing if Three.js fails to load:
`THREE_OK` guards every call and the HUD renders and functions identically without it.

## Accessibility and resilience
Keyboard reachable throughout with visible focus rings. Semantic buttons, `aria-pressed`
and `aria-current` for state, `aria-live` on the plan panel. Responsive to a phone, with
the rail becoming a scrollable band. Safe area insets respected. Light and dark both
supported from the same tokens. The file is self contained and works with no backend, and
upgrades itself to live data if the API is running on localhost.

## What is deliberately not here
No gradient washes, no uniform rounded cards with soft shadows, no arrow glyphs appended to
buttons, no decorative iconography, no scanline or glitch effects. Zero border radius
throughout, because a HUD is drawn, not moulded.

Corner brackets are the single repeated motif and appear only on real panels, never on
headings or labels, so the bracket means "this is a surface" rather than being chrome.

The look is inspired by the heads up interfaces of science fiction, and deliberately uses
none of any film's copyrighted visual identity: no borrowed typefaces, iconography,
colourways, logotypes or layouts. The geometry, palette and motion here were designed for
this data.

---

# Gold neon revision, and the flow simulator

## Palette change
The console and the simulator now share one gold family. Deep warm charcoal ground,
gold `#F5C542` as the instrument layer, ember `#FF9F1C` as the secondary structure, with
a light gold variant for anyone in light mode.

| Token | Dark (default) | Light |
|---|---|---|
| `--ground` | `#0C0904` | `#FBF5E6` |
| `--line` / `--line-2` | `rgba(245,197,66,.26/.58)` | `rgba(150,104,10,.28/.58)` |
| instrument | `#F5C542` gold, `#FF9F1C` ember | `#B8860B`, `#D2691E` |
| `--healthy` | `#3DF5A5` | `#00996F` |
| `--watch` | `#F5C542` | `#B8860B` |
| `--at_risk` | `#FF8A3D` | `#D2541E` |
| `--critical` | `#FF3B6B` | `#C21240` |

The separation rule still holds: gold carries the instrument layer only, and never data.
Data is always a health band. The 3D core reads these same variables by name, so the whole
scene repalettes from one CSS block.

## Icon set
Fourteen stroke glyphs, all built from the same hexagon and circle primitives at a 1.5px
stroke on a 24 unit grid, one per tool family: detect, account, health, search, value,
people, renewal, draft, gate, send, expand, plan, crm, money. Inline SVG, no icon font, no
dependency. The hexagon recurs because the agent mascot is hexagonal, so a tool step reads
as an action the agent took.

## The agent mascot
A hexagonal frame, three counter rotating dashed rings at 13, 21 and 34 second periods, a
breathing halo and an iris. It is a state indicator, not a character:

| State | Treatment |
|---|---|
| standby | gold iris, steady |
| thinking | pupil pulses, iris pops on each step |
| awaiting approval | everything turns ember |
| executed | turns neon green |
| stood down | turns critical rose |

No face, no personality, no pretence of feeling. It tells you what the system is doing,
which is the only honest job for an AI avatar in a tool people make money decisions with.

## The simulator
`web/simulator.html` is a standalone demo page. Three scenarios, each one a real run of the
framework captured step by step: adoption collapse, renewal at risk, and expansion.

The important part is the approval gate. Playback stops dead on the customer visible action
and hands the decision to whoever is watching the demo. Approve and the send executes and
the audit chain extends. Reject and nothing happens and the rejection is audited too. That
is the moment that distinguishes this from a chatbot, so the whole page is built around it.

Every number, verdict, duration and audit hash on the page came from running the real code.
Nothing is mocked. If a tool had been denied by RBAC during generation, the page would show
the denial.
