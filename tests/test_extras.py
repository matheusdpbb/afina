import tempfile
import unittest
from pathlib import Path

from afina import ambience, duel, onair, ptt, sleep, spectrum


class DuelTest(unittest.TestCase):
    def test_winner_of_each_round_builds_the_sound(self):
        game = duel.Duel(flip=lambda: False)
        for _ in duel.ROUNDS:
            game.choose(0)  # sempre a opção com mais daquele som
        self.assertTrue(game.done)
        self.assertEqual((game.result.bass, game.result.voice, game.result.treble), (7.5, 6.0, 7.5))

    def test_no_preference_keeps_the_current_value(self):
        game = duel.Duel(flip=lambda: False)
        for _ in duel.ROUNDS:
            game.choose(None)
        self.assertEqual((game.result.bass, game.result.voice, game.result.treble), (0, 0, 0))

    def test_shuffled_sides_still_apply_what_was_heard(self):
        game = duel.Duel(flip=lambda: True)
        heard = game.pair[0]
        game.choose(0)
        self.assertEqual(game.result, heard)
        self.assertLess(heard.bass, 0)


class PushToTalkTest(unittest.TestCase):
    def test_opens_while_pressed_and_closes_after_a_short_tail(self):
        talk = ptt.PushToTalk(tail=0.2)
        self.assertIs(talk.update(False, 0.0), True)  # começa mudo
        self.assertIsNone(talk.update(False, 0.1))
        self.assertIs(talk.update(True, 1.0), False)
        self.assertIsNone(talk.update(False, 1.1))
        self.assertIsNone(talk.update(False, 1.2))
        self.assertIs(talk.update(False, 1.4), True)


class SleepTest(unittest.TestCase):
    def test_volume_falls_to_zero_over_the_duration(self):
        timer = sleep.SleepTimer(volume=0.8, seconds=100, now=0)
        self.assertEqual(timer.step(0.8, 0), (sleep.FADING, 0.8))
        state, level = timer.step(0.8, 50)
        self.assertEqual(state, sleep.FADING)
        self.assertAlmostEqual(level, 0.4)
        self.assertEqual(timer.step(level, 100), (sleep.FINISHED, 0.8))

    def test_touching_the_volume_cancels(self):
        timer = sleep.SleepTimer(volume=0.5, seconds=100, now=0)
        timer.step(0.5, 10)
        self.assertEqual(timer.step(0.9, 20), (sleep.CANCELLED, 0.9))


class OnAirTest(unittest.TestCase):
    def test_app_names_come_from_the_registry_key(self):
        self.assertEqual(onair.app_name(r"C:#Program Files#Zoom#bin#Zoom.exe"), "Zoom")
        self.assertEqual(onair.app_name("Microsoft.WindowsCamera_8wekyb3d8bbwe"), "WindowsCamera")

    def test_in_use_means_started_and_not_stopped(self):
        self.assertTrue(onair.is_active(133000000000000000, 0))
        self.assertFalse(onair.is_active(133000000000000000, 133000000000000001))
        self.assertFalse(onair.is_active(0, 0))


class AmbienceTest(unittest.TestCase):
    def test_every_sound_loops_without_clipping_or_click(self):
        for name in ambience.SOUNDS:
            sound = ambience.generate(name, seconds=2)
            self.assertLessEqual(float(abs(sound).max()), ambience.PEAK + 1e-6, name)
            self.assertGreater(float(abs(sound).max()), 0.05, name)
            jump = float(abs(sound[0] - sound[-1]).max())
            self.assertLess(jump, float(abs(sound[1:] - sound[:-1]).max()) + 1e-6, name)


class SpectrumTest(unittest.TestCase):
    def test_a_tone_lights_the_bar_of_its_frequency(self):
        numpy = spectrum.numpy
        time = numpy.arange(4096) / 48000
        heights = spectrum.levels(0.5 * numpy.sin(2 * numpy.pi * 1000 * time), 48000)
        self.assertEqual(len(heights), spectrum.BARS)
        loudest = max(range(spectrum.BARS), key=heights.__getitem__)
        low, high = spectrum.edges(loudest)
        self.assertTrue(low <= 1000 <= high)
        self.assertEqual(max(spectrum.levels(numpy.zeros(4096), 48000)), 0)


if __name__ == "__main__":
    unittest.main()


class FakeMics:
    def __init__(self):
        self.current, self.muted = "webcam", {"webcam": False, "headset": True}

    def default_id(self):
        return self.current

    def get(self, mic_id):
        return self.muted.get(mic_id)

    def set(self, mic_id, muted):
        if mic_id not in self.muted:
            return False
        self.muted[mic_id] = muted
        return True


class MicGuardTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path, self.mics = Path(folder.name) / "mic.json", FakeMics()

    def test_every_touched_microphone_goes_back_to_how_it_was(self):
        guard = ptt.MicGuard(self.mics, self.path)
        guard.ensure(True)
        self.mics.current = "headset"
        guard.ensure(False)
        guard.restore()
        self.assertEqual(self.mics.muted, {"webcam": False, "headset": True})
        self.assertFalse(self.path.exists())

    def test_reasserts_when_another_program_unmutes(self):
        guard = ptt.MicGuard(self.mics, self.path)
        guard.ensure(True)
        self.mics.muted["webcam"] = False
        self.assertTrue(guard.ensure(True))
        self.assertTrue(self.mics.muted["webcam"])
        self.assertFalse(guard.ensure(True))

    def test_after_a_crash_the_original_state_is_recovered(self):
        ptt.MicGuard(self.mics, self.path).ensure(True)  # encerrado sem restaurar
        ptt.MicGuard(self.mics, self.path).restore()
        self.assertFalse(self.mics.muted["webcam"])

    def test_absent_microphone_is_kept_to_restore_later(self):
        guard = ptt.MicGuard(self.mics, self.path)
        guard.ensure(True)
        del self.mics.muted["webcam"]
        guard.restore()
        self.assertTrue(self.path.exists())


class VolumeKeyTest(unittest.TestCase):
    def test_one_volume_key_press_cancels_sleep(self):
        timer = sleep.SleepTimer(volume=0.5, seconds=1000, now=0)
        self.assertEqual(timer.step(0.52, 1)[0], sleep.CANCELLED)
