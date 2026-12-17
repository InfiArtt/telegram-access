"""What the message box offers after "/", "@" and ":", and where mentions by name end up."""

from telegramAccess import suggestions as s


def test_each_mark_is_found_only_where_it_should_be():
    assert s.typedAt(s.COMMAND_PATTERN, "/sta", 4) == "sta"
    assert s.typedAt(s.COMMAND_PATTERN, "hi /sta", 7) is None
    assert s.typedAt(s.MENTION_PATTERN, "hai @raf", 8) == "raf"
    assert s.typedAt(s.MENTION_PATTERN, "mail@raf", 8) is None
    assert s.typedAt(s.EMOJI_PATTERN, "halo :sen", 9) == "sen"
    assert s.typedAt(s.EMOJI_PATTERN, "jam 10:30", 9) is None
    assert s.typedAt(s.EMOJI_PATTERN, "halo :s", 7) is None


def test_the_suggestion_replaces_what_was_typed():
    assert s.replaceTyped(s.EMOJI_PATTERN, "halo :sen kamu", 9, "😀") == ("halo 😀 kamu", 6)
    assert s.replaceTyped(s.COMMAND_PATTERN, "/st", 3, "/start ") == ("/start ", 7)
    assert s.replaceTyped(s.MENTION_PATTERN, "hai @ra", 7, "@rafli ") == ("hai @rafli ", 11)


def test_commands_and_people_match_from_the_start_of_a_word():
    commands = [{"command": "start", "description": ""}, {"command": "help", "description": ""}]
    assert [c["command"] for c in s.matchCommands(commands, "")] == ["start", "help"]
    assert [c["command"] for c in s.matchCommands(commands, "HE")] == ["help"]
    people = [{"name": "Rafli Pratama", "username": ""}, {"name": "Budi", "username": "rexya"}]
    assert [p["name"] for p in s.matchPeople(people, "pra")] == ["Rafli Pratama"]
    assert [p["name"] for p in s.matchPeople(people, "rex")] == ["Budi"]


def test_emoji_whose_name_starts_so_come_first():
    emoji = [("🙂", ["slightly smiling face"]), ("😀", ["grinning face", "wajah tersenyum lebar"])]
    assert s.matchEmoji(emoji, "smil") == ["🙂"]
    assert s.matchEmoji(emoji, "face") == ["🙂", "😀"]
    assert s.matchEmoji(emoji, "wajah") == ["😀"]
    assert s.matchEmoji(emoji, "slightly_smiling") == ["🙂"]


def test_cldr_entries_that_are_not_emoji_are_left_out():
    assert s.isEmoji("😀") and s.isEmoji("❤️") and s.isEmoji("☀")
    assert not s.isEmoji("@") and not s.isEmoji("†")


def test_mentions_are_counted_in_utf16_and_in_text_order():
    text = "😀 Rafli dan Budi"
    entities = s.mentionEntities(text, [("Budi", 2), ("Rafli", 1), ("Siti", 3)])
    # The emoji counts as two units, as Telegram counts it; Siti was deleted from the text.
    assert entities == [(3, 5, 1), (13, 4, 2)]
    assert s.mentionEntities("Budi Budi", [("Budi", 1), ("Budi", 2)]) == [(0, 4, 1), (5, 4, 2)]


def test_an_inline_bot_is_asked_after_its_name_and_a_space():
    text = "@gif kucing lucu"
    assert s.inlineQuery(text, len(text)) == ("gif", "kucing lucu")
    assert s.inlineQuery("@gif", 4) is None
    assert s.inlineQuery("halo @gif cat", 13) is None
    assert s.inlineQuery("@wiki ", 6) == ("wiki", "")
