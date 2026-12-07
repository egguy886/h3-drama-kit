#!/usr/bin/env python3
"""Deterministic, typed H3 v3.4-v3.6 prompt & job linter (read-only, zero API cost).

Replaces prose-only rules from SKILL.md and playbook/21-23 with executable checks:
  H3-01  NO_CJK_OUTSIDE_DIALOGUE   Zero CJK chars outside <d>...</d> tags (prevents Qwen3-VL narration leak)
  H3-02  WORD_COUNT_WINDOW         Golden range 200-280 English words (hard bounds 120-310)
  H3-03  ZERO_NEGATIVE_WORDS       Zero negative tokens outside <d>...</d> (CFG=1.0 BasicGuider)
  H3-04  BANNED_PHRASES_V36        Directional facial marks, fake purple bruises, gore excess, puppet freeze,
                                   un-drawn weapons, exaggerated face triggers, TV drama subtitle triggers,
                                   unanchored plural clone crowd words
  H3-05  DIALOGUE_LINE_LIMIT       Each <d>[Chinese]...</d> <= 16 Han chars (WARN >16, ERROR >24)
  H3-06  SHORT_WHISPER_NO_PAUSE    <d> with <= 4 Han chars must not include <pause>
  H3-07  NON_DIEGETIC_MUSIC_NA     sfx-only / dry-stem modes require non_diegetic_music: N/A
  H3-08  REF_IMAGE_BUDGET          ref_image_size == "max", <= 4 ref images, <= 1 wide-scene ref per segment
  H3-09  OPENING_LIVE_AND_MODE_B   Mounted scene ref requires live <Picture N>/<Subject N> within first 12 words
                                   of [Shot 1]; unmounted Mode B forbids architectural landmarks / Spatial lock before [Shot 1]
  H3-10  COMBAT_NO_SLOW            Combat/strike shots forbid slow / slowly / slow motion
  H3-11  OTS_SHOULDER_AXIS         Screen-left subject requires right foreground shoulder (and vice versa)
  H3-12  GEO_LAYOUT_PURITY         GEO SPATIAL LAYOUT <= 4 lines, has spatial anchors, zero character action verbs
  H3-13  SINGLE_SUBJECT_CONTACT    Single-subject close-up cannot depict choking/grabbing another person's body
  H3-14  CROSS_SEG_POSE_LOCK       Supine/lying tail cannot be followed by standing/walking-from-afar head without cut bridge
  H3-15  UNUSED_MOUNTED_REF        Every mounted ref in jobs.json (1..N) must be cited as <Picture k> in the prompt
  H3-16  EMBEDDED_INTERNAL_CUT     Single [Shot N] must not embed 'cutting to/into' or 'cuts to' (split into new [Shot])
  H3-17  RAW_NEGATIVE_ANCHOR       Dialogue segment should include positive 35mm bottom-frame-edge anchor (anti-subtitle)
  H3-18  MICRO_EXPRESSION_ANCHOR   Dialogue segment should bind '<emotion> micro expressions' for restrained acting

Usage:
  python3 scripts/prompt_lint.py <prompt.md|prompt.txt|jobs.json|dir>... [--audio-mode sfx-only|dry-stem|native-bgm] [--json]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Iterable, Sequence


class Severity(str, Enum):
    ERROR = "ERROR"
    WARN = "WARN"


class AudioMode(str, Enum):
    SFX_ONLY = "sfx-only"
    DRY_STEM = "dry-stem"
    NATIVE_BGM = "native-bgm"


@dataclass(frozen=True)
class LintFinding:
    code: str
    severity: Severity
    target: str
    message: str


@dataclass
class LintReport:
    findings: list[LintFinding] = field(default_factory=list)
    word_counts: dict[str, int] = field(default_factory=dict)

    @property
    def errors(self) -> list[LintFinding]:
        return [f for f in self.findings if f.severity == Severity.ERROR]

    @property
    def warnings(self) -> list[LintFinding]:
        return [f for f in self.findings if f.severity == Severity.WARN]

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0

    def add(self, code: str, severity: Severity, target: str, message: str) -> None:
        self.findings.append(LintFinding(code=code, severity=severity, target=target, message=message))

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "word_counts": self.word_counts,
            "findings": [
                {**asdict(f), "severity": f.severity.value}
                for f in self.findings
            ],
        }


# --- Compiled mechanical regex patterns ---

DIALOGUE_TAG_RE = re.compile(r"<d>(.*?)</d>", re.S | re.I)
CJK_RE = re.compile(r"[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]")
HAN_RE = re.compile(r"[\u4e00-\u9fff]")
EN_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['’\-][A-Za-z0-9]+)*")
NEG_EN_RE = re.compile(
    r"\b(?:no|not|never|without|nothing|none|cannot|strictly\s+no|avoid)\b|\b[A-Za-z]+n['’]t\b",
    re.I,
)

# Allow benign YAML key/values like non_diegetic_music: N/A or none-free identifiers
BENIGN_NEG_SCRUB_RE = re.compile(r"\bnon_diegetic_music\b", re.I)

BANNED_RULES: tuple[tuple[str, re.Pattern[str], Severity, str], ...] = (
    (
        "H3-04-FACIAL-DIR",
        re.compile(r"\b(?:mole|scar|birthmark|freckle|blemish)\b[^.\n]{0,35}\b(?:left|right)\b|\b(?:left|right)\s+(?:cheek|eye|eyebrow|temple)\s+(?:mole|scar|birthmark)\b", re.I),
        Severity.ERROR,
        "Directional facial mark in prompt causes left/right drift or mirrored dots; leave facial marks to ref_image_size=max portrait.",
    ),
    (
        "H3-04-FAKE-BRUISE",
        re.compile(r"\bpurplish[- ]blue\s+(?:choke\s+)?bruises?\b|\bbright\s+purple\s+bruises?\b", re.I),
        Severity.ERROR,
        "Text-painted purplish-blue bruises on clean refs render as fake purple paint rings; split a bruised state ref or use subtle 'faint reddish pressure mark'.",
    ),
    (
        "H3-04-GORE-EXCESS",
        re.compile(r"\b(?:blood\s+foam|gushing\s+blood|pool\s+of\s+crimson\s+blood|fountain\s+of\s+blood)\b", re.I),
        Severity.ERROR,
        "Excessive gore phrase triggers horror distortions; use restrained 'thin dark crimson streak at corner of lip' or 'faint dark stain'.",
    ),
    (
        "H3-04-PUPPET-FREEZE",
        re.compile(r"\b(?:completely\s+frozen|dead\s+still|lips\s+pressed\s+shut|frozen\s+motionless)\b", re.I),
        Severity.ERROR,
        "Stiffening/puppet phrase kills camera travel and natural micro-expressions; replace with living breath/weight cues.",
    ),
    (
        "H3-04-HIDDEN-WEAPON",
        re.compile(r"\b(?:concealed|hidden|tucked[- ]away)\s+(?:waist\s+|sleeve\s+|boot\s+)?(?:hatchet|dagger|blade|knife|axe|weapon|pistol)\b", re.I),
        Severity.ERROR,
        "Naming an un-drawn concealed weapon causes H3 to render it in the character's hand.",
    ),
    (
        "H3-04-EXAGGERATED-FACE",
        re.compile(r"\b(?:eyes\s+snap\s+wide|mouth\s+gasping\s+open|jaw\s+drops\s+wide)\b", re.I),
        Severity.ERROR,
        "Over-exaggerated facial cue triggers grotesque grinning; bind restrained '<emotion> micro expressions'.",
    ),
    (
        "H3-04-TV-DRAMA-TAG",
        re.compile(r"\b(?:Ming[- ]dynasty\s+TV\s+drama|Chinese\s+TV\s+drama|historical\s+drama\s+series|television\s+drama)\b", re.I),
        Severity.ERROR,
        "TV-drama genre tag boosts baked-in Chinese subtitle priors; use physical 35mm cinema camera/material terms.",
    ),
    (
        "H3-04-CLONE-CROWD",
        re.compile(r"\b(?:sailors|deckhands|guards|crowd|crewmen|bystanders|soldiers|onlookers)\b", re.I),
        Severity.ERROR,
        "Unanchored plural crowd noun triggers rows of identical clone extras; use 1-2 named mounted refs or dark bokeh background.",
    ),
    (
        "H3-04-MOUTH-OBJECT",
        re.compile(r"\b(?:ginger\s+slice|pill|herb|tablet)\b[^.\n]{0,30}\b(?:between\s+(?:her|his)\s+(?:lips|teeth)|clenched\s+in\s+(?:her|his)\s+teeth|visible\s+in\s+(?:her|his)\s+mouth)\b", re.I),
        Severity.ERROR,
        "Small object held visibly between lips/teeth renders like a potato chip; swallow/conceal behind damp cloth instead.",
    ),
)

COMBAT_RE = re.compile(
    r"\b(?:slashes?|chops?|strikes?|punches?|kicks?|parr(?:y|ies)|stabs?|lunges?|hatchet|blade\s+clashes?|axe\s+swings?|whip-fast|blocks?\s+the\s+blow|impacts?)\b",
    re.I,
)
SLOW_RE = re.compile(r"\b(?:slow[- ]motion|slowly|slow\s+(?:down|swing|strike|slash|chop|punch|kick|blow))\b", re.I)

SHOT_SPLIT_RE = re.compile(r"(?=\[Shot\s+\d+[^\]]*\])", re.I)
SHOT_HEADER_RE = re.compile(r"\[Shot\s+(\d+)[^\]]*\]", re.I)
LIVE_TAG_RE = re.compile(r"<(?:Picture|Subject)\s+\d+>", re.I)

MODE_B_ARCH_RE = re.compile(
    r"\b(?:wooden\s+(?:entry\s+)?stairs|iron\s+cage|porthole|stone\s+arch|dock\s+pier|full\s+ship\s+deck|entire\s+cabin\s+layout)\b",
    re.I,
)
SPATIAL_LOCK_HDR_RE = re.compile(r"^\s*Spatial\s+lock\s*:", re.I | re.M)

GEO_BLOCK_RE = re.compile(
    r"(?:^|\n)(?:#{1,4}\s*)?GEO\s+SPATIAL\s+LAYOUT[^\n]*\n(.*?)(?=\n\s*\n|\n\[Shot\s+1|\n(?:subject_definitions|shots|overall_soundscape|non_diegetic_music)\s*:|\Z)",
    re.I | re.S,
)
GEO_ANCHOR_RE = re.compile(r"\b(?:screen[- ]left|screen[- ]right|frame[- ]left|frame[- ]right|center|centre|180|key\s+light|axis)\b", re.I)
GEO_ACTION_VERB_RE = re.compile(
    r"\b(?:lunges?|slashes?|grabs?|chokes?|whispers?|shouts?|runs?|walks?|draws?\s+(?:a|his|her)|strikes?|kneels?|collapses?|turns?\s+to)\b",
    re.I,
)

MUSIC_FIELD_RE = re.compile(r"non_diegetic_music\s*:\s*([^\n]+)", re.I)

SINGLE_CU_RE = re.compile(r"\b(?:extreme\s+close-up|tight\s+close-up|single\s+close-up|solo\s+close-up)\s+of\s+<(?:Picture|Subject)\s+\d+>", re.I)
TWO_SHOT_RE = re.compile(r"\b(?:two[- ]shot|both\s+<(?:Picture|Subject)|<(?:Picture|Subject)\s+\d+>\s+and\s+<(?:Picture|Subject)\s+\d+>|over[- ]the[- ]shoulder|shoulder[- ]to[- ]shoulder|<0\.8m|within\s+arm'?s\s+reach)\b", re.I)
CONTACT_VERB_RE = re.compile(r"\b(?:chok(?:e|es|ing)|strangl(?:e|es|ing)|grips?\s+(?:his|her)\s+(?:throat|neck|wrist)|grabs?\s+(?:his|her)\s+(?:throat|neck|collar|wrist)|pins?\s+(?:him|her))\b", re.I)

SUPINE_TAIL_RE = re.compile(r"\b(?:lying\s+flat|supine|collapsed\s+on\s+the\s+(?:deck|floor|planks)|sprawled\s+on\s+the\s+(?:deck|floor|planks)|slumped\s+flat)\b", re.I)
WALK_IN_HEAD_RE = re.compile(r"\b(?:walks?\s+in\s+from|strides?\s+(?:in|across)\s+from|enters?\s+from\s+afar|stands?\s+tall\s+across)\b", re.I)
TRANSITION_BRIDGE_RE = re.compile(r"\b(?:match\s+cut|flash\s+wipe|lightning\s+flash|threshold|different\s+room|new\s+location|cuts?\s+to\s+(?:exterior|interior)|later|next\s+morning)\b", re.I)

WIDE_SCENE_REF_RE = re.compile(r"(?:^|[/_\-])(?:S\d+|N-[A-Z0-9]+).*(?:WIDE|DECK|HOLD|HELM|HALL|PROW|EXT|INT)", re.I)
SCENE_REF_ID_RE = re.compile(r"(?:^|[/_\-])(?:S\d{2}|N-[A-Z0-9\-]+)", re.I)
EMBEDDED_CUT_RE = re.compile(r"\b(?:cutting\s+(?:to|into)|cuts\s+to|hard\s+cuts?\s+to)\b", re.I)
RAW_BOTTOM_ANCHOR_RE = re.compile(r"bottom\s+frame\s+edge|lower\s+frame\s+edge", re.I)
MICRO_EXPR_RE = re.compile(r"\bmicro[- ]expressions?\b", re.I)


def strip_dialogue(text: str) -> str:
    return DIALOGUE_TAG_RE.sub(" ", text)


def extract_shots(text: str) -> list[tuple[int, str]]:
    chunks = SHOT_SPLIT_RE.split(text)
    shots: list[tuple[int, str]] = []
    for chunk in chunks:
        m = SHOT_HEADER_RE.match(chunk.strip())
        if m:
            shots.append((int(m.group(1)), chunk.strip()))
    return shots


def lint_prompt_text(
    text: str,
    target: str,
    report: LintReport,
    *,
    audio_mode: AudioMode = AudioMode.SFX_ONLY,
    refs: Sequence[str] | None = None,
    ref_image_size: str | None = None,
    has_scene_ref: bool | None = None,
) -> None:
    """Validate a single H3 v3.5/v3.6 segment prompt string."""
    # Strip optional bilingual CN blocks if present
    en_text = re.sub(r"<!--\s*CN\s*-->.*?<!--\s*/CN\s*-->", "", text, flags=re.S)
    outside_dialogue = strip_dialogue(en_text)

    # H3-01: Zero CJK outside <d>...</d>
    cjk_hits = CJK_RE.findall(outside_dialogue)
    if cjk_hits:
        sample = "".join(cjk_hits[:12])
        report.add(
            "H3-01",
            Severity.ERROR,
            target,
            f"Found {len(cjk_hits)} CJK char(s) outside <d>...</d> ('{sample}'): MiniMax H3 reads CJK outside <d> as voiceover.",
        )

    # H3-02: Word count window (200-280 golden, 120-310 hard bounds)
    words = EN_WORD_RE.findall(outside_dialogue)
    wc = len(words)
    report.word_counts[target] = wc
    if wc < 120:
        report.add("H3-02", Severity.ERROR, target, f"Prompt has {wc} English words (<120 hard min; golden window 200-280).")
    elif wc > 310:
        report.add("H3-02", Severity.ERROR, target, f"Prompt has {wc} English words (>310 hard max; dilutes Qwen3-VL attention; target 200-280).")
    elif wc < 200 or wc > 280:
        report.add("H3-02", Severity.WARN, target, f"Prompt has {wc} English words (outside golden 200-280 window).")

    # H3-03: Zero negative words outside <d>
    neg_scan = BENIGN_NEG_SCRUB_RE.sub(" ", outside_dialogue)
    neg_hits = sorted({m.group(0) for m in NEG_EN_RE.finditer(neg_scan)})
    if neg_hits:
        report.add(
            "H3-03",
            Severity.ERROR,
            target,
            f"Negative word(s) outside <d> ({', '.join(neg_hits[:8])}): ineffective/harmful under CFG=1.0 BasicGuider; rewrite affirmatively.",
        )

    # H3-04: Banned v3.4-v3.6 phrases
    for code, rx, sev, msg in BANNED_RULES:
        for m in rx.finditer(outside_dialogue):
            if code == "H3-04-CLONE-CROWD":
                prefix = outside_dialogue[max(0, m.start() - 12):m.start()]
                if re.search(r"\b(?:one|two|1|2)\s+$", prefix, re.I):
                    continue
            report.add(code, sev, target, f"Matched '{m.group(0)}': {msg}")
            break

    # H3-05 & H3-06: Dialogue line length & short-whisper pause rule
    for idx, dm in enumerate(DIALOGUE_TAG_RE.finditer(en_text), 1):
        inner = dm.group(1)
        inner_clean = re.sub(r"\[[^\]]+\]|<[^>]+>", "", inner).strip()
        han_cnt = len(HAN_RE.findall(inner_clean))
        if han_cnt > 24:
            report.add("H3-05", Severity.ERROR, target, f"Dialogue #{idx} has {han_cnt} Han chars (>24 hard max; split to <=16 chars/shot).")
        elif han_cnt > 16:
            report.add("H3-05", Severity.WARN, target, f"Dialogue #{idx} has {han_cnt} Han chars (>16 target; boosts baked-in subtitle prior).")
        if 0 < han_cnt <= 4 and re.search(r"<pause\b", inner, re.I):
            report.add("H3-06", Severity.ERROR, target, f"Dialogue #{idx} is a <=4-char whisper ('{inner_clean}') with <pause>; triggers audio echo repeat.")

    # H3-07: non_diegetic_music: N/A under sfx-only / dry-stem
    if audio_mode in (AudioMode.SFX_ONLY, AudioMode.DRY_STEM):
        mm = MUSIC_FIELD_RE.search(en_text)
        if mm is None:
            report.add("H3-07", Severity.ERROR, target, f"Missing 'non_diegetic_music: N/A' field required by audio_mode={audio_mode.value}.")
        elif mm.group(1).strip().upper() != "N/A":
            report.add("H3-07", Severity.ERROR, target, f"non_diegetic_music is '{mm.group(1).strip()}' (must be 'N/A' under {audio_mode.value}).")

    # H3-08: Ref image budget, ref_image_size, conflicting wide scenes
    inferred_scene_ref = has_scene_ref
    if refs is not None:
        if len(refs) > 4:
            report.add("H3-08", Severity.ERROR, target, f"Mounted {len(refs)} reference images (max 4; unmount wide scene ref on close/medium segments).")
        wide_refs = [r for r in refs if WIDE_SCENE_REF_RE.search(str(r))]
        scene_refs = [r for r in refs if SCENE_REF_ID_RE.search(str(r))]
        if len(wide_refs) >= 2:
            report.add("H3-08", Severity.ERROR, target, f"Mounted {len(wide_refs)} conflicting wide-scene refs simultaneously ({', '.join(wide_refs)}).")
        if inferred_scene_ref is None:
            inferred_scene_ref = bool(scene_refs or wide_refs)
        # H3-15: Every mounted ref (1..N) must be cited as <Picture idx> in the prompt
        for idx, ref_name in enumerate(refs, 1):
            if not re.search(rf"<Picture\s+{idx}\b", en_text, re.I):
                report.add(
                    "H3-15",
                    Severity.ERROR,
                    target,
                    f"Mounted ref #{idx} ('{ref_name}') is never cited as <Picture {idx}> in prompt; either bind it or unmount it.",
                )
    if ref_image_size is not None and str(ref_image_size).lower() != "max":
        report.add("H3-08", Severity.ERROR, target, f"ref_image_size='{ref_image_size}' (must be 'max' so portrait refs carry fine detail).")

    # H3-09: Shot 1 live-action opening & Mode B pre-shot landmark leak
    shots = extract_shots(en_text)
    if shots:
        first_shot_pos = en_text.find(shots[0][1])
        header_before_shot1 = en_text[:first_shot_pos] if first_shot_pos > 0 else ""
        shot1_body = SHOT_HEADER_RE.sub("", shots[0][1], count=1).strip()
        first_12_words = " ".join(shot1_body.split()[:12])
        if inferred_scene_ref is True and not LIVE_TAG_RE.search(first_12_words):
            report.add(
                "H3-09",
                Severity.ERROR,
                target,
                "Scene ref is mounted, but [Shot 1] does not anchor a live <Picture N>/<Subject N> within its first 12 words (causes 0.5-1.5s static backdrop flash).",
            )
        if inferred_scene_ref is False:
            if SPATIAL_LOCK_HDR_RE.search(header_before_shot1):
                report.add("H3-09", Severity.ERROR, target, "Mode B (unmounted scene ref) must omit pre-[Shot 1] 'Spatial lock:' header to prevent empty architectural lead-in frames.")
            arch_hit = MODE_B_ARCH_RE.search(header_before_shot1)
            if arch_hit:
                report.add("H3-09", Severity.ERROR, target, f"Mode B header before [Shot 1] names wide architectural landmark '{arch_hit.group(0)}'; triggers 1-2s empty-room opening.")

    # H3-10, H3-11, H3-13: Per-shot checks
    shot_iter = shots if shots else [(1, en_text)]
    for shot_no, shot_text in shot_iter:
        shot_outside = strip_dialogue(shot_text)
        loc = f"{target}[Shot {shot_no}]"
        # H3-10: Combat shots forbid slow
        if COMBAT_RE.search(shot_outside) and SLOW_RE.search(shot_outside):
            report.add("H3-10", Severity.ERROR, loc, f"Combat/strike shot uses '{SLOW_RE.search(shot_outside).group(0)}'; use snappy real-time 24fps impact.")
        # H3-11: OTS opposite-side shoulder axis
        if re.search(r"screen[- ]left|frame[- ]left", shot_outside, re.I) and re.search(r"\bleft\s+foreground\s+(?:edge\s+)?shoulder|\bblurred\s+shoulder\s+(?:at|on)\s+(?:the\s+)?left\s+foreground", shot_outside, re.I):
            report.add("H3-11", Severity.ERROR, loc, "OTS axis violation: screen-left subject paired with left foreground shoulder (must be right foreground edge).")
        if re.search(r"screen[- ]right|frame[- ]right", shot_outside, re.I) and re.search(r"\bright\s+foreground\s+(?:edge\s+)?shoulder|\bblurred\s+shoulder\s+(?:at|on)\s+(?:the\s+)?right\s+foreground", shot_outside, re.I):
            report.add("H3-11", Severity.ERROR, loc, "OTS axis violation: screen-right subject paired with right foreground shoulder (must be left foreground edge).")
        # H3-13: Single-subject close-up contact
        if SINGLE_CU_RE.search(shot_outside) and CONTACT_VERB_RE.search(shot_outside) and not TWO_SHOT_RE.search(shot_outside):
            report.add("H3-13", Severity.ERROR, loc, "Single-subject close-up depicts choking/grabbing contact without both subjects in frame (<0.8m two-shot required; prevents self-choking artifact).")
        # H3-16: Embedded internal cut inside a single [Shot N]
        cut_m = EMBEDDED_CUT_RE.search(shot_outside)
        if cut_m:
            report.add("H3-16", Severity.ERROR, loc, f"Embedded cut '{cut_m.group(0)}' inside a single [Shot {shot_no}]; split into separate [Shot] blocks.")

    # H3-17 & H3-18: Dialogue segment anti-subtitle bottom anchor & micro-expressions cue
    if DIALOGUE_TAG_RE.search(en_text):
        if not RAW_BOTTOM_ANCHOR_RE.search(outside_dialogue):
            report.add("H3-17", Severity.WARN, target, "Dialogue segment lacks clean bottom/lower frame edge positive anchor to reduce baked-in subtitles.")
        if not MICRO_EXPR_RE.search(outside_dialogue):
            report.add("H3-18", Severity.WARN, target, "Dialogue segment lacks '<emotion> micro expressions' anchor for restrained H3 facial acting.")

    # H3-12: GEO SPATIAL LAYOUT purity
    gm = GEO_BLOCK_RE.search(outside_dialogue)
    if gm:
        geo_lines = [ln.strip() for ln in gm.group(1).splitlines() if ln.strip()]
        if len(geo_lines) > 4:
            report.add("H3-12", Severity.ERROR, target, f"GEO SPATIAL LAYOUT has {len(geo_lines)} lines (max 4 pure-landmark lines).")
        geo_joined = "\n".join(geo_lines)
        if not GEO_ANCHOR_RE.search(geo_joined):
            report.add("H3-12", Severity.ERROR, target, "GEO SPATIAL LAYOUT missing spatial anchors (screen-left/center/screen-right/180°/key light).")
        act_hit = GEO_ACTION_VERB_RE.search(geo_joined)
        if act_hit:
            report.add("H3-12", Severity.ERROR, target, f"GEO SPATIAL LAYOUT leaks character action verb '{act_hit.group(0)}'; keep pure static landmarks only.")


def lint_sequence_continuity(segments: Sequence[tuple[str, str]], report: LintReport) -> None:
    """H3-14: Check cross-segment pose continuity across ordered (name, text) segment pairs."""
    for idx in range(len(segments) - 1):
        name_a, text_a = segments[idx]
        name_b, text_b = segments[idx + 1]
        shots_a = extract_shots(text_a)
        shots_b = extract_shots(text_b)
        tail_a = shots_a[-1][1] if shots_a else text_a[-500:]
        head_b = shots_b[0][1] if shots_b else text_b[:500]
        if SUPINE_TAIL_RE.search(tail_a) and WALK_IN_HEAD_RE.search(head_b) and not TRANSITION_BRIDGE_RE.search(tail_a + "\n" + head_b):
            report.add(
                "H3-14",
                Severity.ERROR,
                f"{name_a}->{name_b}",
                "Previous segment ends supine/collapsed, but next [Shot 1] opens walking/standing from afar without a scene transition bridge.",
            )


def lint_jobs_json(path: Path, report: LintReport, audio_mode: AudioMode) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    jobs = data if isinstance(data, list) else data.get("jobs") or data.get("segments") or []
    ordered: list[tuple[str, str]] = []
    for i, job in enumerate(jobs, 1):
        if not isinstance(job, dict):
            continue
        name = str(job.get("name") or job.get("id") or f"job_{i:02d}")
        prompt = job.get("prompt") or job.get("text") or ""
        if not prompt and job.get("prompt_file"):
            pf = (path.parent / job["prompt_file"])
            if pf.is_file():
                prompt = pf.read_text(encoding="utf-8")
            else:
                report.add("H3-00", Severity.ERROR, f"{path.name}:{name}", f"Missing prompt_file: {job['prompt_file']}")
                continue
        refs = job.get("refs") or job.get("ref_images") or job.get("images")
        ref_size = job.get("ref_image_size")
        has_scene = job.get("has_scene_ref")
        lint_prompt_text(
            prompt,
            f"{path.name}:{name}",
            report,
            audio_mode=audio_mode,
            refs=refs,
            ref_image_size=ref_size,
            has_scene_ref=has_scene,
        )
        ordered.append((name, prompt))
    lint_sequence_continuity(ordered, report)


def collect_paths(raw_paths: Iterable[str]) -> list[Path]:
    out: list[Path] = []
    for p_str in raw_paths:
        p = Path(p_str)
        if p.is_dir():
            for ext in ("*.md", "*.txt", "*.json"):
                out.extend(sorted(p.glob(ext)))
        else:
            out.append(p)
    return out


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="H3 v3.6 typed prompt & jobs linter.")
    ap.add_argument("paths", nargs="+", help="Prompt files (.md/.txt), jobs.json, or directory")
    ap.add_argument("--audio-mode", choices=[m.value for m in AudioMode], default=AudioMode.SFX_ONLY.value)
    ap.add_argument("--has-scene-ref", choices=["auto", "true", "false"], default="auto")
    ap.add_argument("--json", action="store_true", help="Emit machine-readable JSON report")
    args = ap.parse_args(argv)

    audio_mode = AudioMode(args.audio_mode)
    has_scene_override = None if args.has_scene_ref == "auto" else (args.has_scene_ref == "true")
    report = LintReport()
    ordered_text_files: list[tuple[str, str]] = []

    for p in collect_paths(args.paths):
        if not p.is_file():
            report.add("H3-00", Severity.ERROR, str(p), "File not found.")
            continue
        if p.suffix.lower() == ".json":
            lint_jobs_json(p, report, audio_mode)
        else:
            txt = p.read_text(encoding="utf-8")
            lint_prompt_text(txt, p.name, report, audio_mode=audio_mode, has_scene_ref=has_scene_override)
            ordered_text_files.append((p.name, txt))

    if len(ordered_text_files) > 1:
        lint_sequence_continuity(ordered_text_files, report)

    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        for f in report.findings:
            icon = "❌" if f.severity == Severity.ERROR else "⚠ "
            print(f"{icon} [{f.code}] {f.target}: {f.message}")
        print(f"\nSummary: {len(report.errors)} errors, {len(report.warnings)} warnings | words={report.word_counts}")

    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
