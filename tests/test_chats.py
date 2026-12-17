from telegramAccess.chats import ChatStore


def chat(chatId, date=0.0, **extra):
    return {"id": chatId, "title": str(chatId), "last": {"id": 1, "date": date}, "unread": 0, **extra}


def test_pinned_first_then_newest():
    store = ChatStore()
    store.setChats(
        [chat(1, 10, pinned=True), chat(2, 30), chat(3, 50), chat(4, 5, pinned=True)], archived=False
    )
    assert [c["id"] for c in store.ordered()] == [1, 4, 3, 2]


def test_new_message_counts_unread_unless_seen_or_sent():
    store = ChatStore()
    store.setChats([chat(1)], archived=False)
    store.addMessage({"id": 2, "chatId": 1, "date": 99}, seen=False)
    assert store.get(1)["unread"] == 1
    assert [c["id"] for c in store.ordered()] == [1]
    store.addMessage({"id": 3, "chatId": 1, "date": 100}, seen=True)
    assert store.get(1)["unread"] == 0
    store.addMessage({"id": 4, "chatId": 1, "date": 101}, seen=False)
    store.addMessage({"id": 5, "chatId": 1, "date": 102, "out": True}, seen=False)
    assert store.get(1)["unread"] == 0
    assert store.addMessage({"id": 1, "chatId": 99}, seen=False) is None


def test_reading_and_the_other_side_reading():
    store = ChatStore()
    store.setChats([chat(1, unread=4, mentions=2)], archived=False)
    store.get(1)["last"] = {"id": 10, "out": True}
    store.readInbox(1, 10)
    assert store.get(1)["unread"] == 0
    assert store.get(1)["mentions"] == 0
    store.readOutbox(1, 10)
    assert store.get(1)["last"]["read"]


def test_archive_is_kept_apart_and_unread_count_leaves_muted_out():
    store = ChatStore()
    store.setChats([chat(1, unread=1), chat(2, unread=2, muted=True)], archived=False)
    store.setChats([chat(3, unread=5)], archived=True)
    assert [c["id"] for c in store.ordered(True)] == [3]
    assert store.unreadChats() == 1
    store.setChats([chat(1)], archived=False)
    assert 3 in store.chats and 2 not in store.chats
