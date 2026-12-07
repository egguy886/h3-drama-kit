---
name: h3-drama-kit
description: >-
  Compile and lint MiniMax H3 15s video segment prompts, jobs, and ComfyUI U24 workflows.
  Run scripts/prompt_lint.py and scripts/shot_lint.py before rendering.
---

# H3 Drama Kit

Run `python3 scripts/prompt_lint.py <files_or_jobs.json> --audio-mode sfx-only` and `python3 scripts/shot_lint.py <EP>` to enforce all mechanical constraints (language purity, 200-280 English word window, zero negative words, banned v3.6 tokens, <=16-char `<d>` lines, `non_diegetic_music: N/A`, `ref_image_size="max"`, <=4 refs, Mode A/B opening rules, combat speed, OTS axis, 4-line pure-landmark GEO, contact framing, pose continuity).

## Irreducible Director & Cinematographer Judgment Calls

Only keep what linters cannot judge:

1. **Choose the right 3-tier seam per segment boundary (`Seg N -> Seg N+1`)**:
   - **Mode 1 (`Hybrid + PREV_TAIL`)**: Same enclosed space or continuous prop/posture state. End `Seg N`'s last 1.5s on a stable physical beat without trailing dialogue; start `Seg N+1 [Shot 1]` continuing directly from `<Picture 1>` (tail frame) without re-establishing the room.
   - **Mode 2 (Same-scene rhythmic cut)**: Never flat-cut medium-to-medium. Jump at least two shot scales with a >=45-degree camera axis shift, match-on-action or eyeline match, and keep an unbroken shared ambient sound bed.
   - **Mode 3 (Cross-space / cross-time bridge)**: Use one of four film bridges instead of a slideshow cut: warm/cold threshold contrast, geometric/motion match cut, natural physical occlusion/lightning flash wipe, or prop/sound bridge.

2. **Camera physics & causal realism**:
   - Give the camera physical motivation: gentle ocean-swell handheld roll on boats (never tripod-flat), snappy 24fps short impact + 85mm micro-expression counter-shot for combat (1 crisp collision per 15s), shallow-DOF 85mm creeping push-in for psychological pressure.
   - Stage **cause before effect**: show the blank parchment and the bloody thumb pressing down before lifting away to expose the crimson mark; show fingers scraping wet oil/incense to the nose so viewers read invisible sensory clues visually.
   - Preserve each character's core visual signature constants verbatim from their portrait ref; never invent unmounted cloaks/props. Render unconscious/dragged bodies with heavy slack gravity (`limp heavy unconscious weight, slack drooping head`).

3. **PanSir micro-expression & clean-frame discipline**:
   - Anchor emotional close-ups with restrained `<emotion> micro expressions` (e.g., `cool mocking micro expressions`, `tense alarmed micro expressions`) sequenced around dialogue as **physical eye/jaw/lip pre-action -> `<d>[Chinese] line</d>` -> lingering gaze beat**.
   - Open and close prompts with positive raw-negative framing (`Raw unedited 35mm cinema camera negative dailies, clean empty dark [material] along the bottom frame edge`) to minimize baked-in subtitles; reserve 75% of close/medium segments for Mode B (unmounted wide scene ref, pure light/shadow header <=10 words).
