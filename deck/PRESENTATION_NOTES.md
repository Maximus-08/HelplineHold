# How to present: rules this deck follows

Distilled on 29 Nov 2026 from sources that were actually read (transcript or page text).
Each rule says where it came from and how `deck/talk/` applies it.

## Sources read

- **[W]** Patrick Winston, *How to Speak*, MIT OpenCourseWare RES.TLL-005 (IAP 2018).
  Read from the OCW caption file of the lecture video:
  https://ocw.mit.edu/courses/res-tll-005-how-to-speak-january-iap-2018/ (transcript `.srt` linked there).
- **[A]** Michael Alley, assertion-evidence approach, Penn State "Scientific Presentations" research page:
  https://writing.engr.psu.edu/research.html
- **[HC1]** Harvard T.H. Chan School, Center for Health Communication, "Strategies for clear, engaging slides":
  https://hsph.harvard.edu/research/health-communication/resources/strategies-for-clear-engaging-slides
- **[HC2]** Harvard T.H. Chan School, Center for Health Communication, "Slide checklist":
  https://hsph.harvard.edu/research/health-communication/resources/slide-checklist/
- **[GSB]** Matt Abrahams, Stanford GSB Insights, "The One Communication Tool You Should Add to Your Toolkit" (What? So what? Now what?):
  https://www.gsb.stanford.edu/insights/one-communication-tool-you-should-add-your-toolkit

Not used as a source: summaries found only in search snippets (Cal Newport's blog, a GitHub gist on
Winston, an Entrepreneur re-post of Abrahams' "Problem > Solution > Benefit", the Harvard Bok Center
page, which returned 403).

## The rules

| # | Rule | Source | How this deck applies it |
|---|---|---|---|
| 1 | **Open with an empowerment promise, not a joke.** Tell people what they will know at the end that they did not know at the start; a joke at the start falls flat because the audience is still settling in. | [W] | Slide 1 states the promise: in three minutes you will see how an agent sits through the IVR and hold for you without ever touching your OTP. |
| 2 | **Fewer words. "There are always too many slides, always too many words."** Slides are "condiments" to what you say, not the main event; once words are off the slide you stop reading them aloud. | [W] | Main slides carry ≤ 25 words of prose (title, section label, source line and diagram labels excluded; `check.py` prints prose and diagram words per slide and fails above 25). The talk lives in `SPEAKER_NOTES.md`, not on the slides. |
| 3 | **Big type; test the minimum size.** Small fonts are what let too many words onto a slide. In Winston's live test the audience picked 40-50 pt for his sample, and he said 35 "is beginning to get too small… because you're probably using it to get too many words on the slide." | [W] | Titles 56 px (42 pt; 92 px on the title slide) on a 1280 px-wide slide, body text 30-40 px, big numbers 76-150 px, diagram labels ≥ 28 px. `build.py` fails if any presented text is below 28 px, except the small source line under a chart, source superscripts and the footer. |
| 4 | **Get rid of background junk and clutter**, even bullets that serve no purpose. | [W] | Plain white background, no logos, no decorative bars, no clip-art; bullets replaced by diagrams or 2-4 short lines. |
| 5 | **No laser pointer: put an arrow on the slide** and refer to it ("look at the end of arrow one"), so you keep eye contact. | [W] | Diagrams carry their own arrows and numbered labels; the speaker notes refer to them by name ("the red box"). |
| 6 | **Hapax legomenon: at most one overwhelming slide per talk.** | [W] | No main slide is a dense table. Every table moved to the Appendix, which is a handout, not something to present. |
| 7 | **Make it memorable with Winston's star: symbol, slogan, surprise, salient idea, story.** | [W] | Symbol: the red AUTH_WALL box. Slogan: "You only talk to a human." Surprise: not listening to hold music cuts the cost of a call by 47 %. Salient idea: it stops cold at any OTP. Story: one airline-refund call, start to finish. |
| 8 | **Cycle on the subject: say the key idea about three times**, because some listeners fog out each time. | [W] | The OTP rule appears in the promise (slide 1), the call flow (6), the safety slide (7), demo moment 1 (8), the proof slide (16) and Contributions (18). |
| 9 | **Verbal punctuation: give numbered seams where people can "get back on the bus."** | [W] | Each main slide has a short section label above the headline (Problem & solution, How a call flows, Safety, Demo moment 1/2, Cost per call, ...); the notes announce "three rules", "two demo moments". |
| 10 | **Show vision and "done something" within five minutes**; a technical talk is vision → steps → contributions, with contributions mirroring the steps. | [W] | Product sentence on slide 5, how a call flows on slide 6, demo moments on slides 8-9, real test numbers on slide 16, all inside the 3-minute video. |
| 11 | **Collaborators on the first slide; the final slide is "Contributions"; don't end on "Thank you" or "Questions?"** "Thank you for listening" is a weak move; the last slide stays up through Q&A, so it should say what you did. A salute to the audience is a good closing move. | [W] | Team on slide 1. Final main slide is titled "Contributions" and stays up for Q&A, followed only by the Appendix. The notes end on a salute line, not "thank you". |
| 12 | **Assertion-evidence: a sentence headline that states the slide's main message, supported by visual evidence instead of bullets.** Penn State studies found audiences "understood and remembered the content better" (p < .01). | [A], [HC1], [HC2] | Every main slide title is a full-sentence claim; the body is a diagram, a big number, a bar comparison or a screenshot. |
| 13 | **One takeaway per slide; as little text as possible; text lists ≤ 4 items; put detail in a separate handout.** | [HC1], [HC2] | One claim per slide; lists max 3-4 items; all detailed tables live in the clearly marked Appendix (which also serves text-only judging). |
| 14 | **Readable and accessible: headline ≥ 28 pt, body 18-24 pt or larger, bold sans-serif, contrast ≥ 4.5:1, generous blank space, a consistent colour scheme, graphs that don't rely on colour alone, no clip-art.** | [HC2] | Ubuntu Sans bold titles; dark ink on white; one accent colour (indigo) plus four state colours (NAVIGATING blue, HOLD amber, AUTH_WALL red, HANDOFF green) that are always also labelled in words. |
| 15 | **Structure the message as What? So what? Now what?** What: your idea or product, without jargon. So what: why it matters to *this* audience ("less about what you want to say and more about what your audience needs to hear"). Now what: the specific action you want. | [GSB] | What: slides 5-10 (product, call flow, safety, two demo moments, architecture). So what: slides 11-16 (cost, market, dependencies, go-to-market, real vs simulated, proof). Now what: slides 17-18 (roadmap, contributions: try it with `docker compose up`). |

## Where the sources pull in different directions

- **Pace.** [HC2] suggests about one slide per minute; that fits the ~12-minute live version of these
  18 main slides. The 3-minute video runs ~10 s per slide; that only works because each slide carries
  one sparse claim and the voiceover (in `SPEAKER_NOTES.md`) carries the detail. If the video feels
  rushed, drop slides 4, 10 and 15 first (their facts are in the Appendix).
- **Font size.** [HC2] asks for ≥ 28 pt headlines and 18-24 pt body; Winston's room voted 40-50 pt.
  We go above [HC2] (45 pt titles, ≥ 25 pt body) and use Winston's reasoning as the limit on words.
- **Visual evidence on every slide.** [A] and [HC2] want visual evidence under every headline. The
  title and contributions slides are text by nature; every other main slide has a diagram, a number
  or a screenshot.
