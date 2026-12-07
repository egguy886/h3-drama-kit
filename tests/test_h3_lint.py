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


if __name__ == "__main__":
    unittest.main()
