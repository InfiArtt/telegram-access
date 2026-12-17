# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""The suggestions in the message box: a bot's commands after "/", people after "@", emoji after ":", and an
inline bot's results after "@bot " at the start (such as "@gif cat"), which Enter sends at once.

Up and Down Arrow choose a command or a person, Left and Right Arrow an emoji, as in WhatsApp Access; Enter puts
the chosen one in, Escape closes the suggestions. Nothing is chosen until an arrow is pressed, so Enter still
sends what was typed.
"""

import os
from typing import TYPE_CHECKING

import config
import globalVars
import languageHandler
import ui
import wx

from . import sounds, suggestions
from .configSpec import CONFIG_SECTION
from .localization import gettext as _
from .telegram import TelegramError

if TYPE_CHECKING:
	from .chatWindow import ChatWindow

# Waiting this long after the last letter before asking Telegram for a group's people.
MEMBER_SEARCH_DELAY_MS = 300
# And before asking an inline bot, which is slower and gets a new answer for every letter.
INLINE_DELAY_MS = 600

_emoji: list[tuple[str, list[str]]] | None = None


def _allEmoji() -> list[tuple[str, list[str]]]:
	"""NVDA's emoji names, read once."""
	global _emoji
	if _emoji is None:
		folder = os.path.join(globalVars.appDir, "locale")
		_emoji = suggestions.emojiNames(folder, languageHandler.getLanguage())
	return _emoji


def inlineLabel(item: dict) -> str:
	"""How an inline bot's result is read: its title and description, or what kind it is (gif, photo...)."""
	parts = [p for p in (item["title"], item["description"]) if p]
	return ": ".join(parts) if parts else item["type"] or "?"


def _withHint(message: str, hint: str) -> str:
	if config.conf[CONFIG_SECTION]["hints"]:
		return f"{message}. {hint}"
	return message


