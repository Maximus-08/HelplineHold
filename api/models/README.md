# Vendored models

## silero_vad.onnx

Voice activity detector used by `app/detectors/vad.py` (API-6, API-4). Committed to the repo
(no Git LFS, no download at build or start, SPEC P4/P5).

| Field | Value |
|---|---|
| Project | [snakers4/silero-vad](https://github.com/snakers4/silero-vad) |
| Tag | `v5.1.2` |
| URL | https://raw.githubusercontent.com/snakers4/silero-vad/v5.1.2/src/silero_vad/data/silero_vad.onnx |
| SHA-256 | `2623a2953f6ff3d2c1e61740c6cdb7168133479b267dfef114a4a3cc5bdd788f` |
| Size | 2,327,524 bytes |
| Licence | MIT (Copyright (c) 2020-present Silero Team), see https://github.com/snakers4/silero-vad/blob/v5.1.2/LICENSE |
| Retrieved | 2026-11-29 |

Model I/O, as reported by onnxruntime 1.20:

| Name | Shape | Type | Notes |
|---|---|---|---|
| `input` | `[batch, samples]` | float32 | at 8 kHz: 32 samples of context + 256 new samples = 288 |
| `state` | `[2, batch, 128]` | float32 | RNN state, carried between calls (zeros at start) |
| `sr` | scalar | int64 | 8000 or 16000 |
| `output` | `[batch, 1]` | float32 | speech probability |
| `stateN` | `[2, batch, 128]` | float32 | next state |

Verify:

```bash
sha256sum api/models/silero_vad.onnx
# 2623a2953f6ff3d2c1e61740c6cdb7168133479b267dfef114a4a3cc5bdd788f
```

If the file is missing or onnxruntime fails to load it, `SpeechProb` falls back to an
energy + spectral-flatness heuristic and reports `mode == "heuristic"`.
