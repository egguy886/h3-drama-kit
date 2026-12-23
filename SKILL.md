---
name: h3-drama-kit
description: >-
  Compile, lint, and post-process MiniMax H3 15s video segment prompts, jobs, and ComfyUI Dual-Sampling V4 / U24 workflows using Official 6-Section Ref2VA syntax, H3's 12 native camera primitives, and cross-segment invisible cinema transitions.
  Run scripts/prompt_lint.py --v41 and scripts/shot_lint.py before rendering, scripts/drama_snap.py for 3-frame speech-protected crash zooms, and scripts/cinema_stitch.py for zero-drift J/L-cut, color-locked, and dark_wipe / whip_pan episode assembly.
---

# H3 Drama Kit (v4.2 · Official 6-Section Ref2VA, Dual-Sampling V4 & Cinema Stitch)

Run `python3 scripts/prompt_lint.py <files_or_jobs.json> --audio-mode sfx-only --v41` and `python3 scripts/shot_lint.py <EP>` to enforce all mechanical constraints (Official 6-section `Ref2VA` order, `<Subject N> (Sx)` entity/speaker binding, `[Shot 1]` untimed + `[Shot 2+] At MM:SS.mmm` timestamps, language purity, `detailed_description` 160–460 word window, zero negative words, banned v4.1 freeze/curved-hilt tokens `H3-04`, `<=16`-char `<d>` lines, `<scenetrans>` dialogue bridges, `non_diegetic_music: N/A`, `ref_image_size="max"`, `<=4` refs, anti-white-eye cross-character bleed `H3-19`, weapon-free blood-coughing SFX isolation `H3-20`, and cosmetic `mm`-lens replacement `H3-23`).

## 1. Official 6-Section `Ref2VA` Prompt Scaffold (`v4.1`)

Prepend `r34l1sm` on line 1 when running Dual-Sampling V4 Drama LoRA group (`8 steps / transition 6`); omit `r34l1sm` on Combat LoRA group (`12 steps / transition 8`). Keep exact MiniMax field names and order:

```text
r34l1sm
subject_definitions:
<Subject 1> is [Name], the [role] in <Picture 1>, with [concrete itemised hair, garments, scars, props].
<Subject 2> is [Name], the [role] in <Picture 2>, with [concrete itemised features; natural dark-brown eyes on non-blind opponents].
<Audio 1> is the voice-timbre reference for <Subject 1> (S1).

summary:
[reference generation + audio reference] [1-paragraph overview of subjects, location, shot flow, and <Audio N> role; add `keyframe completion + ` ONLY when <Picture 1> is an actual PREV_TAIL first frame].

retention_analysis:
<Subject 1> (appears in [Shot 1], [Shot 3]): fully_preserved - [key identity/wardrobe constants from <Picture 1>] stay locked.
<Subject 2> (appears in [Shot 1], [Shot 2]): fully_preserved - [key constants from <Picture 2>] stay locked.
<Audio 1>: reference - guides <Subject 1>'s vocal timbre without copying the source signal.

detailed_description:
Live-action raw 35mm cinema negative aesthetic, [motivated lighting & palette], clean empty dark [material] along the bottom frame edge.
[Shot 1] [Explicit opening framing] frames <Subject 1> [active physical business], [foreground/depth elements]. [Native H3 camera verb clause]. [Dynamic expression arc].
[Shot 2] At 00:05.200, the shot cuts to [framing + action + camera clause + <Subject 1> (S1) dialogue <d>[Chinese] ...</d>, using <scenetrans> when speech bridges a cut].

overall_soundscape:
[1-3 affirmative English sentences of continuous room/harbor ambience and physical foley; never name cameras, lenses, rigs, or drones].

non_diegetic_music:
N/A
```

