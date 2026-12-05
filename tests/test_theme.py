import unittest

from song_sorter import theme


class ThemeTest(unittest.TestCase):
    def test_both_themes_define_the_same_keys(self):
        light = set(theme.PALETTES[theme.THEME_LIGHT])
        dark = set(theme.PALETTES[theme.THEME_DARK])
        self.assertEqual(light, dark)
        for key in (
            "bg",
            "surface",
            "text",
            "accent",
            "border",
            "scroll",
            "hairline",
            "primary",
            "primary_hover",
            "primary_fg",
            "danger_fg",
        ):
            self.assertIn(key, light)

    def test_colors_are_hex(self):
        for name, palette in theme.PALETTES.items():
            for key, value in palette.items():
                self.assertRegex(value, r"^#[0-9A-Fa-f]{6}$", f"{name}.{key}")

    def test_unknown_theme_falls_back_to_light(self):
        self.assertEqual(theme.palette("夜的第七章"), theme.PALETTES[theme.THEME_LIGHT])

    def test_tree_tags_cover_every_status(self):
        for name in theme.THEME_CHOICES:
            tags = theme.tree_tags(theme.palette(name))
            self.assertEqual(set(tags), {"move", "skip", "conflict", "warn"})
            for options in tags.values():
                self.assertIn("background", options)
                self.assertIn("foreground", options)

    def test_status_colors_differ_between_themes(self):
        light = theme.tree_tags(theme.palette(theme.THEME_LIGHT))
        dark = theme.tree_tags(theme.palette(theme.THEME_DARK))
        self.assertNotEqual(light["move"]["background"], dark["move"]["background"])

    def test_theme_labels_cover_choices(self):
        self.assertEqual(set(theme.THEME_LABELS), set(theme.THEME_CHOICES))


if __name__ == "__main__":
    unittest.main()
