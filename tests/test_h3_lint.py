#!/usr/bin/env python3
"""Unit tests for H3 v3.6 prompt_lint.py and shot_lint.py regression guarantees."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import prompt_lint as pl  # noqa: E402
import shot_lint as sl  # noqa: E402


def make_clean_prompt(extra: str = "", header_prefix: str = "", music: str = "N/A") -> str:
    base = f"""{header_prefix}Raw unedited 35mm cinema camera negative dailies, warm oil-lamp dark cabin shadows.

GEO SPATIAL LAYOUT:
Screen-left: wet bulkhead with brass storm lantern casting warm amber key light.
Center: rain-darkened oak table bolted to deck planks.
Screen-right: iron-bolted hatchway opening toward cold storm indigo.
180-degree camera axis locked front-side, single amber key light screen-left.

[Shot 1 00.0s-05.0s] Immediate live framing on <Picture 1> leaning over the oak table inside <Picture 3> with cool mocking micro expressions, handheld 35mm camera rolling with ocean swells: her eyes hold <Picture 2>'s gaze, fingers sliding a compact palm-sized 7cm iron half-tablet across damp grain, lip corner twitching as she rasps in <Audio 1>: <d>[Chinese] 喘气，就闻着了。</d> Her gaze stays locked on him.

[Shot 2 05.0s-10.0s] 85mm over-the-shoulder close-up of <Picture 2> at screen-left, <Picture 1>'s wet shoulder blurred at the right foreground edge, tense alarmed micro expressions: jaw tightens, throat swallows in flickering firelight, thumb pressing onto blank damp parchment before lifting away to reveal a fresh crimson seal mark.

