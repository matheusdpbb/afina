import unittest

from afina import channel


class NamesTest(unittest.TestCase):
    def test_short_name_keeps_what_tells_devices_apart(self):
        for full, short in (
                ("Fones de ouvido (AirPods Pro de Fulano - Find My)", "AirPods Pro de Fulano"),
                ("Alto-falantes (4- Echo Dot-7WQ)", "Echo Dot-7WQ"),
                ("Odyssey G5 (NVIDIA High Definition Audio)", "Odyssey G5"),
                ("Microfone (fifine Microphone)", "fifine Microphone"),
                ("Saída sem parênteses", "Saída sem parênteses")):
            self.assertEqual(channel.short_name(full), short)

    def test_glyph_follows_the_kind_of_device(self):
        self.assertEqual(channel.glyph_of("Fones de ouvido (X)"), "fone")
        self.assertEqual(channel.glyph_of("Alto-falantes (Echo)"), "caixa")
        self.assertEqual(channel.glyph_of("Odyssey (NVIDIA High Definition Audio)"), "monitor")

    def test_fader_position_and_level_are_inverses(self):
        for level in (0.0, 0.3, 1.0):
            self.assertAlmostEqual(channel.level_at(channel.position_of(level, 300, 10), 300, 10), level)
        self.assertEqual(channel.level_at(-50, 300, 10), 1.0)
        self.assertEqual(channel.level_at(999, 300, 10), 0.0)


if __name__ == "__main__":
    unittest.main()
