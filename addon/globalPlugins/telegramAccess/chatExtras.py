# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""More ways around an open chat: pinned messages (Alt+4), unread mentions (Ctrl+Shift+M) and reactions
(Ctrl+Shift+Y), the message replied to (Alt+Q), who read or reacted to a message, scheduled messages, and drafts
kept in Telegram so its other apps show them too.
"""

import datetime
import os
import time
from typing import TYPE_CHECKING

import ui
import wx

from . import fileSafety, messageText, sounds
from .dialogs import ListDialog
from .localization import gettext as _

if TYPE_CHECKING:
	from .chatWindow import ChatWindow

# How many days ahead the schedule dialog offers.
SCHEDULE_DAYS = 7


class ChatExtras:
	def __init__(self, window: "ChatWindow") -> None:
		self.window = window

	@property
	def session(self):
		return self.window.session

	# Going to messages ----------------------------------------------------------------------------------

	def pinned(self) -> None:
		"""Alt+4: the chat's pinned messages, to go to one."""
		window = self.window
		chat, thread = window.chat, window.thread
		if chat is None:
			return

		def got(found: list[dict]) -> None:
			if not found:
				# Translators: Said when the open chat has no pinned messages.
				ui.message(_("No pinned messages"))
				return
			if len(found) == 1:
				window._goToMessage(found[0]["id"])
				return
			now = time.time()

			def goTo(index: int) -> bool:
				window._goToMessage(found[index]["id"])
				return False

			ListDialog(
				window,
				# Translators: The title of the list of a chat's pinned messages, with how many.
				_("{count} pinned messages").format(count=len(found)),
				# Translators: The label of the list of a chat's pinned messages.
				_("&Pinned messages, newest first:"),
				[messageText.messageLine(m, now) for m in found],
				# Translators: The button that goes to the chosen message in the chat.
				[(_("&Go to message"), goTo)],
			).ShowModal()

		self.session.pinnedMessages(chat["id"], thread, got, window._showError)

	def nextUnread(self, reactions: bool) -> None:
		"""Ctrl+Shift+M: the oldest unread message mentioning the user; Ctrl+Shift+Y: the oldest of the user's
		messages with a new reaction."""
		window = self.window
		chat = window.chat
		if chat is None:
			return

		def got(ids: list[int]) -> None:
			if not ids:
				ui.message(
					# Translators: Said by Ctrl+Shift+Y when no message of the user's has new reactions.
					_("No new reactions")
					if reactions
					# Translators: Said by Ctrl+Shift+M when no unread message mentions the user.
					else _("No unread mentions")
				)
				return
			window._goToMessage(ids[0])
			if len(ids) > 1:
				ui.message(
					# Translators: Said after going to an unread mention, with how many more there are.
					_("{count} more").format(count=len(ids) - 1)
				)

		self.session.unreadMentions(chat["id"], window.thread, reactions, got, window._showError)

	def replied(self) -> None:
		"""Alt+Q: the message the selected one answers."""
		message = self.window._selectedMessage()
		replyTo = (message or {}).get("replyTo")
		if not replyTo:
			# Translators: Said by Alt+Q on a message that does not answer another.
			ui.message(_("This message is not a reply"))
			return
		self.window._goToMessage(replyTo["id"])

	# Who read and reacted -------------------------------------------------------------------------------

	def readers(self, message: dict) -> None:
		window = self.window

		def got(people: list[dict]) -> None:
			now = time.time()
			lines = [
				# Translators: One person who read a message, and when, such as "Budi, 21:30".
				_("{name}, {time}").format(name=p["name"], time=messageText.timeText(p["date"], now))
				for p in people
			]
			# Translators: Shown when nobody has read the message yet, or Telegram does not say.
			ListDialog(window, _("Read by"), _("&Read by:"), lines or [_("Nobody yet")], []).ShowModal()

		self.session.readers(message["chatId"], message["id"], got, window._showError)

	def reactions(self, message: dict) -> None:
		window = self.window

		def got(found: list[dict]) -> None:
			lines = [f"{r['reaction']} {r['name']}" for r in found]
			# Translators: Shown when nobody has reacted to the message.
			ListDialog(window, _("Reactions"), _("&Reactions:"), lines or [_("No reactions")], []).ShowModal()

		self.session.reactionList(message["chatId"], message["id"], got, window._showError)

	# Scheduled messages ---------------------------------------------------------------------------------

	def schedule(self) -> None:
		"""Ctrl+Alt+Enter in the message box: send what was written at a time the user chooses."""
		window = self.window
		if not window.composeBox.GetValue().strip() or window._editing is not None:
			return
		when = askScheduleTime(window)
		if when:
			window._sendText(schedule=when)

	def exportChat(self, chat: dict) -> None:
		"""Write the whole chat to a text file the user picks, to keep it or read it elsewhere."""
		window = self.window
		folder = wx.StandardPaths.Get().GetDocumentsDir()
		name = fileSafety.safeFileName(chat.get("title") or "Telegram") + ".txt"
		with wx.FileDialog(
			window,
			# Translators: The title of the window choosing where to save an exported chat.
			_("Export chat"),
			defaultDir=folder,
			defaultFile=name,
			# Translators: The kind of file a chat is exported to.
			wildcard=_("Text files (*.txt)|*.txt"),
			style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
		) as dialog:
			if dialog.ShowModal() != wx.ID_OK:
				return
			path = dialog.GetPath()
		# Translators: The first line of an exported chat, with the chat's name and when it was exported.
		header = _("Telegram chat: {chat}, exported {date}").format(
			chat=chat.get("title", ""), date=time.strftime("%Y-%m-%d %H:%M")
		)
		# Translators: Said when exporting a chat starts; long chats take a while.
		ui.message(_("Exporting the chat. Long chats take a while."))

		def progress(count: int) -> None:
			# Translators: Said now and then while a chat is exported, with how many messages are written.
			ui.message(_("{count} messages so far").format(count=count))

		def done(count: int) -> None:
			sounds.play(sounds.SENT)
			ui.message(
				# Translators: Said after a chat was exported, with how many messages and the file's name.
				_("Exported {count} messages to {file}").format(count=count, file=os.path.basename(path))
			)

		window.session.exportChat(
			chat["id"], path, header, messageText.exportLine, progress, done, window._showError
		)

	def savedFrom(self, chat: dict) -> None:
		"""In Saved Messages: the chats messages were saved from; choosing one shows only those."""
		window = self.window

		def got(found: list[dict]) -> None:
			if not found:
				# Translators: Said when Saved Messages has no messages saved from other chats.
				ui.message(_("No messages saved from other chats yet"))
				return

			def show(index: int) -> None:
				source = found[index]
				window.openChat(chat, {"kind": "savedFrom", "id": source["id"], "title": source["title"]})

			ListDialog(
				window,
				# Translators: The title of the list of chats the user saved messages from.
				_("Saved from"),
				# Translators: The label of the list of chats the user saved messages from, newest first.
				_("&Chats messages were saved from:"),
				[source["title"] for source in found],
				# Translators: The button that shows the messages saved from the chosen chat.
				[(_("&Show messages"), show)],
			).ShowModal()

		window.session.savedDialogs(got, window._showError)

	def scheduled(self, chat: dict) -> None:
		"""The chat's scheduled messages: send one now, or delete it."""
		window = self.window

		def got(found: list[dict]) -> None:
			if not found:
				# Translators: Said when the chat has no messages waiting to be sent.
				ui.message(_("No scheduled messages"))
				return

			def act(index: int, sendNow: bool) -> bool:
				message = found[index]

				def done(result: object) -> None:
					# Translators: Said after a scheduled message was sent at once, or deleted.
					ui.message(_("Sent") if sendNow else _("Deleted"))

				self.session.scheduledAction(chat["id"], [message["id"]], sendNow, done, window._showError)
				return False

			lines = [
				# Translators: A scheduled message: when it will be sent, then the message.
				_("{time}: {message}").format(
					time=messageText.timeText(m["date"]), message=messageText.content(m) or m.get("text", "")
				)
				for m in found
			]
			ListDialog(
				window,
				# Translators: The title of the list of a chat's scheduled messages.
				_("Scheduled messages"),
				# Translators: The label of the list of a chat's scheduled messages.
				_("&Waiting to be sent:"),
				lines,
				[
					# Translators: A button that sends a scheduled message now.
					(_("Send &now"), lambda index: act(index, True)),
					# Translators: A button that deletes a scheduled message.
					(_("&Delete"), lambda index: act(index, False)),
				],
			).ShowModal()

		self.session.scheduledMessages(chat["id"], got, window._showError)

	# Drafts ---------------------------------------------------------------------------------------------

	def restoreDraft(self, chat: dict) -> None:
		"""Opening a chat: put back what the user had written in it, here or in another Telegram app."""
		draft = chat.get("draft") or ""
		if draft and not self.window.composeBox.GetValue():
			self.window.composeBox.ChangeValue(draft)
			self.window.composeBox.SetInsertionPointEnd()

	def keepDraft(self, chat: dict | None, thread: dict | None) -> None:
		"""Leaving a chat: keep what is written, or clear the old draft if the box was emptied."""
		window = self.window
		if chat is None or thread is not None or window._editing is not None:
			return
		text = window.composeBox.GetValue().strip()
		if text != (chat.get("draft") or ""):
			chat["draft"] = text
			stored = window.store.get(chat["id"])
			if stored is not None:
				stored["draft"] = text
			self.session.saveDraft(chat["id"], text)