[Shot 3 10.0s-15.0s] 50mm two-shot within arm's reach framing both <Picture 1> and <Picture 2> as <Picture 2> swings a bronze blade downward in a snappy real-time 24fps whip-fast impact and <Picture 1> intercepts mid-arc with her black scabbard, sparks bursting across timber, clean dark wood along bottom frame edge.
{extra}
overall_soundscape: Ocean swells creaking hull timbers, heavy rain overhead, iron blade clash sparks, crackling oil-lamp wick.
non_diegetic_music: {music}
"""
    return base


class PromptLintTests(unittest.TestCase):
    def test_clean_v36_prompt_passes(self) -> None:
        report = pl.LintReport()
        prompt = make_clean_prompt()
        pl.lint_prompt_text(
            prompt,
            "seg01.md",
            report,
            audio_mode=pl.AudioMode.SFX_ONLY,
            refs=["C01-WET.png", "C02-WET.png", "S02-HOLD.png"],
            ref_image_size="max",
            has_scene_ref=True,
        )
        self.assertTrue(report.ok, f"Unexpected errors: {report.errors}")
        self.assertEqual(report.warnings, [])

    def test_h3_01_cjk_outside_dialogue_blocked(self) -> None:
        report = pl.LintReport()
        pl.lint_prompt_text(make_clean_prompt(extra="深夜暴雨甲板镜头。"), "seg_cjk.md", report)
        codes = {f.code for f in report.errors}
        self.assertIn("H3-01", codes)

    def test_h3_02_word_count_bounds(self) -> None:
        short_rep = pl.LintReport()
        pl.lint_prompt_text("Raw 35mm film.\nnon_diegetic_music: N/A\n", "short.md", short_rep)
        self.assertIn("H3-02", {f.code for f in short_rep.errors})

        long_rep = pl.LintReport()
        pl.lint_prompt_text(make_clean_prompt(extra=("wet dark oak plank grain rain mist lantern glow " * 25)), "long.md", long_rep)
        self.assertIn("H3-02", {f.code for f in long_rep.errors})

    def test_h3_03_negative_words_outside_dialogue_blocked(self) -> None:
        report = pl.LintReport()
        pl.lint_prompt_text(make_clean_prompt(extra="Strictly no subtitles, never blinking, without shadows."), "neg.md", report)
        self.assertIn("H3-03", {f.code for f in report.errors})

    def test_h3_04_banned_v36_phrases(self) -> None:
        cases = [
            ("H3-04-FACIAL-DIR", "A tiny mole beneath her outer left eye catches lantern light."),
            ("H3-04-FAKE-BRUISE", "Raw purplish-blue choke bruises ring her throat."),
            ("H3-04-GORE-EXCESS", "Blood foam bubbles beside a pool of crimson blood."),
            ("H3-04-PUPPET-FREEZE", "He stays completely frozen motionless with lips pressed shut."),
            ("H3-04-HIDDEN-WEAPON", "She reaches toward a concealed waist hatchet tucked under cloth."),
            ("H3-04-EXAGGERATED-FACE", "His eyes snap wide with mouth gasping open."),
            ("H3-04-TV-DRAMA-TAG", "Shot in glossy Ming-dynasty TV drama lighting."),
            ("H3-04-CLONE-CROWD", "Out-of-focus sailors watch silently behind the mast."),
            ("H3-04-MOUTH-OBJECT", "A bright yellow ginger slice rests visibly between her lips."),
            ("H3-04-CURVED-WEAPON", "The masked raider swings a curved saber downward."),
        ]
        for expected_code, snippet in cases:
            with self.subTest(code=expected_code):
                rep = pl.LintReport()
                pl.lint_prompt_text(make_clean_prompt(extra=snippet), "bad.md", rep)
                self.assertIn(expected_code, {f.code for f in rep.errors})

    def test_h3_05_and_h3_06_dialogue_rules(self) -> None:
        rep = pl.LintReport()
        long_line = "<d>[Chinese] 你以为把这半块沉水奇楠藏在船底夹层里就能瞒过锦衣卫千户的眼睛吗？</d>"
        pl.lint_prompt_text(make_clean_prompt(extra=long_line), "dlg.md", rep)
        self.assertIn("H3-05", {f.code for f in rep.errors})

        rep2 = pl.LintReport()
        whisper = "<d>[Chinese] 沉水奇楠<pause 1.0s></d>"
        pl.lint_prompt_text(make_clean_prompt(extra=whisper), "whisper.md", rep2)
        self.assertIn("H3-06", {f.code for f in rep2.errors})

    def test_h3_07_non_diegetic_music_enforced(self) -> None:
        rep = pl.LintReport()
        pl.lint_prompt_text(make_clean_prompt(music="Tense orchestral strings swelling."), "bgm.md", rep, audio_mode=pl.AudioMode.SFX_ONLY)
        self.assertIn("H3-07", {f.code for f in rep.errors})

        rep_ok = pl.LintReport()
        pl.lint_prompt_text(make_clean_prompt(music="Tense orchestral strings swelling."), "bgm.md", rep_ok, audio_mode=pl.AudioMode.NATIVE_BGM)
        self.assertNotIn("H3-07", {f.code for f in rep_ok.errors})

    def test_h3_08_ref_budget_and_size(self) -> None:
        rep = pl.LintReport()
        pl.lint_prompt_text(
            make_clean_prompt(),
            "refs.md",
            rep,
            refs=["C01.png", "C02.png", "P01.png", "S01-DECK-WIDE.png", "S01-STERN-HELM.png"],
            ref_image_size="medium",
        )
        h3_08 = [f for f in rep.errors if f.code == "H3-08"]
        self.assertGreaterEqual(len(h3_08), 3)

    def test_h3_09_scene_open_and_mode_b_header_guard(self) -> None:
        # Mode A mounted scene without live subject in first 12 words of Shot 1
        rep_a = pl.LintReport()
        empty_open = make_clean_prompt().replace(
            "Immediate live framing on <Picture 1> leaning over the oak table",
            "Wide establishing view of empty dripping storm timbers and swaying rain curtains over wet oak boards while <Picture 1> waits",
        )
        pl.lint_prompt_text(empty_open, "mode_a.md", rep_a, has_scene_ref=True)
        self.assertIn("H3-09", {f.code for f in rep_a.errors})

        # Mode B unmounted scene with Spatial lock & architectural landmarks before Shot 1
        rep_b = pl.LintReport()
        pl.lint_prompt_text(
            make_clean_prompt(header_prefix="Spatial lock: steep wet wooden entry stairs and iron cage.\n"),
            "mode_b.md",
            rep_b,
            has_scene_ref=False,
        )
        self.assertIn("H3-09", {f.code for f in rep_b.errors})

    def test_h3_10_combat_no_slow(self) -> None:
        rep = pl.LintReport()
        bad_combat = make_clean_prompt().replace(
            "snappy real-time 24fps whip-fast impact",
            "dramatic slow motion impact",
        )
        pl.lint_prompt_text(bad_combat, "combat.md", rep)
        self.assertIn("H3-10", {f.code for f in rep.errors})

    def test_h3_11_ots_shoulder_axis(self) -> None:
        rep = pl.LintReport()
        bad_ots = make_clean_prompt().replace("right foreground edge", "left foreground edge shoulder")
        pl.lint_prompt_text(bad_ots, "ots.md", rep)
        self.assertIn("H3-11", {f.code for f in rep.errors})

    def test_h3_12_geo_purity(self) -> None:
        rep = pl.LintReport()
        bad_geo = make_clean_prompt().replace(
            "180-degree camera axis locked front-side, single amber key light screen-left.",
            "180-degree camera axis locked front-side.\n<Picture 1> lunges forward and grabs the dagger off the floor.",
        )
        pl.lint_prompt_text(bad_geo, "geo.md", rep)
        self.assertIn("H3-12", {f.code for f in rep.errors})

    def test_preflight_has_no_hardcoded_show_cast(self) -> None:
        src = (ROOT / "scripts" / "preflight.py").read_text(encoding="utf-8")
        self.assertNotIn("Wren|Lucien|Owen", src)

    def test_h3_15_to_18_ablation_failure_modes_enforced(self) -> None:
        # H3-15: Mounted ref #3 uncited in prompt
        rep15 = pl.LintReport()
        uncited = make_clean_prompt().replace("inside <Picture 3> ", "")
        pl.lint_prompt_text(uncited, "uncited.md", rep15, refs=["C01.png", "C02.png", "S02-HOLD.png"], ref_image_size="max")
        self.assertIn("H3-15", {f.code for f in rep15.errors})

        # H3-16: Embedded internal cut inside a single [Shot]
        rep16 = pl.LintReport()
        emb = make_clean_prompt().replace("Her gaze stays locked on him.", "cutting into an 85mm close-up of her eyes.")
        pl.lint_prompt_text(emb, "emb.md", rep16)
        self.assertIn("H3-16", {f.code for f in rep16.errors})

        # H3-17 & H3-18: Dialogue segment missing bottom anchor and micro expressions
        rep17 = pl.LintReport()
        bare = make_clean_prompt().replace("bottom frame edge", "dark timber").replace("micro expressions", "stare")
        pl.lint_prompt_text(bare, "bare.md", rep17)
        wcodes = {f.code for f in rep17.warnings}
        self.assertIn("H3-17", wcodes)
        self.assertIn("H3-18", wcodes)

    def test_h3_13_single_subject_contact_blocked(self) -> None:
        rep = pl.LintReport()
        solo_choke = make_clean_prompt(
            extra="\n[Shot 4 12.0s-15.0s] Tight close-up of <Picture 2> alone as he grabs her throat and chokes violently.\n"
        )
        pl.lint_prompt_text(solo_choke, "solo.md", rep)
        self.assertIn("H3-13", {f.code for f in rep.errors})

    def test_h3_14_cross_segment_supine_continuity(self) -> None:
        rep = pl.LintReport()
        seg1 = "[Shot 1 00.0s-15.0s] Overhead shot of <Picture 1> lying flat supine on the wet wooden planks."
        seg2 = "[Shot 1 00.0s-15.0s] Medium wide shot as <Picture 1> walks in from afar across the deck."
        pl.lint_sequence_continuity([("seg01", seg1), ("seg02", seg2)], rep)
        self.assertIn("H3-14", {f.code for f in rep.errors})

    def test_jobs_json_cli_entrypoint(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            (p / "seg01.md").write_text(make_clean_prompt(), encoding="utf-8")
            jobs = [
                {
                    "name": "EP01_seg01",
                    "prompt_file": "seg01.md",
                    "refs": ["C01-WET.png", "C02-WET.png", "S02-HOLD.png"],
                    "ref_image_size": "max",
                    "has_scene_ref": True,
                }
            ]
            jp = p / "jobs.json"
            jp.write_text(json.dumps(jobs), encoding="utf-8")
            rc = pl.main([str(jp), "--json"])
            self.assertEqual(rc, 0)

    def test_shot_lint_no_longer_recommends_completely_frozen(self) -> None:
        # Regression: v3.6 bans 'completely frozen motionless'; shot_lint must warn on it and never recommend it
        plan = {
            "segments": [
                {
                    "id": 1,
                    "connection_to_next": "HARD_CUT",
                    "en": {"soundscape": "rain on oak deck"},
                    "shots": [
                        {
                            "dur": 3.0,
                            "storyboard_cn": "昏迷躺地",
                            "en": "Medium shot of Somebody unconscious, completely frozen motionless on wet planks.",
                        }
                    ],
                }
            ]
        }
        warns: list[str] = []
        errs: list[str] = []
        sl.break_lint("E01", plan, warns, errs)
        self.assertTrue(any("僵化词" in w for w in warns), f"Expected freeze warning, got {warns}")
        self.assertFalse(any("仅尸体/装昏用 completely frozen" in w for w in warns))

    def test_h3_19_white_eye_bleed_and_h3_20_cough_blood_blade_sfx(self) -> None:
        # H3-19: Milky-white blind eyes in masked-assassin combat without dark-eye anchor -> ERROR
        rep19 = pl.LintReport()
        bleed_prompt = make_clean_prompt(
            extra="\n[Shot 4 12.0s-15.0s] Tight two-shot as <Picture 2> with pale milky-white blind eyes strikes the black-masked assassin across the jaw.\n"
        )
        pl.lint_prompt_text(bleed_prompt, "bleed.md", rep19)
        self.assertIn("H3-19", {f.code for f in rep19.errors})

        # Fixed with natural dark-brown eyes anchor -> no H3-19
        rep19_ok = pl.LintReport()
        safe_prompt = make_clean_prompt(
            extra="\n[Shot 4 12.0s-15.0s] Tight two-shot as <Picture 2> strikes the black-masked assassin whose natural dark-brown eyes squeeze shut in pain.\n"
        )
        pl.lint_prompt_text(safe_prompt, "safe.md", rep19_ok)
        self.assertNotIn("H3-19", {f.code for f in rep19_ok.errors})

        # H3-20: Coughing blood mixed with blade clash in same shot -> ERROR
        rep20 = pl.LintReport()
        cough_bad = make_clean_prompt(
            extra="\n[Shot 4 12.0s-15.0s] Tight close-up as <Picture 2> drops his steel blade clashing on oak planks while coughing dark blood.\n"
        )
        pl.lint_prompt_text(cough_bad, "cough_bad.md", rep20)
        self.assertIn("H3-20", {f.code for f in rep20.errors})

        # H3-20: Unseparated soundscape clause mixing steel clash and coughing blood -> ERROR
        rep20_snd = pl.LintReport()
        snd_bad = make_clean_prompt().replace(
            "overall_soundscape: Ocean swells creaking hull timbers, heavy rain overhead, iron blade clash sparks, crackling oil-lamp wick.",
            "overall_soundscape: Ringing steel blade clash sparks and hoarse male coughing dark blood.",
        )
        pl.lint_prompt_text(snd_bad, "snd_bad.md", rep20_snd)
        self.assertIn("H3-20", {f.code for f in rep20_snd.errors})

    def test_v41_official_6section_and_camera_rules(self) -> None:
        v41_clean = """r34l1sm
