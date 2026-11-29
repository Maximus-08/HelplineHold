# Deck sources and gaps

Every number in `deck.md` and where it came from. Access date for all pages: **29 Nov 2026**.
"Opened" means the page itself was fetched and the figure read from it; "search snippet" figures were **not** used in the deck.

## Problem, user, market, go-to-market (researched for the deck)

| ID | Source | URL | Exact figure taken | How verified |
|---|---|---|---|---|
| S1 | ServiceNow research with Lonergan Research (n = 4,500 Indians 18+, ISO 20252, weighted to MoSPI population estimates), reported by The Hans India, 31 Jul 2024 | https://thehansindia.com/business/indians-lost-over-15-billion-hours-on-hold-to-customer-service-in-2023-resulting-in-55-billion-in-economic-loss-output-895934 | "Indians lost over 15 billion hours on hold to customer service in 2023"; "66 percent of respondents said they would consider switching" if not resolved within three working days | Opened (press report; ServiceNow's own press page returned 403) |
| S2 | RBI press release "Consumer Awareness - Cyber Threats and Frauds", 28 Jan 2022 | https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=53185 | Quote: "Contact numbers on internet search engines may be fraudulent." | Opened |
| S3 | CloudSEK finding, IANS via OrissaPost | https://www.orissapost.com/fake-customer-care-numbers-of-top-brands-now-defrauding-indian-consumers/amp/ | 31,179 fraudulent customer-care numbers in 2022; banking and finance most targeted | Opened (article undated on page, "4 years ago"; other outlets date it Feb 2023) |
| S4 | Kerala Police advisory, Outlook India, 3 Oct 2026 | https://www.outlookindia.com/national/don-t-trust-customer-care-numbers-from-web-searches-keralam-police | "not to blindly trust customer care numbers found through internet searches" (no case counts) | Opened |
| S5 | Cyberabad Police advisory, The News Minute, 18 Jan 2020 | https://www.thenewsminute.com/telangana/googling-customer-care-numbers-be-warned-scammers-says-hyd-police-advisory-116363 | Advisory exists; case examples (e.g. Rs 1,25,800 lost to a fake Goibibo call centre). Deck cites only the warning, no figures | Opened |
| S6 | IAMAI-Kantar Internet in India report, via Business Today, 16 Jan 2025 | https://www.businesstoday.in/amp/technology/news/story/indias-internet-revolution-key-insights-from-kantar-and-iamai-report-461043-2025-01-16 | "on track to surpass 900 million active internet users by 2025"; "488 million" rural active users; "57% of users preferring to access content in regional languages" | Opened. Caveat: other coverage says the 57 % is among **urban** users; primary PDF not opened |
| S7 | NSO (MoSPI) "Elderly in India 2021", via ThePrint, 6 Aug 2021 | https://theprint.in/india/indias-elderly-population-to-rise-41-over-next-decade-to-touch-194-mn-in-2031-govt-report/710476/ | 60+ population 138 million (2021) to 194 million (2031); 10.1 % to 13.1 % | Opened |
| S8 | TRAI Press Release No. 140/2026, 27 Oct 2026 (data for end Sep 2026) | https://trai.gov.in/sites/default/files/2026-10/PR_No140of2026.pdf | Total telephone subscribers 1,367.93 million; broadband without M2M 1,013.87 million | Opened (PDF text extracted) |
| S9 | Rajya Sabha written reply, MoS Consumer Affairs B.L. Verma, via Free Press Journal, 3 Dec 2025 | https://www.freepressjournal.in/tech/nch-website-receives-over-142-lakh-grievances-disposes-of-more-than-13-lakh-in-2025-govt | 14,26,046 grievances on the National Consumer Helpline in 2025 till Oct; 13,10,102 disposed | Opened |
| S10 | Business Today, 11 Jul 2025 | https://www.businesstoday.in/personal-finance/retirement-planning/story/epfo-plans-to-improve-grievance-redressal-says-no-complaint-should-remain-unattended-for-over-7-days-484254-2025-07-11 | EPFO received "as many as 2 million grievances" in 2024-25; "over 350 million member accounts" | Opened |
| S11 | MoS Civil Aviation Murlidhar Mohol, Rajya Sabha reply, via The Tribune (updated 20 Jul 2026) | https://www.tribuneindia.com/news/india/airline-refund-complaints-more-than-triple-to-4386-in-2025-govt-data/ | Airline-reported refund complaints: 1,508 (2022), 961 (2023), 1,315 (2024), 4,386 (2025) | Opened |
| S12 | Civil Aviation Minister, Lok Sabha starred question, via Free Press Journal, 17 Aug 2026 | https://www.freepressjournal.in/mumbai/airsewa-portal-receives-over-64000-grievances-in-first-half-of-2026-resolves-998 | AirSewa: 64,641 grievances Jan to Jun 2026; 64,546 resolved | Opened |
| S13 | Ken Research, India Call Center Market 2025-2032 | https://www.kenresearch.com/industry-reports/india-call-center-market | USD 4,446 million (2025); scope: services delivered from India incl. outsourced inbound/outbound (includes overseas clients); method: desk research + 284 respondents | Opened (report page; full report paywalled) |
| S14 | IMARC, India Contact Center Software Market | https://www.imarcgroup.com/india-contact-center-software-market | USD 1.7 billion (2025) to USD 2.2 billion (2026); USD 9.6 billion by 2034 | Opened (methodology not on page) |

