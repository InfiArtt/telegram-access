# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""Ctrl+T, as in WhatsApp Access: on a message, read it in the user's language, and twice quickly show it;
in the message box, put what the user wrote into the language they chose, and Ctrl+T again gives it back.

Text goes to Google Translate only when the user presses Ctrl+T (see translate.py).
"""

import threading
import time
from collections.abc import Callable
from typing import TYPE_CHECKING

import config
import languageHandler
import ui
import wx
from logHandler import log

from . import messageText
from . import translate as translator
from .configSpec import CONFIG_SECTION
from .dialogs import TextDialog
from .localization import gettext as _

if TYPE_CHECKING:
	from .chatWindow import ChatWindow

# Ctrl+T pressed again within this many seconds on the same message shows the translation in a window.
REPEAT_SECONDS = 1.5


def languageName(code: str) -> str:
	"""A language's name in NVDA's language, from its Google Translate code such as "id" or "zh-CN"."""
	return languageHandler.getLanguageDescription(code.replace("-", "_")) or code


def messagesLanguage() -> str:
	"""The language Ctrl+T translates messages into: the one chosen, or NVDA's own."""
	chosen = config.conf[CONFIG_SECTION]["translateMessagesTo"]
	if chosen:
		return chosen
	language = languageHandler.getLanguage()
	if language.startswith("zh"):
		return "zh-TW" if language in ("zh_TW", "zh_HK") else "zh-CN"
	return language.split("_")[0]


def _withHint(message: str, hint: str) -> str:
	return f"{message}. {hint}" if config.conf[CONFIG_SECTION]["hints"] else message


def _sameLanguage(source: str, target: str) -> bool:
	return bool(source) and source.split("-")[0] == target.split("-")[0]


class Translation:
	def __init__(self, window: "ChatWindow") -> None:
		self.window = window
		self._last: tuple[tuple[int, int], float, str] | None = None
		self._translating: tuple[int, int] | None = None
		self._showWhenDone = False
		self._before: str | None = None
		"""What the user wrote before Ctrl+T translated it, to give back."""
		self._translated = ""

	def message(self, message: dict) -> None:
		"""Ctrl+T on a message."""
		text = message.get("text") or ""
		if not text.strip():
			# Translators: Said when Ctrl+T is pressed on a message without text, such as a sticker.
			ui.message(_("This message has no text"))
			return
		key = (message["chatId"], message["id"])
		last = self._last
		if last and last[0] == key and time.monotonic() - last[1] < REPEAT_SECONDS:
			self._show(message, last[2])
			return
		if self._translating == key:
			# Pressed again before Google answered: show it as soon as it comes.
			self._showWhenDone = True
			return
		target = messagesLanguage()
		self._translating, self._showWhenDone = key, False

		def done(result: tuple[str, str]) -> None:
			translation, source = result
			self._last = (key, time.monotonic(), translation)
			if self._translating != key:
				return
			show = self._showWhenDone
			self._translating, self._showWhenDone = None, False
			if show:
				self._show(message, translation)
			elif _sameLanguage(source, target):
				# Translators: Said when Ctrl+T finds the message already in the user's language.
				ui.message(_("Already in {language}").format(language=languageName(target)))
			else:
				ui.message(
					# Translators: A message translated with Ctrl+T, with the language it was in.
					_("From {language}: {text}").format(language=languageName(source), text=translation)
				)

		self._run(text, target, done)

	def _show(self, message: dict, translation: str) -> None:
		# Translators: The title of the window showing a message translated into the user's language.
		title = _("Translation of a message from {sender}").format(sender=messageText.sender(message))
		TextDialog(self.window, title, translation).ShowModal()

	def myText(self) -> None:
		"""Ctrl+T in the message box."""
		box = self.window.composeBox
		text = box.GetValue()
		if self._before is not None and text == self._translated:
			box.SetValue(self._before)
			box.SetInsertionPointEnd()
			self._before = None
			# Translators: Said when Ctrl+T in the message box puts back what the user wrote before translating.
			ui.message(_("Your own words back: {text}").format(text=box.GetValue()))
			return
		if not text.strip():
			# Translators: Said when Ctrl+T is pressed in an empty message box.
			ui.message(_("Write the message first, then Ctrl+T translates it"))
			return
		target = config.conf[CONFIG_SECTION]["translateMyTextTo"] or "en"

		def done(result: tuple[str, str]) -> None:
			translation, source = result
			if box.GetValue() != text:
				return
			if _sameLanguage(source, target):
				# Translators: Said when Ctrl+T finds what the user wrote already in the language chosen.
				ui.message(_("Already in {language}").format(language=languageName(target)))
				return
			self._before, self._translated = text, translation
			box.SetValue(translation)
			box.SetInsertionPointEnd()
			ui.message(
				_withHint(
					# Translators: What the user wrote, translated with Ctrl+T, with the language it is now in.
					_("In {language}: {text}").format(language=languageName(target), text=translation),
					# Translators: A hint after the user's message was translated.
					_("Enter sends it, Ctrl+T gives back your own words"),
				)
			)

		self._run(text, target, done)

	def _run(self, text: str, target: str, done: Callable[[tuple[str, str]], None]) -> None:
		def failed(error: Exception) -> None:
			self._translating, self._showWhenDone = None, False
			log.debugWarning(f"Telegram Access: translating: {error}")
			# Translators: Said when Ctrl+T could not reach Google Translate.
			ui.message(_("Could not translate. Check the internet connection and try again"))

		def work() -> None:
			try:
				result = translator.translate(text, target)
			except translator.TranslationError as e:
				wx.CallAfter(failed, e)
				return
			wx.CallAfter(lambda: self.window and done(result))

		# Translators: Said while a message is being translated.
		ui.message(_("Translating"))
		threading.Thread(target=work, name="telegramAccess.translate", daemon=True).start()