class ComposeSuggestions:
	def __init__(self, window: "ChatWindow") -> None:
		self.window = window
		self.kind: str | None = None
		"""What is offered: "command", "mention", "emoji" or "inline"; None when nothing is."""
		self.items: list = []
		self.index = -1
		self._commands: dict[int, list[dict]] = {}
		"""Each chat's bot commands, asked for once."""
		self._people: dict[int, dict[int, dict]] = {}
		"""People found in each group, by id, so the list grows as more names are typed."""
		self._searchTimer: wx.CallLater | None = None
		self._inlineTimer: wx.CallLater | None = None
		self._inlineAsked: tuple[int, str, str] | None = None
		"""The last inline query sent (chat id, bot, query), so an answer to an older one is dropped."""
		self.mentioned: list[tuple[str, int]] = []
		"""People without a username put in by name, with their ids, to send as mentions."""

	@property
	def isOpen(self) -> bool:
		return bool(self.items)

	@property
	def chosen(self) -> bool:
		return self.index >= 0

	def _chat(self) -> dict:
		return self.window.chat or {}

	def update(self) -> None:
		"""After the text or cursor changed: offer what fits what was typed before the cursor."""
		box = self.window.composeBox
		text, position = box.GetValue(), box.GetInsertionPoint()
		chat = self._chat()
		inline = suggestions.inlineQuery(text, position)
		if inline is not None and chat:
			self._offerInline(*inline)
			return
		if self._inlineTimer is not None:
			self._inlineTimer.Stop()
		typed = suggestions.typedAt(suggestions.COMMAND_PATTERN, text, position)
		if typed is not None and chat.get("kind") in ("bot", "group"):
			self._offerCommands(typed)
			return
		typed = suggestions.typedAt(suggestions.MENTION_PATTERN, text, position)
		if typed is not None and chat.get("kind") == "group":
			self._offerPeople(typed)
			return
		typed = suggestions.typedAt(suggestions.EMOJI_PATTERN, text, position)
		if typed is not None:
			self._show("emoji", suggestions.matchEmoji(_allEmoji(), typed))
			return
		self.close()

	def _offerCommands(self, typed: str) -> None:
		chatId = self._chat()["id"]
		commands = self._commands.get(chatId)
		if commands is not None:
			self._show("command", suggestions.matchCommands(commands, typed))
			return

		def got(found: list[dict]) -> None:
			self._commands[chatId] = found
			if self.window and self._chat().get("id") == chatId:
				self.update()

		def failed(error: TelegramError) -> None:
			self._commands[chatId] = []

		self._commands[chatId] = []
		self.window.session.botCommands(chatId, got, failed)

	def _offerInline(self, bot: str, query: str) -> None:
		chatId = self._chat()["id"]
		if self._inlineTimer is not None:
			self._inlineTimer.Stop()

		def ask() -> None:
			asked = (chatId, bot, query)
			self._inlineAsked = asked

			def got(found: list[dict]) -> None:
				if self.window and self._inlineAsked == asked:
					if found:
						self._show("inline", found)
					else:
						self.close()

			self.window.session.inlineQuery(chatId, bot, query, got, lambda error: None)

		self._inlineTimer = wx.CallLater(INLINE_DELAY_MS, ask)

	def _offerPeople(self, typed: str) -> None:
		chatId = self._chat()["id"]
		known = list(self._people.get(chatId, {}).values())
		self._show("mention", suggestions.matchPeople(known, typed))
		if self._searchTimer is not None:
			self._searchTimer.Stop()

		def search() -> None:
			def got(found: list[dict]) -> None:
				people = self._people.setdefault(chatId, {})
				before = len(people)
				for person in found:
					people[person["id"]] = person
				if len(people) != before and self.window and self._chat().get("id") == chatId:
					self.update()

			self.window.session.members(chatId, typed, got, lambda error: None)

		self._searchTimer = wx.CallLater(MEMBER_SEARCH_DELAY_MS, search)

	def _show(self, kind: str, items: list) -> None:
		if not items:
			self.close()
			return
		wasOpen = self.isOpen and self.kind == kind
		chosenItem = self.items[self.index] if wasOpen and self.chosen else None
		self.kind, self.items = kind, items
		self.index = items.index(chosenItem) if chosenItem in items else -1
		if wasOpen and kind != "inline":
			return
		if kind == "emoji":
			# Translators: Read out when the user types ":" and part of an emoji's name.
			count = _("{count} emoji").format(count=len(items))
			# Translators: A hint after the number of emoji offered for what the user typed.
			hint = _("Left and Right Arrow to choose, Enter to add")
		elif kind == "inline":
			# Translators: Read out when an inline bot (such as @gif) answered: how many results it gave.
			count = _("{count} results").format(count=len(items))
			# Translators: A hint after the number of an inline bot's results.
			hint = _("Up and Down Arrow to choose, Enter to send")
		elif kind == "command":
			# Translators: Read out when the user types "/" in a chat with a bot: how many commands fit.
			count = _("{count} commands").format(count=len(items))
			# Translators: A hint after the number of commands or people offered.
			hint = _("Up and Down Arrow to choose, Enter to add")
		else:
			# Translators: Read out when the user types "@" in a group: how many people fit.
			count = _("{count} people").format(count=len(items))
			# Translators: A hint after the number of commands or people offered.
			hint = _("Up and Down Arrow to choose, Enter to add")
		ui.message(_withHint(count, hint))

	def handlesKey(self, key: int) -> bool:
		"""Whether an arrow key moves through what is offered now."""
		if not self.isOpen:
			return False
		if self.kind == "emoji":
			return key in (wx.WXK_LEFT, wx.WXK_RIGHT)
		return key in (wx.WXK_UP, wx.WXK_DOWN)

	def move(self, key: int) -> None:
		step = -1 if key in (wx.WXK_UP, wx.WXK_LEFT) else 1
		count = len(self.items)
		self.index = (self.index + step) % count if self.chosen else (0 if step > 0 else count - 1)
		item = self.items[self.index]
		if self.kind == "emoji":
			label = item
		elif self.kind == "inline":
			label = inlineLabel(item)
		elif self.kind == "command":
			label = (
				f"/{item['command']}: {item['description']}" if item["description"] else f"/{item['command']}"
			)
		else:
			label = f"{item['name']}, @{item['username']}" if item["username"] else item["name"]
		ui.message(
			# Translators: One suggestion in the message box, then its position, such as "/start, 2 of 5".
			_("{item}, {position} of {count}").format(item=label, position=self.index + 1, count=count)
		)

	def insert(self) -> None:
		"""Enter: put the chosen suggestion in place of what was typed."""
		item = self.items[self.index]
		box = self.window.composeBox
		if self.kind == "inline":
			self._sendInline(item)
			return
		if self.kind == "emoji":
			pattern, replacement = suggestions.EMOJI_PATTERN, item
		elif self.kind == "command":
			pattern, replacement = suggestions.COMMAND_PATTERN, f"/{item['command']} "
		elif item["username"]:
			pattern, replacement = suggestions.MENTION_PATTERN, f"@{item['username']} "
		else:
			pattern, replacement = suggestions.MENTION_PATTERN, f"{item['name']} "
			self.mentioned.append((item["name"], item["id"]))
		text, position = suggestions.replaceTyped(
			pattern, box.GetValue(), box.GetInsertionPoint(), replacement
		)
		self.close()
		box.ChangeValue(text)
		box.SetInsertionPoint(position)
		ui.message(replacement.strip())

	def _sendInline(self, item: dict) -> None:
		window = self.window
		chat = self._chat()
		self.close()
		window.composeBox.ChangeValue("")

		def sent(result: object) -> None:
			sounds.play(sounds.SENT)

		window.session.sendInline(chat["id"], item["key"], window.thread, sent, window._showError)

	def close(self, announce: bool = False) -> None:
		if announce and self.isOpen:
			# Translators: Read out when the user closes the suggestions in the message box.
			ui.message(_("Suggestions closed"))
		self.kind, self.items, self.index = None, [], -1

	def takeMentioned(self) -> list[tuple[str, int]]:
		"""The people put in by name, for sendText; forgets them for the next message."""
		mentioned, self.mentioned = self.mentioned, []
		return mentioned

	def chatChanged(self) -> None:
		self.close()
		self._inlineAsked = None
		if self._inlineTimer is not None:
			self._inlineTimer.Stop()
		self.mentioned = []
		if self._searchTimer is not None:
			self._searchTimer.Stop()
