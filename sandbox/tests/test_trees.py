import shutil
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from app import main, trees as trees_mod
from app.audio import ClipStore
from app.trees import TREES_DIR, TreeError, load_all


def test_all_trees_validate():
    ts = load_all()
    assert set(ts.trees) == {"airline_refund", "credit_card", "pf_transfer"}
    assert ts.by_number["+9118005550101"] == "airline_refund"
    assert not ClipStore(ts).missing  # every referenced clip WAV exists and is 8 kHz mono PCM16


def _broken_copy(tmp_path: Path, mutate) -> Path:
    d = tmp_path / "trees"
    shutil.copytree(TREES_DIR, d)
    p = d / "airline_refund.yaml"
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    mutate(data)
    p.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return d


@pytest.mark.parametrize("mutate,needle", [
    (lambda t: t["nodes"]["main"]["options"].update({"3": "nowhere"}), "unknown node 'nowhere'"),
    (lambda t: t["nodes"]["main"]["options"].update({"x": "main"}), "option keys"),
    (lambda t: t["nodes"]["main"].update({"prompt": "no_such_clip"}), "unknown clip"),
    (lambda t: t.update({"start": "nope"}), "start node"),
    (lambda t: t["nodes"]["main"].update({"type": "bogus"}), "airline_refund.yaml"),
    (lambda t: t["nodes"]["main"].update({"extra_field": 1}), "extra"),
    (lambda t: t["hold"].update({"announcements": ["missing_clip"]}), "unknown clip"),
    (lambda t: t["nodes"].update({"orphan": {"type": "message", "prompt": "main", "next": "main"}}),
     "unreachable"),
])
def test_broken_tree_fails(tmp_path, mutate, needle):
    with pytest.raises(TreeError) as e:
        load_all(_broken_copy(tmp_path, mutate))
    assert needle in str(e.value)


def test_healthz_ok():
    with TestClient(main.app) as c:
        r = c.get("/healthz")
        assert r.status_code == 200 and r.json()["ok"] is True
        d = c.get("/directory").json()
        assert {"e164": "+9118005550101", "tree": "airline_refund",
                "display_name": "SkyWay Airlines (simulated)"} in d


def test_healthz_503_on_bad_tree(tmp_path, monkeypatch):
    bad = _broken_copy(tmp_path, lambda t: t["nodes"]["main"]["options"].update({"3": "nowhere"}))
    monkeypatch.setattr(trees_mod, "TREES_DIR", bad)
    with TestClient(main.app) as c:
        r = c.get("/healthz")
        assert r.status_code == 503
        assert "nowhere" in r.json()["errors"][0]
    monkeypatch.undo()
    main.load()


def test_healthz_503_on_missing_audio(tmp_path, monkeypatch):
    audio = tmp_path / "audio"
    shutil.copytree(trees_mod.AUDIO_DIR, audio)
    (audio / "airline_refund" / "main.wav").unlink()
    monkeypatch.setattr(trees_mod, "AUDIO_DIR", audio)
    with TestClient(main.app) as c:
        r = c.get("/healthz")
        assert r.status_code == 503
        assert any("airline_refund/main.wav" in e for e in r.json()["errors"])
    monkeypatch.undo()
    main.load()