## Dependencies (from SPEC.md section 8 / 9a, "as checked 2026-11-29"; not re-opened for the deck)

| ID | Source | URL | Figure used |
|---|---|---|---|
| S15 | Sarvam pricing, rate limits | https://docs.sarvam.ai/api-reference-docs/getting-started/pricing · https://docs.sarvam.ai/api-reference-docs/ratelimits.md | Saaras v4 ₹0.49/min billed per second; 20 concurrent streams; HTTP 402 on no credit |
| S16 | Deepgram pricing | https://deepgram.com/pricing | Nova-3 streaming $0.0048/min (promo, was $0.0077) |
| S17 | Plivo India pricing, India calling, KYC, stream protocol | https://www.plivo.com/voice/pricing/in/ · https://plivo.com/docs/voice/concepts/india-calling · https://docs.plivo.com/docs/numbers/rent-india-numbers · https://www.plivo.com/docs/voice-agents/audio-streaming/concepts/stream-event-protocol | ₹0.38/min, 30 s pulses; number ₹200/month; Indian registered business required; sendDTMF |
| S18 | Twilio India pricing, guidelines, Stream | https://www.twilio.com/en-us/voice/pricing/in · https://www.twilio.com/en-us/guidelines/in/voice · https://www.twilio.com/docs/voice/twiml/stream | $0.0496/min mobile, $0.0699/min landline, $0.0044/min Media Streams |
| S19 | Twilio support, India toll-free | https://support.twilio.com/hc/en-us/articles/40728263317915 | Toll-free reachable only domestically |
| S20 | Exotel KYC, pricing | https://developer.exotel.com/docs/getting-started/kyc-verification · https://exotel.com/pricing/business-phone-system/ | From ₹9,999 for 5 months; business KYC |
| S21 | Anthropic Claude API model table (cached 2026-11-03; re-confirmed against the same table on 29 Nov) | Anthropic pricing page | Haiku 5.5 $0.10 / $0.50 per million tokens (≤ 100K-token prompts); Sonnet 5.5 $2 / $10; Opus 5.5 $4 / $20 |
| S22 | Google STT, AssemblyAI pricing | https://cloud.google.com/speech-to-text/pricing · https://www.assemblyai.com/pricing | Google $0.016/min (V2) |
| S23 | TRAI 2017 recommendation; TCCCPR 2018; DPDP Act 2023 | https://www.trai.gov.in/sites/default/files/2024-09/Recommendations_24_10_2017_0.pdf · https://www.trai.gov.in/sites/default/files/2025-01/RegulationUcc19072018.pdf · https://www.trai.gov.in/sites/default/files/2024-09/DPDT_11082024.pdf | Qualitative (blockers B3, B5, B6) |
| S24 | Wispr Flow API; Silero VAD; Whisper paper | https://api-docs.wisprflow.ai/quickstart · https://github.com/snakers4/silero-vad · https://ar5iv.labs.arxiv.org/html/2212.04356 | Flow API by approval; VAD ~2 MB MIT; faster-whisper small Hindi WER 38.4 (FLEURS) |

Cost-per-call arithmetic (SPEC §8d) re-checked: 36 × 0.49 = ₹17.64; 5.75 × 0.49 = ₹2.82 (−84 %); 36 × 0.38 = ₹13.68; totals ₹31.32 and ₹16.50; 16.50 / 31.32 = 0.527, so −47 %. Deepgram 36 × 0.0048 = $0.173, 5.75 × 0.0048 = $0.028. Twilio 36 × 0.0743 = $2.67. LLM 6,000 in + 500 out tokens on Haiku 5.5 ≈ $0.00085.

Derived number in the deck: 900 million × 57 % ≈ 513 million (upper bound on Indic-preferring users; inherits the S6 caveat).

## Gaps the team must fill (shown highlighted in the PDF)

| Slot in deck | What is needed | Where to look |
|---|---|---|
| Share of users who phone a company helpline in a year | A survey with stated method | LocalCircles, Ipsos/Kantar India CX studies, NCH annual report |
| Helpline calls per caller per year | Contact frequency per person | Same; or an operator/brand disclosure |
| Share of calls with long IVR + hold | Hold-time distribution for Indian helplines | ServiceNow full report (S1 parent), TRAI QoS for telecom call centres |
| Per-call cost of an Indian contact centre | Rupees per handled call, with method | NASSCOM, Ken Research full report; vendor quotes are not sources |
| Named digital-literacy partners | Organisations to approach | Team decision |
| Family-plan price | Willingness to pay | The 20 interviews planned for 2 to 6 Dec |
| Claude pricing | Confirm Haiku 5.5 rates on Anthropic's public pricing page | Before export |
| Wispr Flow usage | Confirm the team actually dictated with Flow before saying so | Team |
| [Team name], [Members] | Fill in | Team |

Not used because only a search snippet supported it (do not add without opening the source): IAMAI "886 million users / 98 % Indic", EPFiGMS "17,54,297 grievances in 2025" (Lok Sabha AU2680, PDF fetch failed), DGCA monthly complaint counts, "$0.50 per call" India contact-centre cost (statistics roundup, no method), UNFPA "149 million 60+ in 2022".
