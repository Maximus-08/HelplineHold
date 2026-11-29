# Web UI design

What the screen is for, and the rules that keep it from looking like a generic template.

## The job

An Indian caller hands a helpline call to the agent and waits. Most of the time they glance at
the screen from across the room while doing something else. Two moments demand action: the
helpline asks for an OTP, or a person answers. The screen must say which of these is happening,
readably at a glance, and show what the agent did on their behalf.

This is a working screen (operate mode), so expression stays in four places only: type, palette,
density, and one signature element. Layout, navigation and controls stay standard.

## Signature element: the call tape

A horizontal strip under the status field draws the whole call so far:

- **State bands:** one coloured band per state, from the state timeline, with a short label
  when it fits (dial, menu, on hold 0:57, OTP, person, you).
- **Key presses:** marks below the bar for each key the agent pressed, with the digit on a small
  keycap.
- **Prompts and repeats:** a tick above the bar for each new prompt, and a hollow mark with the
  repeat icon for each announcement skipped as a repeat.
- **Now:** a marker at the right end.

The tape shows the mechanism the deck describes: menu, hold, repeats skipped, person detected.
It is built only from data the UI already has (`timeline`, `steps`, `captions`, `lastT`). The
user's OTP digits never appear on it, only that an OTP band exists.

## Palette

| Token | Hex | Job |
|---|---|---|
| paper | `#F2F3EF` | Page ground (neutral, faint green-grey; not cream) |
| ink | `#1A1D33` | Text, top bar, Take over state (blue-black, like fountain-pen ink) |
| ink-muted | `#5F6276` | Secondary text (≥ 4.5:1 on paper) |
| neel | `#2D3A8C` | Dialling, menu: the agent is working |
| haldi | `#F2C14E` | On hold: waiting (ink text on it) |
| sindoor | `#C4301C` | OTP needed: stop, your turn |
| patta | `#0F7A4A` | Person on the line: go |

The status field takes the state's colour full-bleed. The two states that need the user
(sindoor, patta) are the loudest. Ended and failed calls go back to paper.

## Type

- **Family:** Anek Latin, with Anek Devanagari for Hindi text (Ek Type, OFL, self-hosted via
  Fontsource; no font CDN). The variable width axis gives contrast inside one family.
- **Display:** the state word, condensed width, heavy weight, about 72–88 px, in sentence case.
  It is the one large type moment.
- **Body:** normal width, 17 px, line-height 1.5, lines under 75 characters.
- **Numbers:** clocks and durations use tabular figures.

## Rules

- No ALL-CAPS tracked labels above panels. A panel's heading is a sentence-case heading that
  says what it is (“What the helpline said”, “Keys pressed for you”, “Is a person on the line?”).
- No card grid. Panels sit flat on the paper, separated by space; only controls (keys, inputs,
  buttons) get surfaces. Radius follows hierarchy: keys 12 px, buttons and inputs 10 px, fields 0.
- No coloured bar down one side of a box, no pill chips with dots, no middle-dot strings,
  no “→” on buttons, no big-number stat tiles.
- State names are words a caller uses: Dialling, Navigating, On hold, OTP needed,
  Person on the line, You took over, Call ended, Call failed.
- Motion: one moment. The field's colour changes when the state changes. The tape's “now”
  marker pulses only while on hold. Everything stops under `prefers-reduced-motion`.
- Browser surfaces are themed: selection, caret, focus ring, scrollbars, tabular numerals.
- Honesty stays visible: “simulated” on helpline names, and the top bar says the line is
  simulated and the transcripts are sandbox captions.
