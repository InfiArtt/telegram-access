# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""The user's chats as the add-on knows them, kept up to date as messages arrive and are read.

It is kept while NVDA runs, with the window closed too, so a new message can be read out with its chat's name
and whether the chat is muted. It imports nothing from NVDA, so it can be tested on its own.
"""


class ChatStore:
	def __init__(self) -> None:
		self.chats: dict[int, dict] = {}
		self._order: dict[int, int] = {}
		"""Each chat's place in the list as Telegram gave it, which keeps the pinned chats in their order."""

	def setChats(self, chats: list[dict], archived: bool) -> None:
		"""Replace the chats of the main list, or of the archive, with what Telegram gave."""
		for chatId in [i for i, c in self.chats.items() if bool(c.get("archived")) == archived]:
			del self.chats[chatId]
		for index, chat in enumerate(chats):
			chat["archived"] = archived
			self.chats[chat["id"]] = chat
			self._order[chat["id"]] = index

	def add(self, chat: dict) -> dict:
		"""A chat that was not in the list, such as one a new message came from: at the top."""
		chat.setdefault("archived", False)
		self.chats[chat["id"]] = chat
		self._order[chat["id"]] = -1
		return chat

	def get(self, chatId: int | None) -> dict | None:
		return self.chats.get(chatId) if chatId is not None else None

	def ordered(self, archived: bool = False) -> list[dict]:
		"""The chats as Telegram lists them: pinned first, in their order, then the newest message first."""

		def key(chat: dict) -> tuple:
			if chat.get("pinned"):
				return (0, self._order.get(chat["id"], 0), 0.0)
			last = chat.get("last") or {}
			return (1, 0, -last.get("date", 0.0))

		return sorted((c for c in self.chats.values() if bool(c.get("archived")) == archived), key=key)

	def everyChat(self) -> list[dict]:
		"""Every chat, archived ones after the others, each in Telegram's order."""
		return self.ordered(False) + self.ordered(True)

	def unreadChats(self) -> int:
		"""How many chats outside the archive have unread messages, for the window's title."""
		return sum(
			1
			for c in self.chats.values()
			if not c.get("archived") and (c.get("unread") or c.get("markedUnread")) and not c.get("muted")
		)

	def addMessage(self, message: dict, seen: bool) -> dict | None:
		"""A new message: it becomes its chat's last, and counts as unread unless the user sent it or saw it.

		:param seen: Whether the chat is open in the window and the window is in front.
		:return: The chat, or None when it is not in the list yet.
		"""
		chat = self.chats.get(message["chatId"])
		if chat is None:
			return None
		last = chat.get("last")
		if last is None or message["id"] >= last.get("id", 0):
			chat["last"] = message
		if not message.get("out") and not seen:
			chat["unread"] = chat.get("unread", 0) + 1
		if message.get("out") or seen:
			chat["unread"] = 0
			chat["markedUnread"] = False
		return chat

	def edited(self, message: dict) -> None:
		chat = self.chats.get(message["chatId"])
		if chat is not None and (chat.get("last") or {}).get("id") == message["id"]:
			chat["last"] = message

	def readInbox(self, chatId: int, maxId: int) -> dict | None:
		"""The user read the chat up to maxId, here or on another device."""
		chat = self.chats.get(chatId)
		if chat is None:
			return None
		last = chat.get("last") or {}
		if maxId >= last.get("id", 0):
			chat["unread"] = 0
			chat["mentions"] = 0
		chat["markedUnread"] = False
		return chat

	def readOutbox(self, chatId: int, maxId: int) -> dict | None:
		"""The other side read the user's messages up to maxId."""
		chat = self.chats.get(chatId)
		if chat is None:
			return None
		chat["readOutboxMaxId"] = max(chat.get("readOutboxMaxId", 0), maxId)
		last = chat.get("last")
		if last and last.get("out") and last["id"] <= maxId:
			last["read"] = True
		return chat

	def remove(self, chatId: int) -> None:
		self.chats.pop(chatId, None)
		self._order.pop(chatId, None)
