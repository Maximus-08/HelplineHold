"""Timing constants (audio seconds) shared by the engine and the sample renderer."""
CLIP_GAP_S = 1.2           # >= 1 s silence between two consecutive clips (contract: >= 1 s)
NEXT_PROMPT_GAP_S = 0.8    # after a digit is accepted, before the next node's prompt
ANNOUNCE_GAP_S = 1.0       # silence before/after a hold announcement (music paused)
PICKUP_SILENCE_S = 1.5     # after agent pickup, before the greeting
RING_DELAY_S = 1.0         # ringing -> start
AUTO_LINE_GAP_S = 6.0      # auto (no agent tab) scripted lines, gap between lines
