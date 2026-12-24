import time

from telegramAccess import messageText

NOW = time.mktime((2026, 12, 15, 12, 0, 0, 0, 0, -1))
TODAY_9 = time.mktime((2026, 12, 15, 9, 5, 0, 0, 0, -1))
YESTERDAY = time.mktime((2026, 12, 14, 21, 30, 0, 0, 0, -1))


def test_time_today_yesterday_and_older():
    assert messageText.timeText(TODAY_9, NOW) == "09:05"
    assert messageText.timeText(YESTERDAY, NOW) == "yesterday 21:30"
    assert messageText.timeText(time.mktime((2026, 1, 2, 8, 0, 0, 0, 0, -1)), NOW) == "02/01/2026 08:00"
    assert messageText.timeText(0, NOW) == ""


def test_duration():
    assert messageText.duration(42) == "0:42"
    assert messageText.duration(3725) == "1:02:05"


def test_message_line_names_sender_content_time_and_state():
    message = {"id": 5, "sender": "Budi", "text": "Halo", "date": TODAY_9, "kind": "text"}
    assert messageText.messageLine(message, NOW) == "Budi: Halo, 09:05"
    mine = {"id": 6, "out": True, "text": "Hai", "date": TODAY_9, "kind": "text", "read": True}
    assert messageText.messageLine(mine, NOW) == "You: Hai, 09:05, read"
    mine["read"] = False
    assert messageText.messageLine(mine, NOW).endswith("sent")


def test_message_line_with_quote_forward_media_and_reactions():
    message = {
        "id": 7,
        "sender": "Anas",
        "kind": "voice",
        "duration": 12,
        "text": "",
        "date": TODAY_9,
        "replyTo": {"sender": "Rafli", "text": "Ada yang tahu cara pasang add-on?", "kind": "text"},
        "forwardFrom": "Kanal Berita",
        "reactions": [("👍", 2, False)],
    }
    line = messageText.messageLine(message, NOW)
    assert line.startswith("Anas: Voice message, 0:12")
    assert 'quoting Rafli: "Ada yang tahu cara pasang add-on?"' in line
    assert "forwarded from Kanal Berita" in line
    assert "reactions: 👍 2" in line


def test_channel_post_is_said_with_the_channel_name_views_and_comments():
    post = {"id": 1, "post": True, "sender": "Info NVDA", "text": "Rilis baru", "date": TODAY_9, "views": 120}
    post["comments"] = 4
    line = messageText.messageLine(post, NOW)
    assert line.startswith("Info NVDA: Rilis baru")
    assert "4 comments" in line and "120 views" in line


def test_service_messages():
    joined = {"kind": "service", "action": "join", "sender": "Budi", "date": TODAY_9}
    assert messageText.messageLine(joined, NOW) == "Budi joined, 09:05"
    added = {"kind": "service", "action": "add", "sender": "Ani", "users": ["Budi", "Citra"]}
    assert messageText.content(added) == "Ani added Budi, Citra"
    missed = {"kind": "service", "action": "call", "missed": True}
    assert messageText.content(missed) == "Missed call"


def test_chat_line():
    chat = {
        "title": "Keluarga",
        "kind": "group",
        "unread": 3,
        "muted": True,
        "last": {"sender": "Ibu", "text": "Makan dulu", "date": TODAY_9, "kind": "text"},
    }
    assert messageText.chatLine(chat, NOW) == "Keluarga, group, 3 unread, muted, Ibu: Makan dulu, 09:05"


def test_topic_line():
    topic = {"title": "Pengumuman", "unread": 2, "closed": True, "last": None}
    assert messageText.topicLine(topic, NOW) == "Pengumuman, 2 unread, closed"


def test_filters():
    chats = [
        {"kind": "user", "unread": 1},
        {"kind": "group"},
        {"kind": "channel"},
        {"kind": "bot"},
        {"kind": "saved"},
    ]
    assert [c["kind"] for c in chats if messageText.matchesFilter(c, "personal")] == ["user", "saved"]
    assert [c["kind"] for c in chats if messageText.matchesFilter(c, "unread")] == ["user"]
    assert [c["kind"] for c in chats if messageText.matchesFilter(c, "bots")] == ["bot"]


