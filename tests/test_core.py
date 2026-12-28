import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from afina import apo, demo, dsp, hearing, hotkeys, listening, mic, profiles, rooms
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
    def test_program_rule_beats_selected_mode(self):
        state = profiles.replace(profiles.default_state(), app_rules={"spotify.exe": "Música"})
        self.assertEqual(profiles.resolve(state, "Spotify.exe"), "Música")
        self.assertEqual(profiles.resolve(state, "x.exe"), state.selected)

    def test_adjusting_a_mode_goes_to_custom_and_keeps_original(self):
        state = profiles.default_state()
        changed = profiles.customize(state, profiles.Profile(bass=5))
        self.assertEqual(changed.selected, "Personalizado")
        self.assertEqual(changed.profiles["Música"], state.profiles["Música"])
        self.assertTrue(changed.auto)

    def test_manual_mode_ignores_rules(self):
        state = profiles.replace(profiles.default_state(), auto=False,
                                 app_rules={"spotify.exe": "Música"})
        self.assertEqual(profiles.resolve(state, "spotify.exe"), state.selected)

    def test_save_and_load_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            state = profiles.replace(profiles.default_state(), mic_mode="Jogo", balance=3,
                                     devices={"Echo": {"selected": "Voz"}})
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
        text = apo.render(profiles.Profile(bass=4), "Fones (AirPods Pro)", mic=("fifine", "Reunião"))
        self.assertIn("Device: Fones AirPods Pro", text)
        self.assertIn("Fc 105 Hz", text)
        self.assertLess(text.index("Stage: pre-mix"), text.index("Preamp"))
        self.assertIn("Stage: capture", text)
        self.assertLess(text.index("Preamp"), text.index("Device: fifine"))

    def test_bypass_writes_no_filters(self):
        text = apo.render(profiles.Profile(bass=4), "", enabled=False)
        self.assertNotIn("Filter", text)
        self.assertIn("Preamp: -4", text)

    def test_windows_instance_number_is_ignored(self):
        name = "Alto-falantes (4- Echo Dot-ABC)"
        self.assertEqual(apo.device_pattern(name), "Alto-falantes Echo Dot-ABC")
        self.assertEqual(apo.rule_key(name), "Echo Dot-ABC")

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
        state = profiles.replace(self.state, devices={"AirPods": {"selected": profiles.CUSTOM}})
        saved = profiles.save_as(state, "Meu rock")
        self.assertEqual(saved.profiles["Meu rock"].bass, 4)
        self.assertNotIn(profiles.CUSTOM, saved.profiles)
        self.assertEqual(saved.selected, "Meu rock")
        self.assertEqual(saved.devices["AirPods"]["selected"], "Meu rock")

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