subject_definitions:
<Subject 1> is Jiang Wuyin, the sea captain in <Picture 1>, with two silver-white temple strands, matte-black tunic, and crimson waist sash.
<Subject 2> is Shen Que, the tall blind warrior in <Picture 2>, with messy dark hair, pale blind eyes, black robe, and hemp wrist wraps.
<Subject 3> is the harbor spy in <Picture 3>, with natural dark-brown eyes and dark spy garb.
<Audio 1> is the voice-timbre reference for <Subject 1> (S1).

summary:
[reference generation + audio reference] On a mist-veiled timber pier at dawn, <Subject 3> stalks <Subject 1> and <Subject 2> from behind a piling; a rack focus and fast whip pan capture <Subject 2> rattling his wrist links before <Subject 1> (S1) orders restraint using <Audio 1>.

retention_analysis:
<Subject 1> (appears in [Shot 1], [Shot 3]): fully_preserved - face, silver temple strands, black tunic, and crimson sash from <Picture 1> stay locked.
<Subject 2> (appears in [Shot 1], [Shot 2], [Shot 3]): fully_preserved - tall build, pale blind eyes, black robe, and hemp wrist wraps from <Picture 2> stay locked.
<Subject 3> (appears in [Shot 1], [Shot 2]): fully_preserved - dark spy outfit and natural dark-brown eyes from <Picture 3> stay locked.
<Audio 1>: reference - guides <Subject 1>'s calm authoritative Mandarin voice.

