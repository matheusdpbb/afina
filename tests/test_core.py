import tempfile
import unittest
from pathlib import Path
from unittest import mock

from afina import apo, demo, dsp, hearing, profiles
from afina.dsp import Filter


class DspTest(unittest.TestCase):
    def test_peak_filter_reaches_gain_at_center(self):
        self.assertAlmostEqual(dsp.response_db([Filter("PK", 1000, 6, 1.41)], 1000), 6, places=2)

    def test_preamp_cancels_boost(self):
        filters = [Filter("PK", 1000, 6, 1.41), Filter("PK", 1100, 6, 1.41)]
        preamp = dsp.safe_preamp(filters)
        peak = max(dsp.response_db(filters, f) for f in dsp.FREQUENCY_GRID)
        self.assertLessEqual(peak + preamp, 0.0)
        self.assertLess(preamp, -6)

    def test_preamp_is_zero_without_boost(self):
        self.assertEqual(dsp.safe_preamp([Filter("PK", 1000, -6, 1.41)]), 0.0)

    def test_loudness_match_attenuates_only_the_louder(self):
        a, b = dsp.matched_offsets([Filter("PK", 1000, 6, 0.5)], 0.0, [], 0.0)
        self.assertLess(a, 0)
        self.assertEqual(b, 0)


class ProfileTest(unittest.TestCase):
    def test_app_rule_beats_device_rule(self):
        state = profiles.default_state()
        state = profiles.replace(state, app_rules={"spotify.exe": "Música"},
                                 device_rules={"AirPods": "Filme"})
        self.assertEqual(profiles.resolve(state, "Fones (AirPods)", "Spotify.exe"), "Música")
        self.assertEqual(profiles.resolve(state, "Fones (AirPods)", "x.exe"), "Filme")
        self.assertEqual(profiles.resolve(state, "Monitor", None), state.selected)

    def test_adjusting_a_mode_goes_to_custom_and_keeps_original(self):
        state = profiles.default_state()
        changed = profiles.customize(state, profiles.Profile(bass=5))
        self.assertEqual(changed.selected, "Personalizado")
        self.assertEqual(changed.profiles["Música"], state.profiles["Música"])
        self.assertFalse(changed.auto)

    def test_manual_mode_ignores_rules(self):
        state = profiles.replace(profiles.default_state(), auto=False,
                                 app_rules={"spotify.exe": "Música"})
        self.assertEqual(profiles.resolve(state, "", "spotify.exe"), state.selected)

    def test_save_and_load_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            state = profiles.replace(profiles.default_state(), mic=True)
            profiles.save(state, path)
            self.assertEqual(profiles.load(path), state)

    def test_corrupt_file_is_preserved_and_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            path.write_text("{quebrado", encoding="utf-8")
            with self.assertRaises(profiles.StateError):
                profiles.load(path)
            self.assertTrue(path.with_suffix(".bad").exists())

    def test_import_autoeq(self):
        text = "Preamp: -6.1 dB\nFilter 1: ON LSC Fc 105 Hz Gain -2.5 dB Q 0.70\n" \
               "Filter 2: OFF PK Fc 200 Hz Gain 1 dB Q 1\nFilter 3: ON PK Fc 2000 Hz Gain 3 dB Q 2\n"
        self.assertEqual(profiles.parse_autoeq(text),
                         (Filter("LSC", 105, -2.5, 0.7), Filter("PK", 2000, 3, 2)))

    def test_import_rejects_empty_and_extreme(self):
        for text in ("nada", "Filter 1: ON PK Fc 100 Hz Gain 90 dB Q 1"):
            with self.assertRaises(ValueError):
                profiles.parse_autoeq(text)


class ApoTest(unittest.TestCase):
    def test_render_limits_output_to_device_and_adds_mic(self):
        text = apo.render(profiles.Profile(bass=4), "Fones (AirPods Pro)", mic="fifine")
        self.assertIn("Device: Fones AirPods Pro", text)
        self.assertIn("Fc 105 Hz", text)
        self.assertLess(text.index("Stage: pre-mix"), text.index("Preamp"))
        self.assertIn("Stage: capture", text)
        self.assertLess(text.index("Preamp"), text.index("Device: fifine"))

    def test_bypass_writes_no_filters(self):
        text = apo.render(profiles.Profile(bass=4), "", enabled=False)
        self.assertNotIn("Filter", text)
        self.assertIn("Preamp: -4", text)

    def test_pattern_keeps_endpoint_and_adapter(self):
        self.assertEqual(apo.device_pattern("Alto-falantes (Realtek(R) Audio)"),
                         "Alto-falantes Realtek(R) Audio")

    def test_install_keeps_existing_config_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "config.txt"
            config.write_text("Preamp: -3 dB\n", encoding="utf-8")
            apo.write(Path(folder), "x")
            apo.write(Path(folder), "y")
            content = config.read_text(encoding="utf-8")
            self.assertEqual(content.count("Include: afina.txt"), 1)
            self.assertIn("# Preamp: -3 dB", content)
            self.assertEqual((Path(folder) / "config.txt.antes-do-afina").read_text(encoding="utf-8"),
                             "Preamp: -3 dB\n")


