"""Telegram folders in the chat list, and formatting marks in the message box."""

from telegramAccess import messageText, telegram
from telethon.tl import types


def folder(**rules):
    base = {
        "id": 2,
        "title": "Work",
        "pinned": [],
        "include": [],
        "exclude": [],
        "contacts": False,
        "nonContacts": False,
        "groups": False,
        "channels": False,
        "bots": False,
        "excludeMuted": False,
        "excludeRead": False,
        "excludeArchived": False,
    }
    return {**base, **rules}


def chat(chatId, kind="user", **extra):
    return {"id": chatId, "kind": kind, **extra}


def test_folders_follow_telegrams_rules():
    groups = folder(groups=True, exclude=[3], excludeMuted=True)
    assert messageText.inFolder(chat(1, "group"), groups)
    assert not messageText.inFolder(chat(3, "group"), groups)
    assert not messageText.inFolder(chat(4, "group", muted=True), groups)
    assert not messageText.inFolder(chat(5), groups)
    people = folder(contacts=True, include=[9])
    assert messageText.inFolder(chat(6, contact=True), people)
    assert not messageText.inFolder(chat(7), people)
    assert messageText.inFolder(chat(9, "channel"), people)
    unread = folder(nonContacts=True, excludeRead=True)
    assert messageText.inFolder(chat(8, unread=2), unread)
    assert not messageText.inFolder(chat(8), unread)


def test_pinned_chats_come_first_in_a_folder():
    chats = [chat(1), chat(2), chat(3)]
    assert [c["id"] for c in messageText.folderOrder(chats, folder(pinned=[3, 2]))] == [3, 2, 1]


def test_formatting_marks_become_telegrams_formatting():
    clean, entities = telegram.formatText("a **b** __c__ ~~d~~ ||e|| `f` [g](h) snake_case_x")
    assert clean == "a b c d e f [g](h) snake_case_x"
    kinds = [type(e) for e in entities]
    assert kinds == [
        types.MessageEntityBold,
        types.MessageEntityItalic,
        types.MessageEntityStrike,
        types.MessageEntitySpoiler,
        types.MessageEntityCode,
    ]
    assert telegram.formatText("plain") == ("plain", [])


def test_editing_keeps_the_formatting_but_not_links():
    link = types.MessageEntityTextUrl(0, 1, url="https://example.com")
    bold = types.MessageEntityBold(2, 1)
    assert telegram.markedText("a b", [link, bold]) == "a **b**"
    assert telegram.markedText("a b", None) == "a b"
