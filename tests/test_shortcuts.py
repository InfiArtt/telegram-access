from telegramAccess import shortcuts


def test_shortcuts_text_has_every_section():
    text = shortcuts.shortcutsText()
    for title, items in shortcuts.sections():
        assert title in text
        for keys, action in items:
            assert f"{keys}: {action}" in text
