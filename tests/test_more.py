import unittest

from afina import apo, headphones, profiles, routing, updates


class HeadphonesTest(unittest.TestCase):
    def test_search_matches_every_word_in_any_order(self):
        found = headphones.search("pro airpods")
        self.assertIn("Apple AirPods Pro", found)
        self.assertTrue(all("airpods" in n.lower() and "pro" in n.lower() for n in found))

    def test_filters_of_a_model_are_ready_to_apply(self):
        filters = headphones.filters("Apple AirPods Pro")
        self.assertEqual(len(filters), 10)
        self.assertTrue(all(f.kind in ("PK", "LSC", "HSC") for f in filters))
        self.assertEqual(headphones.filters("Não existe"), ())
        self.assertEqual(headphones.filters(""), ())

    def test_suggests_a_search_from_the_device_name(self):
        self.assertEqual(headphones.suggestion("Fones (AirPods Pro de Fulano)"), "AirPods Pro")
        self.assertEqual(headphones.suggestion("Alto-falantes (Echo Dot)"), "")


class CorrectionPerOutputTest(unittest.TestCase):
    def test_each_output_remembers_its_headphone(self):
        state = profiles.replace(profiles.default_state(), headphone="Apple AirPods Pro")
        state = profiles.remember(state, "AirPods")
        other = profiles.recall(state, "Echo")
        self.assertEqual(other.headphone, "")
        self.assertEqual(profiles.recall(other, "AirPods").headphone, "Apple AirPods Pro")

    def test_correction_is_applied_and_headroom_covers_it(self):
        correction = headphones.filters("Apple AirPods Pro")
        plain = apo.render(profiles.Profile(), "Fone")
        fixed = apo.render(profiles.Profile(), "Fone", correction=correction)
        self.assertGreater(fixed.count("Filter: ON"), plain.count("Filter: ON"))
        self.assertNotIn("Preamp: 0.00 dB", fixed)

    def test_other_outputs_get_their_own_section(self):
        other = apo.render(profiles.Profile(bass=4), "Alto-falantes (Echo Dot)")
        text = apo.render(profiles.Profile(), "Fones (AirPods)", others=(other,))
        self.assertIn("Device: Fones AirPods", text)
        self.assertIn("Device: Alto-falantes Echo Dot", text)
        self.assertEqual(text.count("# Gerado"), 1)
        self.assertTrue(text.endswith("Device: all\n"))


class OtherOutputsTest(unittest.TestCase):
    def test_skips_keys_that_would_also_match_another_output(self):
        current = "Fones de ouvido AirPods Pro"
        keys = [current, "AirPods Pro", "Alto-falantes Echo Dot", "Echo Dot", "Monitor"]
        self.assertEqual(apo.distinct_patterns(keys, current), ["Alto-falantes Echo Dot", "Monitor"])


class RoutingIdTest(unittest.TestCase):
    def test_device_id_round_trip(self):
        full = routing.wrap_id("{0.0.0.00000000}.{abc}")
        self.assertTrue(full.startswith("\\\\?\\SWD#MMDEVAPI#"))
        self.assertEqual(routing.unwrap_id(full), "{0.0.0.00000000}.{abc}")
        self.assertEqual(routing.wrap_id(""), "")


class UpdatesTest(unittest.TestCase):
    def test_only_a_higher_version_counts(self):
        self.assertTrue(updates.is_newer("v1.10.0", "1.9.0"))
        self.assertFalse(updates.is_newer("v1.4.0", "1.4.0"))
        self.assertFalse(updates.is_newer("qualquer", "1.4.0"))

    def test_only_links_to_the_project_are_accepted(self):
        good = {"tag_name": "v9.0.0", "html_url": updates.PAGE + "/tag/v9.0.0"}
        self.assertEqual(updates.parse(good, "1.0.0"), ("9.0.0", good["html_url"]))
        self.assertIsNone(updates.parse({**good, "html_url": "https://exemplo.com/x"}, "1.0.0"))


if __name__ == "__main__":
    unittest.main()
