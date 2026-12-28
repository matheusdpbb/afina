import unittest

from afina import profiles, rules


class RulesTest(unittest.TestCase):
    def setUp(self):
        self.state = rules.add(profiles.default_state(), "Spotify.exe", "Música")

    def test_new_rule_only_changes_the_mode_and_turns_automation_on(self):
        state = rules.add(profiles.replace(profiles.default_state(), auto=False), "jogo.exe", "Jogo")
        self.assertEqual((state.app_rules, state.app_sound, state.auto),
                         ({"jogo.exe": "Jogo"}, {}, True))

    def test_surround_choice_can_be_on_off_or_untouched(self):
        self.assertEqual(rules.surround_choice(self.state, "spotify.exe"), rules.KEEP)
        state = rules.set_surround(self.state, "spotify.exe", rules.OFF)
        self.assertEqual(rules.surround_choice(state, "spotify.exe"), rules.OFF)
        self.assertFalse(profiles.effective(profiles.replace(state, surround=True), "spotify.exe").surround)
        state = rules.set_surround(state, "spotify.exe", rules.KEEP)
        self.assertEqual(state.app_sound, {})

    def test_changing_the_mode_keeps_the_surround_choice(self):
        state = rules.set_surround(self.state, "spotify.exe", rules.ON)
        state = rules.set_mode(state, "spotify.exe", "Voz")
        self.assertEqual((state.app_rules["spotify.exe"], rules.surround_choice(state, "spotify.exe")),
                         ("Voz", rules.ON))

    def test_removing_one_rule_keeps_the_others(self):
        state = rules.remove(rules.add(self.state, "jogo.exe", "Jogo"), "spotify.exe")
        self.assertEqual(state.app_rules, {"jogo.exe": "Jogo"})

    def test_names_are_readable(self):
        self.assertEqual(rules.display_name("spotify.exe"), "Spotify")
        self.assertEqual(rules.display_name("league_of_legends.exe"), "League of legends")

    def test_adjusting_by_hand_does_not_turn_automation_off(self):
        self.assertTrue(profiles.customize(self.state, profiles.Profile(bass=3)).auto)
        state = profiles.adjust(self.state, "spotify.exe", {"surround": True})
        self.assertEqual((state.auto, state.selected, state.surround), (True, "Música", True))


if __name__ == "__main__":
    unittest.main()
