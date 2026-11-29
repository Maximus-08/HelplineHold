# IVR trees

Content written by the lead; loader/validator owned by the sandbox.

Schema (per tree file):

- `id`, `display_name`, `numbers` (e164 strings the sandbox answers on), `start` (node id)
- `voices`: Kokoro-82M voice names for the audio generator (`ivr`, `agent`; Hindi voices
  `hf_alpha`, `hf_beta`, `hm_omega`, `hm_psi`; see `sandbox/tools/gen_audio.py`)
- `clips`: `clip_id -> {caption, lang: hi|en, tts}`. `caption` is what the sandbox sends as the
  caption event (Roman-script Hindi or English). `tts` is the text fed to the TTS (Devanagari
  for Hindi). Audio file: `sandbox/audio/<tree id>/<clip_id>.wav` (8 kHz mono PCM16).
  A clip can be replaced by a human recording with the same file name.
- `nodes`: `node_id -> {type, ...}`
  - `menu`: `prompt` (clip id), `options` (digit -> node id; keys "0"-"9", "*", "#"),
    `timeout_s`, `barge_in` (bool), `max_repeats` (default 2)
  - `message`: `prompt`, `next`
  - `input`: `prompt`, `digits`, `sensitive`, `timeout_s`, `next`
  - `hold`: uses the tree-level `hold` block, then the `agent` block
- `hold`: `hold_seconds`, `announce_every_s`, `demo_hold_seconds`, `demo_announce_every_s`,
  `announcements` (list of clip ids, played in cycle)
- `agent`: `greeting` (clip id), `lines` (list of clip ids, scripted mode)

`common.yaml` holds clips shared by every tree (`invalid_option`, `no_input_goodbye`);
audio at `sandbox/audio/common/<clip_id>.wav`.

Caption grammar for menus (docs/CONTRACTS.md §6): `<label> ke liye <d> dabayein.`