class RetryTest(unittest.TestCase):
    def test_write_retries_while_file_is_locked(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(
                Path, "write_bytes", side_effect=[PermissionError, 1, 1]) as write:
            apo.write(Path(folder), "x")
        self.assertEqual(write.call_count, 3)


class DemoTest(unittest.TestCase):
    def test_clip_is_always_the_same_and_has_headroom(self):
        first = demo.samples()
        self.assertEqual(first, demo.samples())
        self.assertEqual(len(first), demo.RATE * 8)
        self.assertLessEqual(max(map(abs, first)), demo.PEAK + 1e-9)


class DemoCacheTest(unittest.TestCase):
    def test_existing_clip_is_reused_without_synthesizing_again(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sub" / "trecho.wav"
            with mock.patch.object(demo, "samples", return_value=[0.0, 0.1]) as synth:
                demo.ensure_demo(path)
                demo.ensure_demo(path)
            self.assertEqual(synth.call_count, 1)
            self.assertTrue(path.exists())
            self.assertEqual(list(path.parent.iterdir()), [path])


class UserModeTest(unittest.TestCase):
    def setUp(self):
        base = profiles.default_state()
        self.state = profiles.customize(base, profiles.Profile(bass=4))

    def test_presets_are_protected_and_user_modes_are_not(self):
        self.assertTrue(profiles.is_builtin("Música"))
        self.assertFalse(profiles.is_builtin(profiles.CUSTOM))
        self.assertFalse(profiles.is_builtin("Meu ouvido"))
        with self.assertRaises(ValueError):
            profiles.delete(self.state, "Música")

    def test_saving_cannot_overwrite_a_preset(self):
        for name in ("Música", profiles.CUSTOM):
            with self.assertRaises(ValueError):
                profiles.save_as(self.state, name)

    def test_saving_custom_names_it_and_moves_its_rules(self):
        state = profiles.replace(self.state, device_rules={"AirPods": profiles.CUSTOM})
        saved = profiles.save_as(state, "Meu rock")
        self.assertEqual(saved.profiles["Meu rock"].bass, 4)
        self.assertNotIn(profiles.CUSTOM, saved.profiles)
        self.assertEqual(saved.selected, "Meu rock")
        self.assertEqual(saved.device_rules, {"AirPods": "Meu rock"})

    def test_deleting_removes_rules_and_falls_back_to_neutral(self):
        state = profiles.replace(profiles.save_as(self.state, "Meu rock"),
                                 app_rules={"x.exe": "Meu rock", "y.exe": "Jogo"})
        left = profiles.delete(state, "Meu rock")
        self.assertNotIn("Meu rock", left.profiles)
        self.assertEqual(left.selected, "Neutro")
        self.assertEqual(left.app_rules, {"y.exe": "Jogo"})


class StrengthTest(unittest.TestCase):
    def test_strength_scales_the_mode_but_not_the_headphone_correction(self):
        mode = profiles.Profile(gains=(8,) + (0,) * 9, bass=4, extra=(Filter("PK", 3000, -2, 2),))
        gains = [f.gain for f in profiles.filters_of(mode, 1.5)]
        self.assertEqual(gains, [12, 6, -2])
        self.assertEqual([f.gain for f in profiles.filters_of(mode, 0)], [-2])

    def test_render_uses_strength(self):
        mode = profiles.Profile(bass=4)
        self.assertIn("Gain 2 dB", apo.render(mode, "Fones", strength=0.5))

    def test_saved_strength_is_kept_within_limits(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            profiles.save(profiles.replace(profiles.default_state(), strength=900), path)
            self.assertEqual(profiles.load(path).strength, profiles.MAX_STRENGTH)


class HearingTest(unittest.TestCase):
    def test_average_ear_gets_flat_curve(self):
        thresholds = [hearing.reference_db(f) - 70 for f in dsp.BANDS]
        self.assertTrue(all(abs(g) < 0.01 for g in hearing.compensation(thresholds)))

    def test_weak_band_is_boosted_within_limit(self):
        thresholds = [hearing.reference_db(f) - 70 for f in dsp.BANDS]
        thresholds[7] += 40
        thresholds[0] = None
        gains = hearing.compensation(thresholds)
        self.assertEqual(gains[7], 6.0)
        self.assertEqual(gains[0], 0.0)


if __name__ == "__main__":
    unittest.main()