- **`<Subject N>` vs `<Picture N>` Law**: Cite `<Subject N>` inside `[Shot k]` for every character, prop, and environment entity. Cite `<Picture 1>` inside `[Shot 1]` ONLY when `<Picture 1>` is a concrete `PREV_TAIL` frame anchor (`the shot continues from <Picture 1>`). Wardrobe changes MUST exist in the reference plate (`fully_preserved` outranks text clothing overrides).
- **Global Speaker IDs & `<scenetrans>`**: Every speaking character gets a stable `(S1)`, `(S2)` ID across the segment (`<Subject 1> (S1)`), even unreferenced minor voices (`a hoarse young guard (S2)`), preventing mid-clip voice swaps. Bridge lines crossing a cut with `<d>[Chinese] 前半句，</d><scenetrans>` → `[Shot N+1] ... <scenetrans><d>[Chinese] 后半句。</d>`.

## 2. Cinematography, Conditioning & Motion Physics (Verified A/B Laws)

1. **Selective Background Plate Policy (2× Camera Freedom)**:
   - Mounting a wide background plate halves camera travel (`0.81x` vs `0.47x`) in exchange for 4× lower scenery drift; extra *character/prop* plates cost zero motion.
   - **Mount background / `PREV_TAIL` plate**: Only on geography-establishing shots or strict `PREV_TAIL` continuations.
   - **Unmount background plate**: On all dynamic camera or close-acting segments (`Rack Focus`, `Whip Pan`, `Super Dolly In`, `Arc Shot`, `Tilt Up Reveal`, `Crash Zoom`), describing environment landmarks in text as parallax markers.

2. **Ask for Framing + H3's 12 Native Camera Primitives + Foreground Parallax (Never Cosmetic `mm` Lenses)**:
   - Focal-length labels (`35mm / 50mm / 85mm`) do not control H3 framing, and naming visible rigs (`Snorricam rig`) renders equipment in frame. Write explicit framing (`An extreme wide shot placing <Subject 1> small at the far end...`, `A medium-wide shot holding two distinct depth planes...`, `An extreme close-up...`) plus H3's 12 primitives as natural verbs:
     `pushes in / pulls out`, `zooms in / zooms out`, `pans left / right`, `trucks left / right`, `tilts up / down`, `pedestals up / down`, `moves in an arc around`, `tracks / follows`, `holds a static shot`, `shakes slightly / strongly`, `POV`, `rolls clockwise / counterclockwise`.
   - **Modifier discipline**: Omit modifiers for normal 1.5× moves (`with small amplitude` is inert alone and breaks compound moves). Add `with large amplitude at fast speed` only on full `orbit-360`, `super-dolly-in`, `whip-pan`, or `crash-zoom`.
   - **Foreground parallax is mandatory for travel**: Put 1–2 near dark objects (`hanging hemp halyards`, `timber post edge`, `bamboo crates`) at the frame edges to sweep out of shot during `pushes in` / `trucks`, separating true 3D dolly travel from flat magnification.
   - **Open with room to travel & name `FROM -> TO` destinations**: A shot ending tight must open wide. For fast pans (`Whip Pan`), name the starting subject, blurred mid-elements, and active destination subject (`...and lands on <Subject 3> stumbling against the post. The shot ends held squarely on <Subject 3> through the final frame`), boosting pan speed 9×.

3. **Verified High-Impact Shot & Transition Recipes**:
   - **Two-Plane `Rack Focus`**: `A medium-wide shot holds two distinct depth planes... The camera holds a static shot as the focus racks smoothly from <Subject 3> in the near foreground to <Subject 2> in the background, and <Subject 3> falls into soft blur exactly as <Subject 2> resolves sharply.`
   - **`Motion Spine` Match Cut**: Share one continuous trajectory/geometry across a cut (`a single ribbon of pale agarwood smoke curling upward in a clockwise trajectory` → `[Shot 2] At 00:04.800, matching the exact clockwise trajectory, the shot cuts to pale morning sea fog swirling clockwise across the deck...`).
   - **Rapid Tactile `Cut-Away Montage`**: Chain `0.4–1.5s` extreme close-up inserts (`[Shot 2] At 00:01.800... [Shot 3] At 00:03.400...`), naming which hand (`left thumb`, `right hand`), exact contact point on the object, and restating location + newly held/worn state (`{WHERE_IT_ENDS}`) when cutting back to the face.
   - **Speech-Protected 3-Frame Crash Zoom (`scripts/drama_snap.py`)**: H3 renders crash zooms across `2–3.5s`. Prompt a clean waist-up-to-ECU `zooms in with large amplitude at fast speed... then holds steady through the final frame` as the segment's final shot, then run `python3 scripts/drama_snap.py raw.mp4 snapped.mp4` to preserve 100% of `<scenetrans>` speech at 1.0× speed and ramp the post-speech zoom window down to **3 frames (`0.125s`)**.
   - **Dynamic Expression Arcs & Slow-Start Edge Trimming**: Never write static freezes (`stands motionless`, `completely rigid`), which cut camera travel by 80% and freeze faces. Write interrupted physical business (`her wiping cloth stops dead mid-blade`) and temporal expression arcs (`her expression shifts from icy calm into piercing resolve as her brow tightens`). On consecutive fast-moving segments, prompt `[Shot 1]` `already mid-stride / mid-swing` and trim `0.35–0.50s` of slow-start ramp from the incoming clip when stitching.