def test_announcement_and_who_is_announced():
    message = {"sender": "Budi", "text": "Halo", "kind": "text"}
    group = {"title": "Kantor", "kind": "group"}
    person = {"title": "Budi", "kind": "user"}
    assert messageText.announcement(message, group, False) == "New message in Kantor from Budi: Halo"
    assert messageText.announcement(message, person, False) == "New message from Budi: Halo"
    assert messageText.announcement(message, person, False, "sender") == "New message from Budi"
    assert messageText.announcement(message, group, False, "sender") == "New message in Kantor from Budi"
    assert messageText.announcement(message, person, True) == "Budi: Halo"
    assert messageText.shouldAnnounce("all", group, False)
    assert not messageText.shouldAnnounce("personal", group, False)
    assert not messageText.shouldAnnounce("all", {**group, "muted": True}, False)
    assert messageText.shouldAnnounce("openChat", {**group, "muted": True}, True)
    assert not messageText.shouldAnnounce("off", person, True)


def test_long_messages_are_cut_when_announced():
    said = messageText.shortened("a" * 5000)
    assert len(said) < 1100 and said.endswith("the rest is in the chat")


def test_links():
    assert messageText.linksIn("lihat t.me/nvda dan https://nvaccess.org/download.") == [
        "https://t.me/nvda",
        "https://nvaccess.org/download",
    ]


def test_presence_and_typing():
    assert messageText.presenceText({"kind": "user", "online": True}) == "online"
    assert messageText.presenceText({"kind": "user", "lastSeen": TODAY_9}, now=NOW) == "last seen 09:05"
    assert messageText.presenceText({"kind": "group", "members": 12}) == "12 members"
    assert messageText.presenceText({"kind": "user"}, messageText.typingText(["Budi"])) == "Budi is typing…"


def test_poll_lines():
    option = {"text": "Ya", "votes": 3, "chosen": True}
    assert messageText.pollOptionLine(option, 5, True) == "Ya, 3 votes, 60%, your vote"
    assert messageText.pollOptionLine(option, 5, False) == "Ya, your vote"
    assert (
        messageText.pollSummary({"pollMultiple": True, "pollTotal": 5})
        == "Several answers can be chosen, 5 votes in all"
    )


def test_every_error_code_has_its_own_words():
    generic = messageText.errorText("unknown")
    for code in (
        "noApi",
        "apiInvalid",
        "phoneInvalid",
        "codeInvalid",
        "codeExpired",
        "passwordInvalid",
        "flood",
        "notLoggedIn",
        "network",
        "cannotWrite",
        "usernameTaken",
        "inviteInvalid",
        "tooFresh",
    ):
        assert messageText.errorText(code, "30") != generic, code
    assert "30" in messageText.errorText("flood", "30")


def test_what_could_be_a_username():
    assert messageText.looksLikeUsername("@claude_handsome")
    assert messageText.looksLikeUsername("claude_handsome")
    assert not messageText.looksLikeUsername("Claude Handsome")
    assert not messageText.looksLikeUsername("@abc")
    assert not messageText.looksLikeUsername("+62812")


def test_a_message_in_an_exported_chat():
    import time

    date = time.mktime((2026, 12, 17, 14, 5, 0, 0, 0, -1))
    message = {"sender": "Budi", "text": "Halo\nApa kabar?", "kind": "text", "date": date}
    assert messageText.exportLine(message) == "2026-12-17 14:05 Budi: Halo\n    Apa kabar?"


def test_search_matches_turkish_dotted_and_dotless_i():
    assert messageText.matchesSearch({"title": "İbrahim Işık"}, "ibrahim isik")
    assert messageText.matchesSearch({"title": "İbrahim Işık"}, "ıbrahim ışık")
    assert messageText.matchesSearch({"title": "ISPARTA"}, "ısparta")
