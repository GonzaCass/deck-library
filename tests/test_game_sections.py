import pathlib, re, unittest

from deck_library import i18n, ui_tools, ui_tools_app, ui_tools_game, ui_tools_port  # noqa: F401  (registers the tools)

ROOT = pathlib.Path(__file__).resolve().parent.parent


class GameSections(unittest.TestCase):
    def test_every_tool_of_a_game_has_a_section(self):
        """The page of a game sorts its tools by name: a new one must say where it goes."""
        source = (ROOT / 'deck-ui/src/GameSections.tsx').read_text(encoding='utf-8')
        places = re.search(r'const PLACES.*?\{(.*?)\n\};', source, re.S).group(1)
        placed = re.findall(r"'([a-z-]+)'", places)
        backend = pathlib.Path(ui_tools_game.__file__).read_text(encoding='utf-8')
        tools = re.findall(r"^@?tool\('([a-z-]+)', 'game'", backend, re.M)
        self.assertGreater(len(tools), 15)
        self.assertEqual(sorted(placed), sorted(tools))

    def test_every_tool_is_named_in_english(self):
        before = i18n.language()
        self.addCleanup(i18n.set_language, before)
        i18n.set_language('en')
        same = {t for tool in ui_tools.TOOLS.values() for t in (tool.group, tool.label, tool.text) if t and i18n.translate(t) == t}
        self.assertEqual(same - {'Steam', 'Deck Library', 'PS5'}, set())


if __name__ == '__main__':
    unittest.main()