## 3. Cross-Segment Invisible Transitions & Post-Production (`scripts/cinema_stitch.py`)

Never default to `PREV_TAIL` (`尾帧垫首帧`) across 15s segment boundaries: H3's `0.35–0.50s` slow-start ramp creates a visible "brake-then-accelerate" hiccup on moving tail frames and accumulates multi-generation VAE blur/tint drift. Reserve `PREV_TAIL` strictly for static close-up continuations where exact micro-pose lock is mandatory, and assemble episodes with `scripts/cinema_stitch.py`:

1. **Zero-Cost Pure Post-Production Engine (Every Seam)**:
   - `python3 scripts/cinema_stitch.py --jobs jobs.json --clips seg01.mp4 seg02.mp4 ... --out episode_master.mp4`
   - **Zero-Drift `J-Cut / L-Cut` + Equal-Power `qsin` Audio Bridge**: Extends outgoing room tone (`L-Cut`, `0.28s`) and pre-lays incoming foley/breath (`J-Cut`, `0.22–0.32s`) across a `0.55–0.73s` quarter-sine equal-power crossfade ($\sin^2 + \cos^2 = 1$), eliminating 15s room-tone holes while preserving **`0.000 ms` cumulative lip-sync drift** ($t_{\text{audio}}(\tau) \equiv t_{\text{video}}(\tau)$).
   - **Speech-Protected Momentum Cut & Same-Scene Color Lock**: Automatically protects `<d>` dialogue tails, trims outgoing dead-tail stagnation and incoming slow-start/turnaround-bleed frames right onto optical-flow motion momentum (`Cut on Action`), and locks RGB gain/black-level across adjacent segments sharing a scene plate.

2. **Paired Exit/Entry Choreography (`"seam_to_next"` in `jobs.json` for Signature Cinema Transitions)**:
   - **`"auto"` / `"cut_on_action"` (Default 80% of seams)**: Change camera angle (`>=30°`) or shot scale across the 15s boundary; end `Seg A` in active motion/reaction and open `Seg B` `[Shot 1]` `already mid-stride / mid-gesture` with an interrupted physical action.
   - **`"dark_wipe"` (《1917》 Foreground Occlusion Pseudo-Oner)**: Prompt `Seg A`'s final `1.5s` to truck/push inches behind a dark foreground pillar/timber/cloak filling `90%+` of the frame in deep shadow (`luma < 12`); prompt `Seg B` `[Shot 1]` opening `75%+` filled by the matching dark foreground obstacle sliding out of frame in the same camera direction to reveal the subject mid-stride. `cinema_stitch.py` cuts inside peak occlusion (`~0.21s` fade + `0.72s` J/L-cut) with zero black-screen stall.
   - **`"whip_pan"` (Directional Blur + `Motion Spine` Bridge)**: Prompt `Seg A`'s final `1.2s` to execute `pans right/left with large amplitude at fast speed`, smearing foreground rigging/pillars/mist into horizontal motion streaks; prompt `Seg B` `[Shot 1]` already decelerating out of matching-direction horizontal motion blur (optionally carrying a shared `Motion Spine` such as clockwise incense smoke or swirling sea fog) before settling onto the new scene. `cinema_stitch.py` locks the cut directly onto `Seg A`'s optical-flow velocity peak (`3-frame` `smoothleft` + wind-whoosh J/L-cut).