detailed_description:
Live-action raw 35mm cinema negative aesthetic, misty cool dawn light from screen-left over wet pier timber, clean empty dark planks along the bottom frame edge.
[Shot 1] A medium-wide shot holds two distinct depth planes along a narrow wet timber pier over dark harbor water: <Subject 3> with natural dark-brown eyes crouches close to camera at screen-right in sharp focus behind a weathered wooden post, while <Subject 1> and <Subject 2> walk steadily forward through sea mist in the soft background. The camera holds a static shot as the focus racks smoothly from <Subject 3> to <Subject 2>, and <Subject 3> falls into soft blur as <Subject 2> resolves sharply.
[Shot 2] At 00:05.200, the shot cuts to a medium shot framed on <Subject 2> flexing his hemp-wrapped right forearm with a deep guttural growl and muffled iron rattle; the camera then whip pans right away from <Subject 2> across blurred pier posts and lands on <Subject 3> stumbling backward into a timber piling as his expression shifts from stealthy focus into wide-eyed panic. The shot ends held squarely on <Subject 3> through the cut.
[Shot 3] At 00:10.000, the shot cuts to a medium close-up as the camera tracks backward ahead of <Subject 1>, dark hanging mooring ropes near the lens sweeping outward past the left frame edge. Walking steadily forward, <Subject 1> (S1)'s expression shifts from cool vigilance into quiet authority as she speaks in the low calm voice referenced from <Audio 1>, <d>[Chinese] 阿奴，收敛些。</d> Half a pace behind her shoulder, <Subject 2> lowers his tensed wrist near her sash, holding steady through the final frame.

