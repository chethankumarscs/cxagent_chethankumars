# Frontend architecture

Three interfaces ship in `web/`. **Two of them are CK's own designs, used as authored.**

| File | Name | Origin |
|---|---|---|
| `command-center.html` | **1 · CK-CSOS Command Center** | CK's design. Tailwind, Blinker and Ubuntu type, Jarvis task core, domain and industry selectors, lifecycle inspector. |
| `mission-control.html` | **2 · CK-CSOS Mission Control** | CK's design. Holographic SVG reactor, neural mesh, scenario based lifecycle training with evidence and options, command panel, export. |
| `simulator.html` | **Lifecycle Simulator** | Built for this framework. Replays eight recorded governed runs. |

## How the two designs are integrated

The original files are **preserved byte for byte**, verified by a diff in the build step.
Only two things were changed or added:

1. The `<title>`, to carry the agreed names.
2. A single appended script block before `</body>`, after everything else.

That block is purely additive and touches no existing markup, CSS, variable or handler.
It does three things:

- **Cross link bar** between the two interfaces and the Simulator, drawn with each file's
  own colour tokens so it matches rather than intrudes.
- **Live engine dock**, opened from the bar, the corner button or the `L` key. It carries
  real output from the deterministic engines: health decomposition, risk signals with
  evidence, renewal probability with the full adjustment ladder, value evidence with its
  gaps, stakeholder coverage, expansion signals, and the pre-sales qualification grid
  across all eight dimensions.
- **Live upgrade.** When `cxagent serve` is running on localhost the dock replaces its
  embedded snapshot with live data and the status dot turns green. Offline it uses the
  snapshot, which was itself produced by running the real framework.

## Why additive rather than rebuilt

The designs already work. Rewriting them would have produced something different, not
something better, and would have thrown away the parts that are specifically CK's: the
scenario based lifecycle training in Mission Control, and the domain and industry
inspector in Command Center. The framework's job here is to supply real numbers to a good
interface, not to impose its own.

## Endpoints the live dock consumes

- `GET /v1/triage?limit=20` ranked portfolio
- `GET /v1/accounts/{id}` full intelligence view

Add more by extending the `live()` function at the end of the appended block. Everything
above it stays untouched.

## Skinning the dock

Each integration passes a `CKCSOS_SKIN` object with that file's own colour tokens, so the
dock inherits the host design rather than importing a second visual language. To restyle
it, change the skin object, not the layer.
