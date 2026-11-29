"""IVR tree loader and validator (SBX-1).

Schema: sandbox/trees/README.md. Every tree file plus common.yaml is parsed into pydantic
models with extra="forbid"; cross references (node -> node, node -> clip, hold/agent -> clip)
and option digit keys are checked. `load_all()` raises TreeError with every problem found.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Literal, Union

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

SANDBOX_DIR = Path(__file__).resolve().parent.parent
TREES_DIR = SANDBOX_DIR / "trees"
AUDIO_DIR = SANDBOX_DIR / "audio"

DIGIT_KEYS = set("0123456789*#")
E164 = re.compile(r"^\+[1-9]\d{6,14}$")
ID = re.compile(r"^[a-z][a-z0-9_]*$")


class TreeError(Exception):
    pass


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Clip(_M):
    lang: Literal["hi", "en"]
    caption: str = Field(min_length=1)
    tts: str = Field(min_length=1)


class Voices(_M):
    ivr: str = "hf_beta"   # Kokoro-82M voice name, see sandbox/tools/gen_audio.py
    agent: str | None = None


class MenuNode(_M):
    type: Literal["menu"]
    prompt: str
    options: dict[str, str] = Field(min_length=1)
    timeout_s: float = Field(default=6, gt=0)
    barge_in: bool = False
    max_repeats: int = Field(default=2, ge=0)

    @field_validator("options", mode="before")
    @classmethod
    def _keys_as_str(cls, v):
        # YAML `{1: x}` gives int keys; the trees quote them, but be tolerant.
        if isinstance(v, dict):
            return {str(k): val for k, val in v.items()}
        return v

    @field_validator("options")
    @classmethod
    def _digit_keys(cls, v: dict[str, str]):
        bad = [k for k in v if k not in DIGIT_KEYS]
        if bad:
            raise ValueError(f"option keys must be one of 0-9 * #, got {bad}")
        return v


class MessageNode(_M):
    type: Literal["message"]
    prompt: str
    next: str


class InputNode(_M):
    type: Literal["input"]
    prompt: str
    digits: int = Field(ge=1, le=20)
    sensitive: bool = False
    timeout_s: float = Field(default=10, gt=0)
    max_repeats: int = Field(default=2, ge=0)
    next: str


class HoldNode(_M):
    type: Literal["hold"]


Node = Annotated[Union[MenuNode, MessageNode, InputNode, HoldNode], Field(discriminator="type")]


class Hold(_M):
    hold_seconds: float = Field(gt=0)
    announce_every_s: float = Field(gt=0)
    demo_hold_seconds: float = Field(gt=0)
    demo_announce_every_s: float = Field(gt=0)
    announcements: list[str] = Field(default_factory=list)


class Agent(_M):
    greeting: str
    lines: list[str] = Field(default_factory=list)


class Tree(_M):
    id: str
    display_name: str
    numbers: list[str] = Field(min_length=1)
    voices: Voices = Voices()
    start: str
    clips: dict[str, Clip] = Field(min_length=1)
    nodes: dict[str, Node] = Field(min_length=1)
    hold: Hold | None = None
    agent: Agent | None = None

    @field_validator("numbers")
    @classmethod
    def _e164(cls, v):
        for n in v:
            if not E164.match(n):
                raise ValueError(f"not an E.164 number: {n!r}")
        return v


class Common(_M):
    id: Literal["common"]
    voices: Voices = Voices()
    clips: dict[str, Clip]


REQUIRED_COMMON = ("invalid_option", "no_input_goodbye")


def _check_tree(t: Tree, common: Common) -> list[str]:
    errs: list[str] = []
    p = f"{t.id}:"
    if not ID.match(t.id):
        errs.append(f"{p} bad tree id")
    for cid in t.clips:
        if not ID.match(cid):
            errs.append(f"{p} bad clip id {cid!r}")
    if t.start not in t.nodes:
        errs.append(f"{p} start node {t.start!r} does not exist")

    def clip(ref: str, where: str):
        if ref not in t.clips:
            errs.append(f"{p} {where}: unknown clip {ref!r}")

    def node(ref: str, where: str):
        if ref not in t.nodes:
            errs.append(f"{p} {where}: unknown node {ref!r}")

    has_hold = False
    for nid, n in t.nodes.items():
        if isinstance(n, HoldNode):
            has_hold = True
            continue
        clip(n.prompt, f"node {nid}.prompt")
        if isinstance(n, MenuNode):
            for d, target in n.options.items():
                node(target, f"node {nid}.options[{d}]")
        else:
            node(n.next, f"node {nid}.next")
    if has_hold:
        if t.hold is None:
            errs.append(f"{p} has a hold node but no `hold` block")
        if t.agent is None:
            errs.append(f"{p} has a hold node but no `agent` block")
    if t.hold:
        if not t.hold.announcements:
            errs.append(f"{p} hold.announcements is empty")
        for a in t.hold.announcements:
            clip(a, "hold.announcements")
    if t.agent:
        clip(t.agent.greeting, "agent.greeting")
        for line in t.agent.lines:
            clip(line, "agent.lines")
    # Reachability: every node should be reachable from start (warn as error: a typo'd
    # target usually shows up here as an orphan).
    seen, stack = set(), [t.start] if t.start in t.nodes else []
    while stack:
        nid = stack.pop()
        if nid in seen or nid not in t.nodes:
            continue
        seen.add(nid)
        n = t.nodes[nid]
        if isinstance(n, MenuNode):
            stack.extend(n.options.values())
        elif isinstance(n, (MessageNode, InputNode)):
            stack.append(n.next)
    for nid in t.nodes:
        if nid not in seen:
            errs.append(f"{p} node {nid!r} is unreachable from start")
    return errs


class TreeSet:
    """All validated trees plus the common clips."""

    def __init__(self, trees: dict[str, Tree], common: Common):
        self.trees = trees
        self.common = common
        self.by_number = {n: t.id for t in trees.values() for n in t.numbers}

    def clip_refs(self) -> list[tuple[str, str, Clip, str]]:
        """(audio_dir_name, clip_id, clip, voice) for every clip, common included."""
        out = []
        for t in self.trees.values():
            for cid, c in t.clips.items():
                is_agent = cid.startswith("agent_")
                voice = (t.voices.agent or t.voices.ivr) if is_agent else t.voices.ivr
                out.append((t.id, cid, c, voice))
        for cid, c in self.common.clips.items():
            out.append(("common", cid, c, self.common.voices.ivr))
        return out


def _read_yaml(path: Path):
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise TreeError(f"{path.name}: YAML error: {e}") from e


def load_all(trees_dir: Path = TREES_DIR) -> TreeSet:
    errs: list[str] = []
    common_path = trees_dir / "common.yaml"
    if not common_path.exists():
        raise TreeError("common.yaml missing")
    try:
        common = Common.model_validate(_read_yaml(common_path))
    except ValidationError as e:
        raise TreeError(f"common.yaml: {e}") from e
    for req in REQUIRED_COMMON:
        if req not in common.clips:
            errs.append(f"common: missing clip {req!r}")

    trees: dict[str, Tree] = {}
    numbers: dict[str, str] = {}
    files = sorted(p for p in trees_dir.glob("*.yaml") if p.name != "common.yaml")
    if not files:
        errs.append("no tree files found")
    for path in files:
        try:
            t = Tree.model_validate(_read_yaml(path))
        except (ValidationError, TreeError) as e:
            errs.append(f"{path.name}: {e}")
            continue
        if t.id != path.stem:
            errs.append(f"{path.name}: id {t.id!r} must match the file name")
        if t.id in trees or t.id == "common":
            errs.append(f"{path.name}: duplicate tree id {t.id!r}")
        for n in t.numbers:
            if n in numbers:
                errs.append(f"{path.name}: number {n} already used by {numbers[n]}")
            numbers[n] = t.id
        errs.extend(_check_tree(t, common))
        trees[t.id] = t
    if errs:
        raise TreeError("; ".join(errs))
    return TreeSet(trees, common)


def clip_path(dir_name: str, clip_id: str, audio_dir: Path = AUDIO_DIR) -> Path:
    return audio_dir / dir_name / f"{clip_id}.wav"