class DeviceMemoryTest(unittest.TestCase):
    def test_each_device_gets_its_own_sound_back(self):
        state = profiles.replace(profiles.default_state(), selected="Música", strength=150)
        state = profiles.remember(state, "AirPods")
        echo = profiles.recall(state, "Echo")  # nunca visto: não herda o ajuste do fone
        self.assertEqual((echo.selected, echo.strength, echo.crossfeed), ("Neutro", 100, False))
        back = profiles.recall(echo, "AirPods")
        self.assertEqual((back.selected, back.strength), ("Música", 150))

    def test_old_settings_are_migrated(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            profiles.save(profiles.default_state(), path)
            data = json.loads(path.read_text(encoding="utf-8"))
            for key in ("mic_mode", "devices"):
                del data[key]
            data.update(mic=True, device_rules={"AirPods": "Filme"})
            path.write_text(json.dumps(data), encoding="utf-8")
            state = profiles.load(path)
        self.assertEqual(state.mic_mode, "Reunião")
        self.assertEqual(state.devices["AirPods"]["selected"], "Filme")


class BackupTest(unittest.TestCase):
    def test_exported_modes_can_be_imported_without_replacing_presets(self):
        state = profiles.save_as(profiles.customize(profiles.default_state(),
                                                    profiles.Profile(bass=4)), "Meu rock")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "modos.json"
            profiles.export_modes(state, path)
            restored, count = profiles.import_modes(profiles.default_state(), path)
        self.assertEqual((count, restored.profiles["Meu rock"].bass), (1, 4))

    def test_restore_defaults_keeps_user_modes(self):
        base = profiles.default_state()
        changed = profiles.replace(base, strength=20, mono=True, selected="Meu",
                                   profiles={**base.profiles, "Meu": profiles.Profile(),
                                             "Música": profiles.Profile()})
        state = profiles.restore_defaults(changed)
        self.assertEqual(state.profiles["Música"], base.profiles["Música"])
        self.assertIn("Meu", state.profiles)
        self.assertEqual((state.strength, state.mono, state.selected), (100, False, "Neutro"))


class ChannelTest(unittest.TestCase):
    def test_balance_attenuates_the_opposite_side(self):
        text = apo.render(profiles.Profile(), "Fones", balance=4)
        self.assertIn("Channel: L\nPreamp: -4 dB", text)
        self.assertIn("Channel: R\nPreamp: -4 dB", apo.render(profiles.Profile(), "F", balance=-4))

    def test_mono_and_crossfeed_only_when_on(self):
        plain = apo.render(profiles.Profile(), "Fones")
        self.assertNotIn("Copy", plain)
        self.assertIn("Copy: MONO=0.5*L+0.5*R", apo.render(profiles.Profile(), "F", mono=True))
        self.assertIn("Delay: 0.3 ms", apo.render(profiles.Profile(), "F", crossfeed=True))
        off = apo.render(profiles.Profile(), "F", enabled=False, mono=True, balance=5)
        self.assertNotIn("Copy", off)
        self.assertNotIn("Channel: L", off)


class MicAndHotkeyTest(unittest.TestCase):
    def test_every_voice_mode_has_headroom(self):
        for name, filters in mic.PRESETS.items():
            self.assertLessEqual(max(dsp.response_db(filters, f) for f in dsp.FREQUENCY_GRID)
                                 + dsp.safe_preamp(filters), 0.0, name)

    def test_parse_hotkeys(self):
        self.assertEqual(hotkeys.parse("Alt+Q"), (1, ord("Q")))
        self.assertEqual(hotkeys.parse("ctrl + shift + f5"), (6, 0x74))
        for bad in ("Q", "Alt+", "Alt+QQ", "Super+Q", "Shift+Q"):
            with self.assertRaises(ValueError):
                hotkeys.parse(bad)


class ReviewFixesTest(unittest.TestCase):
    def test_each_device_keeps_its_own_custom_sound(self):
        base = profiles.default_state()
        phones = profiles.remember(profiles.customize(base, profiles.Profile(bass=4)), "Fone")
        speaker = profiles.remember(
            profiles.customize(profiles.recall(phones, "Caixa"), profiles.Profile(bass=-7)), "Caixa")
        back = profiles.recall(speaker, "Fone")
        self.assertEqual(back.profiles[profiles.CUSTOM].bass, 4)
        saved = profiles.save_as(back, "Meu")
        self.assertEqual(saved.devices["Caixa"]["selected"], profiles.CUSTOM)

    def test_unbounded_values_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "modos.json"
            for bad in ("1e9", "NaN"):
                path.write_text('{"modes": {"x": {"gains": [0,0,0,0,0,0,0,0,0,0], "bass": %s,'
                                ' "voice": 0, "treble": 0, "night": false, "extra": []}}}' % bad,
                                encoding="utf-8")
                with self.assertRaises(ValueError):
                    profiles.import_modes(profiles.default_state(), path)

    def test_import_does_not_overwrite_a_mode_with_the_same_name(self):
        base = profiles.default_state()
        mine = profiles.replace(base, profiles={**base.profiles, "Meu": profiles.Profile(bass=1)})
        other = profiles.replace(base, profiles={**base.profiles, "Meu": profiles.Profile(bass=2)})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "modos.json"
            profiles.export_modes(other, path)
            result, _ = profiles.import_modes(mine, path)
        self.assertEqual((result.profiles["Meu"].bass, result.profiles["Meu (2)"].bass), (1, 2))


class SurroundTest(unittest.TestCase):
    def test_surround_is_included_only_when_on_and_replaces_crossfeed(self):
        text = apo.render(profiles.Profile(), "Fones", surround=True, crossfeed=True)
        self.assertIn("Include: HeSuVi\\afina_hesuvi.txt", text)
        self.assertNotIn("Delay", text)
        self.assertNotIn("HeSuVi", apo.render(profiles.Profile(), "Fones"))
        self.assertNotIn("HeSuVi", apo.render(profiles.Profile(), "F", enabled=False, surround=True))

    def test_afina_takes_over_hesuvi_and_runs_it_before_mixing(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "HeSuVi").mkdir()
            (root / "HeSuVi" / "hesuvi.txt").write_bytes(b"If: x\r\n  Stage: post-mix\r\nEndIf:\r\n")
            (root / "config.txt").write_bytes(b"Include: afina.txt\r\n\r\nInclude: HeSuVi\\hesuvi.txt")
            self.assertFalse(apo.connected(root))
            apo.write(root, "x")
            self.assertTrue(apo.connected(root))
            self.assertIn(b"# Include: HeSuVi", (root / "config.txt").read_bytes())
            copy = (root / "HeSuVi" / "afina_hesuvi.txt").read_bytes()
        self.assertIn(b"Stage: pre-mix", copy)
        self.assertNotIn(b"post-mix", copy)


class RoomTest(unittest.TestCase):
    def test_chosen_room_is_written_for_hesuvi(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "HeSuVi").mkdir()
            (root / "HeSuVi" / "hesuvi.txt").write_bytes(b"Include: conv.txt\nInclude: conv44.txt\n")
            apo.write(root, "x", "dtshx")
            copy = (root / "HeSuVi" / "afina_hesuvi.txt").read_text(encoding="utf-8")
            conv = (root / "HeSuVi" / "afina_conv44.txt").read_text(encoding="utf-8")
        self.assertIn("Include: afina_conv.txt\nInclude: afina_conv44.txt", copy)
        self.assertEqual(conv, "Convolution: hrir\\44\\dtshx.wav\n")
        self.assertIn("# Sala: dtshx", apo.render(profiles.Profile(), "F", surround=True, room="dtshx"))

    def test_unknown_room_from_disk_is_replaced(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            profiles.save(profiles.replace(profiles.default_state(), room="..\\x"), path)
            self.assertEqual(profiles.load(path).room, profiles.State().room)


class BoostAndLevelsTest(unittest.TestCase):
    def test_boost_raises_the_preamp_only_when_on(self):
        self.assertIn("Preamp: 6.00 dB", apo.render(profiles.Profile(), "F", boost=6))
        self.assertIn("Preamp: 0.00 dB", apo.render(profiles.Profile(), "F", enabled=False, boost=6))

    def test_level_boosts_keep_full_headroom(self):
        text = apo.render(profiles.Profile(), "F", surround=True, dialog=9, ambient=2)
        self.assertIn("Preamp: -9.00 dB", text)

    def test_surround_strength_mixes_with_dry_sound(self):
        text = apo.render(profiles.Profile(), "F", surround=True, wet=75)
        self.assertLess(text.index("Copy: DRYL=L DRYR=R"), text.index("afina_hesuvi"))
        self.assertIn("Copy: L=0.75*L+0.25*DRYL R=0.75*R+0.25*DRYR", text)
        self.assertNotIn("DRY", apo.render(profiles.Profile(), "F", surround=True))

    def test_dialog_and_ambient_go_before_the_virtualization(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "HeSuVi").mkdir()
            (root / "HeSuVi" / "hesuvi.txt").write_bytes(b"Include: move.txt\n")
            apo.write(root, "x", "atmos-", 3, -2)
            copy = (root / "HeSuVi" / "afina_hesuvi.txt").read_text(encoding="utf-8")
            levels = (root / "HeSuVi" / "afina_levels.txt").read_text(encoding="utf-8")
        self.assertIn("Include: move.txt\nInclude: afina_levels.txt", copy)
        self.assertIn("CVI=3dB*CVI", levels)
        self.assertIn("RLVI=-2dB*RLVI", levels)


class SceneTest(unittest.TestCase):
    def test_program_rule_brings_its_surround_without_changing_the_state(self):
        base = profiles.default_state()
        state = profiles.replace(base, app_rules={"jogo.exe": "Jogo"},
                                 app_sound={"jogo.exe": {"surround": True, "room": "gsx-"}})
        active = profiles.effective(state, "JOGO.exe")
        self.assertEqual((active.surround, active.room), (True, "gsx-"))
        self.assertEqual(profiles.effective(state, "outro.exe"), state)
        self.assertFalse(state.surround)

    def test_scenes_use_known_modes_and_rooms(self):
        for scene in profiles.SCENES.values():
            self.assertIn(scene["selected"], profiles.default_state().profiles)
            self.assertIn(scene.get("room", profiles.State().room), profiles.ROOMS)

    def test_music_scene_leaves_the_surround_as_the_user_set_it(self):
        self.assertFalse({"surround", "room"} & set(profiles.SCENES["Música"]))


class AdjustTest(unittest.TestCase):
    def setUp(self):
        rule = {"surround": True, "room": "gsx-", "strength": 120}
        self.state = profiles.replace(profiles.default_state(), app_rules={"jogo.exe": "Jogo"},
                                      app_sound={"jogo.exe": rule})

    def test_unrelated_change_does_not_save_the_rule_into_the_state(self):
        state = profiles.adjust(self.state, "jogo.exe", {"mono": True})
        self.assertEqual((state.mono, state.surround, state.auto), (True, False, True))

    def test_changing_what_the_rule_controls_takes_over_what_is_playing(self):
        state = profiles.adjust(self.state, "jogo.exe", {"surround": False})
        self.assertEqual((state.auto, state.selected, state.surround, state.room, state.strength),
                         (True, "Jogo", False, "gsx-", 120))

    def test_without_a_rule_only_the_change_is_applied(self):
        state = profiles.adjust(self.state, "outro.exe", {"surround": True})
        self.assertEqual((state.auto, state.selected, state.surround), (True, "Neutro", True))


class ListeningTest(unittest.TestCase):
    def test_warns_after_long_loud_listening_on_headphones(self):
        timer = listening.ListenTimer(limit=60)
        self.assertFalse(timer.add(59, "Fones de ouvido (X)", 0.8))
        self.assertTrue(timer.add(1, "Fones de ouvido (X)", 0.8))
        self.assertFalse(timer.add(600, "Alto-falantes (X)", 0.9))
        self.assertFalse(timer.add(600, "Fones de ouvido (X)", 0.3))

    def test_detects_low_quality_bluetooth_call_mode(self):
        self.assertTrue(listening.is_call_mode("Headset (AirPods Hands-Free)"))
        self.assertFalse(listening.is_call_mode("Fones de ouvido (AirPods)"))


class RoomSoundTest(unittest.TestCase):
    def test_tour_plays_every_speaker_without_clipping(self):
        for channels in (7, 14):
            impulses = rooms.numpy.zeros((10, channels))
            impulses[0] = 1.0
            sound = rooms.tour(impulses)
        self.assertEqual(sound.shape[1], 2)
        self.assertGreater(len(sound), 7 * 48000 * 0.3)
        self.assertLessEqual(float(abs(sound).max()), rooms.PEAK + 1e-6)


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