def askScheduleTime(parent: wx.Window) -> float:
	"""Ask the day and time to send at; the time as a timestamp, or 0 when cancelled."""
	today = datetime.date.today()
	days = [today + datetime.timedelta(days=offset) for offset in range(SCHEDULE_DAYS + 1)]
	dialog = wx.Dialog(
		parent,
		# Translators: The title of the window that chooses when to send a message.
		title=_("Schedule message"),
	)
	sizer = wx.BoxSizer(wx.VERTICAL)
	# Translators: The label of the choice of day to send a scheduled message.
	sizer.Add(wx.StaticText(dialog, label=_("&Day:")), 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
	names = [
		# Translators: A day to send a scheduled message.
		_("Today"),
		# Translators: A day to send a scheduled message.
		_("Tomorrow"),
		*(day.strftime("%A %d/%m") for day in days[2:]),
	]
	dayChoice = wx.Choice(dialog, choices=names)
	dayChoice.SetSelection(0)
	sizer.Add(dayChoice, 0, wx.ALL, 10)
	sizer.Add(
		# Translators: The label of the box with the time to send a scheduled message, such as 21:30.
		wx.StaticText(dialog, label=_("&Time (hours:minutes, such as 21:30):")),
		0,
		wx.LEFT | wx.RIGHT,
		10,
	)
	inAnHour = datetime.datetime.now() + datetime.timedelta(hours=1)
	timeBox = wx.TextCtrl(dialog, value=inAnHour.strftime("%H:%M"))
	sizer.Add(timeBox, 0, wx.ALL, 10)
	buttons = dialog.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
	# Translators: The button that schedules the message.
	dialog.FindWindowById(wx.ID_OK).SetLabel(_("&Schedule"))
	# Translators: The button that closes a window without doing anything.
	dialog.FindWindowById(wx.ID_CANCEL).SetLabel(_("Cancel"))
	sizer.Add(buttons, 0, wx.ALL, 10)
	dialog.SetSizerAndFit(sizer)
	dialog.CentreOnScreen()
	dayChoice.SetFocus()
	try:
		while dialog.ShowModal() == wx.ID_OK:
			when = scheduleTime(days[dayChoice.GetSelection()], timeBox.GetValue())
			if when is None:
				# Translators: Said when the time to send a scheduled message is not hours and minutes.
				ui.message(_("Type the time as hours and minutes, such as 21:30."))
			elif when <= time.time() + 60:
				# Translators: Said when the time chosen for a scheduled message has passed.
				ui.message(_("That time has passed. Choose a later one."))
			else:
				return when
			timeBox.SetFocus()
		return 0
	finally:
		dialog.Destroy()


def scheduleTime(day: datetime.date, text: str) -> float | None:
	"""A day and a time typed as "21:30" or "21.30", as a timestamp; None when the time is not one."""
	parts = text.strip().replace(".", ":").split(":")
	try:
		hours, minutes = int(parts[0]), int(parts[1]) if len(parts) > 1 else 0
		return datetime.datetime.combine(day, datetime.time(hours, minutes)).timestamp()
	except (ValueError, IndexError):
		return None