overall_soundscape:
Harbor swells sloshing against wet timber pilings, furtive boots on damp wood, a deep guttural male growl, heavy iron links rattling under damp cloth, startled body thudding into timber, and steady sea boots striding forward.

non_diegetic_music:
N/A
"""
        rep_ok = pl.LintReport()
        pl.lint_prompt_text(
            v41_clean,
            "v41_ok.md",
            rep_ok,
            refs=["C01-DRY.png", "C02-DRY.png", "C-ASSASSIN.png"],
            ref_image_size="max",
            v41=True,
        )
        self.assertTrue(rep_ok.ok, f"Unexpected v41 errors: {rep_ok.errors}")
        self.assertEqual(rep_ok.warnings, [], f"Unexpected v41 warnings: {rep_ok.warnings}")

        # Violate H3-21 (bracket timestamp), H3-22 (<Picture 1> in shot + missing speaker ID), H3-23 (cosmetic 85mm), H3-04 (stands motionless)
        v41_bad = (
            v41_clean.replace("[Shot 1]", "[Shot 1 00.0s-05.2s]")
            .replace("<Subject 1> (S1)", "<Picture 1>")
            .replace("a medium close-up", "an 85mm medium close-up")
            .replace("Walking steadily forward,", "He stands motionless,")
        )
        rep_bad = pl.LintReport()
        pl.lint_prompt_text(
            v41_bad,
            "v41_bad.md",
            rep_bad,
            refs=["C01-DRY.png", "C02-DRY.png", "C-ASSASSIN.png"],
            ref_image_size="max",
            v41=True,
        )
        err_codes = {f.code for f in rep_bad.errors}
        warn_codes = {f.code for f in rep_bad.warnings}
        self.assertIn("H3-21", err_codes)
        self.assertIn("H3-22", err_codes)
        self.assertIn("H3-04-PUPPET-FREEZE", err_codes)
        self.assertIn("H3-23", warn_codes)


if __name__ == "__main__":
    unittest.main()
