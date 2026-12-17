# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""The smaller windows: lists to choose from, text to read, polls, profile, privacy, and new chats."""

from collections.abc import Callable

import ui
import wx

from . import messageText
from .localization import gettext as _


class _SelfDestroying(wx.Dialog):
	"""A window shown once with ShowModal, which it destroys after it closes; its callers keep nothing of it."""

	def ShowModal(self) -> int:
		result = super().ShowModal()
		self.Destroy()
		return result


class TextDialog(_SelfDestroying):
	"""Text to read line by line, such as the keyboard shortcuts or a long message."""

	def __init__(self, parent: wx.Window, title: str, text: str) -> None:
		super().__init__(parent, title=title, style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
		sizer = wx.BoxSizer(wx.VERTICAL)
		box = wx.TextCtrl(
			self, value=text, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2, size=(600, 360)
		)
		sizer.Add(box, 1, wx.EXPAND | wx.ALL, 10)
		# Translators: The button that closes a window.
		sizer.Add(wx.Button(self, wx.ID_CANCEL, label=_("Close")), 0, wx.ALL | wx.ALIGN_RIGHT, 10)
		self.SetSizerAndFit(sizer)
		self.CentreOnScreen()
		box.SetFocus()
		box.SetInsertionPoint(0)


class ListDialog(_SelfDestroying):
	"""A list to choose one item from; Enter or the first button chooses it.

	:param actions: The buttons besides Close, as (label, callback with the chosen index). The first is Enter's.
		A callback that returns True keeps the window open, as after logging out one device of several.
	"""

	def __init__(
		self,
		parent: wx.Window,
		title: str,
		label: str,
		items: list[str],
		actions: list[tuple[str, Callable[[int], bool | None]]],
	) -> None:
		super().__init__(parent, title=title)
		self._actions = actions
		sizer = wx.BoxSizer(wx.VERTICAL)
		sizer.Add(wx.StaticText(self, label=label), 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
		self.list = wx.ListBox(self, choices=items, size=(560, 300))
		if items:
			self.list.SetSelection(0)
		self.list.Bind(wx.EVT_LISTBOX_DCLICK, lambda evt: self._act(0))
		self.list.Bind(wx.EVT_KEY_DOWN, self._onKey)
		sizer.Add(self.list, 1, wx.EXPAND | wx.ALL, 10)
		buttons = wx.BoxSizer(wx.HORIZONTAL)
		for index, (buttonLabel, _action) in enumerate(actions):
			button = wx.Button(self, label=buttonLabel)
			button.Bind(wx.EVT_BUTTON, lambda evt, index=index: self._act(index))
			button.Enable(bool(items))
			buttons.Add(button, 0, wx.RIGHT, 6)
		# Translators: The button that closes a window.
		buttons.Add(wx.Button(self, wx.ID_CANCEL, label=_("Close")))
		sizer.Add(buttons, 0, wx.ALL, 10)
		self.SetSizerAndFit(sizer)
		self.CentreOnScreen()
		self.list.SetFocus()

	def _onKey(self, evt: wx.KeyEvent) -> None:
		if evt.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) and self._actions:
			self._act(0)
			return
		evt.Skip()

	def _act(self, index: int) -> None:
		selection = self.list.GetSelection()
		if selection == wx.NOT_FOUND or not self._actions:
			return
		if not self._actions[index][1](selection):
			self.EndModal(wx.ID_OK)


class PollDialog(_SelfDestroying):
	"""A poll: its answers with the votes so far, to vote or take the vote back."""

	def __init__(self, parent: wx.Window, message: dict, onVote: Callable[[list[int]], None]) -> None:
		# Translators: The title of the window showing a poll.
		super().__init__(parent, title=_("Poll"))
		self._message = message
		self._onVote = onVote
		options = message.get("pollOptions") or []
		voted = any(o.get("chosen") for o in options)
		showResults = voted or bool(message.get("pollClosed")) or message.get("out")
		total = message.get("pollTotal", 0)
		sizer = wx.BoxSizer(wx.VERTICAL)
		heading = wx.StaticText(
			self, label=f"{message.get('pollQuestion', '')}\n{messageText.pollSummary(message)}"
		)
		heading.Wrap(520)
		sizer.Add(heading, 0, wx.ALL, 10)
		lines = [messageText.pollOptionLine(o, total, bool(showResults)) for o in options]
		multiple = bool(message.get("pollMultiple"))
		# Translators: The label of a poll's answers. Space checks one when several can be chosen.
		label = _("&Answers (Space checks):") if multiple else _("&Answers:")
		sizer.Add(wx.StaticText(self, label=label), 0, wx.LEFT | wx.RIGHT, 10)
		if multiple:
			self.answers = wx.CheckListBox(self, choices=lines, size=(520, 200))
			for index, option in enumerate(options):
				self.answers.Check(index, bool(option.get("chosen")))
		else:
			self.answers = wx.ListBox(self, choices=lines, size=(520, 200))
		if lines:
			self.answers.SetSelection(0)
		sizer.Add(self.answers, 1, wx.EXPAND | wx.ALL, 10)
		buttons = wx.BoxSizer(wx.HORIZONTAL)
		# Translators: The button that votes in a poll.
		voteButton = wx.Button(self, wx.ID_OK, label=_("&Vote"))
		voteButton.Bind(wx.EVT_BUTTON, lambda evt: self._vote())
		voteButton.Enable(not message.get("pollClosed") and not (voted and not multiple))
		buttons.Add(voteButton, 0, wx.RIGHT, 6)
		if voted and not message.get("pollQuiz") and not message.get("pollClosed"):
			# Translators: The button that takes back the user's vote in a poll.
			retract = wx.Button(self, label=_("&Retract vote"))
			retract.Bind(wx.EVT_BUTTON, lambda evt: self._finish([]))
			buttons.Add(retract, 0, wx.RIGHT, 6)
		# Translators: The button that closes a window.
		buttons.Add(wx.Button(self, wx.ID_CANCEL, label=_("Close")))
		sizer.Add(buttons, 0, wx.ALL, 10)
		self.SetSizerAndFit(sizer)
		self.CentreOnScreen()
		self.answers.SetFocus()

	def _vote(self) -> None:
		if isinstance(self.answers, wx.CheckListBox):
			chosen = list(self.answers.GetCheckedItems())
		else:
			selection = self.answers.GetSelection()
			chosen = [] if selection == wx.NOT_FOUND else [selection]
		if not chosen:
			# Translators: Said when the user votes without choosing an answer.
			ui.message(_("Choose an answer first"))
			return
		self._finish(chosen)

	def _finish(self, chosen: list[int]) -> None:
		self.EndModal(wx.ID_OK)
		self._onVote(chosen)


class ProfileDialog(wx.Dialog):
	"""The user's own name, bio and username, to change."""

	def __init__(self, parent: wx.Window, profile: dict) -> None:
		# Translators: The title of the window with the user's own profile.
		super().__init__(parent, title=_("Your profile"))
		sizer = wx.BoxSizer(wx.VERTICAL)
		self.boxes: dict[str, wx.TextCtrl] = {}
		for key, label, style in (
			# Translators: The label of the box with the user's first name.
			("firstName", _("&First name:"), 0),
			# Translators: The label of the box with the user's last name.
			("lastName", _("&Last name:"), 0),
			# Translators: The label of the box with the user's bio, a few words about them.
			("bio", _("&Bio (up to 70 characters):"), wx.TE_MULTILINE),
			# Translators: The label of the box with the user's username, without @.
			("username", _("&Username, without @ (people can find you by it):"), 0),
		):
			sizer.Add(wx.StaticText(self, label=label), 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)
			box = wx.TextCtrl(self, value=profile.get(key, ""), style=style, size=(420, 60 if style else -1))
			sizer.Add(box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)
			self.boxes[key] = box
		# Multiline: wx leaves a one-line read-only box out of Tab's order.
		phone = wx.TextCtrl(
			self, value=profile.get("phone", ""), style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_NO_VSCROLL
		)
		# Translators: The label of the user's phone number, which cannot be changed here.
		sizer.Add(wx.StaticText(self, label=_("&Phone number:")), 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)
		sizer.Add(phone, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)
		buttons = self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
		# Translators: The button that saves the user's profile.
		self.FindWindowById(wx.ID_OK).SetLabel(_("&Save"))
		# Translators: The button that closes a window without saving.
		self.FindWindowById(wx.ID_CANCEL).SetLabel(_("Cancel"))
		sizer.Add(buttons, 0, wx.ALL, 10)
		self.SetSizerAndFit(sizer)
		self.CentreOnScreen()
		self.boxes["firstName"].SetFocus()

	def values(self) -> dict:
		return {key: box.GetValue().strip().lstrip("@") for key, box in self.boxes.items()}


class PrivacyDialog(wx.Dialog):
	"""Who sees the user's last seen, phone number and more: everybody, contacts or nobody."""

	def __init__(self, parent: wx.Window, values: dict) -> None:
		# Translators: The title of the window with the privacy settings.
		super().__init__(parent, title=_("Privacy"))
		self._before = values
		sizer = wx.BoxSizer(wx.VERTICAL)
		note = wx.StaticText(
			self,
			label=_(
				# Translators: Explains what changing a privacy setting in the add-on does to exceptions.
				"If you chose exceptions for some people in another Telegram app, changing a setting here "
				"removes that setting's exceptions."
			),
		)
		note.Wrap(460)
		sizer.Add(note, 0, wx.ALL, 10)
		self.choices: dict[str, wx.Choice] = {}
		grid = wx.FlexGridSizer(cols=2, vgap=6, hgap=10)
		for key, name in messageText.privacyNames().items():
			label = wx.StaticText(self, label=f"{name}:")
			choice = wx.Choice(self, choices=messageText.privacyValueNames())
			choice.SetSelection(_valueIndex(values.get(key, "everybody")))
			grid.Add(label, 0, wx.ALIGN_CENTER_VERTICAL)
			grid.Add(choice)
			self.choices[key] = choice
		sizer.Add(grid, 0, wx.LEFT | wx.RIGHT, 10)
		buttons = self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
		# Translators: The button that saves the privacy settings.
		self.FindWindowById(wx.ID_OK).SetLabel(_("&Save"))
		# Translators: The button that closes a window without saving.
		self.FindWindowById(wx.ID_CANCEL).SetLabel(_("Cancel"))
		sizer.Add(buttons, 0, wx.ALL, 10)
		self.SetSizerAndFit(sizer)
		self.CentreOnScreen()
		next(iter(self.choices.values())).SetFocus()

	def changes(self) -> dict:
		from .telegram import PRIVACY_VALUES

		chosen = {key: PRIVACY_VALUES[choice.GetSelection()] for key, choice in self.choices.items()}
		return {key: value for key, value in chosen.items() if value != self._before.get(key)}


def _valueIndex(value: str) -> int:
	from .telegram import PRIVACY_VALUES

	return PRIVACY_VALUES.index(value) if value in PRIVACY_VALUES else 0


class ChatPickerDialog(wx.Dialog):
	"""Choose a chat, such as where to forward messages to; typing filters the list."""

	def __init__(self, parent: wx.Window, title: str, chats: list[dict], okLabel: str) -> None:
		super().__init__(parent, title=title)
		self._chats = chats
		self._shown: list[dict] = []
		sizer = wx.BoxSizer(wx.VERTICAL)
		# Translators: The label of the box that filters a list of chats by name.
		sizer.Add(wx.StaticText(self, label=_("&Search chats:")), 0, wx.LEFT | wx.TOP, 10)
		self.searchBox = wx.TextCtrl(self)
		self.searchBox.Bind(wx.EVT_TEXT, lambda evt: self._fill())
		sizer.Add(self.searchBox, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)
		# Translators: The label of a list of chats to choose from.
		sizer.Add(wx.StaticText(self, label=_("&Chats:")), 0, wx.LEFT | wx.TOP, 10)
		self.list = wx.ListBox(self, size=(520, 300))
		self.list.Bind(wx.EVT_LISTBOX_DCLICK, lambda evt: self._choose())
		self.list.Bind(wx.EVT_KEY_DOWN, self._onKey)
		sizer.Add(self.list, 1, wx.EXPAND | wx.ALL, 10)
		buttons = wx.BoxSizer(wx.HORIZONTAL)
		ok = wx.Button(self, wx.ID_OK, label=okLabel)
		ok.Bind(wx.EVT_BUTTON, lambda evt: self._choose())
		buttons.Add(ok, 0, wx.RIGHT, 6)
		# Translators: The button that closes a window without doing anything.
		buttons.Add(wx.Button(self, wx.ID_CANCEL, label=_("Cancel")))
		sizer.Add(buttons, 0, wx.ALL, 10)
		self.SetSizerAndFit(sizer)
		self.CentreOnScreen()
		self.chosen: dict | None = None
		self._fill()
		self.searchBox.SetFocus()

	def _fill(self) -> None:
		query = self.searchBox.GetValue()
		self._shown = [
			c for c in self._chats if c.get("canSend", True) and messageText.matchesSearch(c, query)
		]
		self.list.Set([c.get("title", "") for c in self._shown])
		if self._shown:
			self.list.SetSelection(0)

	def _onKey(self, evt: wx.KeyEvent) -> None:
		if evt.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
			self._choose()
			return
		evt.Skip()

	def _choose(self) -> None:
		index = self.list.GetSelection()
		if index == wx.NOT_FOUND:
			return
		self.chosen = self._shown[index]
		self.EndModal(wx.ID_OK)


class NewChatDialog(wx.Dialog):
	"""Find someone to write to: by name among the chats and Telegram's search, @username, phone number or a
	t.me link, including invite links to groups and channels."""

	SEARCH_DELAY_MS = 600

	def __init__(
		self,
		parent: wx.Window,
		chats: list[dict],
		search: Callable,
		resolve: Callable,
		loadContacts: Callable,
	) -> None:
		# Translators: The title of the window that starts a new chat.
		super().__init__(parent, title=_("New chat"))
		self._chats = chats
		self._contacts: list[dict] = []
		self._search = search
		self._resolve = resolve
		self._found: list[dict] = []
		self._timer: wx.CallLater | None = None
		self._generation = 0
		sizer = wx.BoxSizer(wx.VERTICAL)
		sizer.Add(
			wx.StaticText(
				self,
				label=_(
					# Translators: The label of the box that finds people, groups, channels and bots.
					"&Name, @username, phone number with country code, or t.me link (empty: your contacts):"
				),
			),
			0,
			wx.LEFT | wx.TOP | wx.RIGHT,
			10,
		)
		self.searchBox = wx.TextCtrl(self, style=wx.TE_PROCESS_ENTER)
		self.searchBox.Bind(wx.EVT_TEXT, lambda evt: self._schedule())
		self.searchBox.Bind(wx.EVT_TEXT_ENTER, lambda evt: self._choose())
		sizer.Add(self.searchBox, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)
		# Translators: The label of the list of what was found.
		sizer.Add(wx.StaticText(self, label=_("&Found:")), 0, wx.LEFT | wx.TOP, 10)
		self.list = wx.ListBox(self, size=(520, 260))
		self.list.Bind(wx.EVT_LISTBOX_DCLICK, lambda evt: self._choose())
		self.list.Bind(wx.EVT_KEY_DOWN, self._onKey)
		sizer.Add(self.list, 1, wx.EXPAND | wx.ALL, 10)
		buttons = wx.BoxSizer(wx.HORIZONTAL)
		# Translators: The button that opens the chat found.
		ok = wx.Button(self, wx.ID_OK, label=_("&Open chat"))
		ok.Bind(wx.EVT_BUTTON, lambda evt: self._choose())
		buttons.Add(ok, 0, wx.RIGHT, 6)
		# Translators: The button that closes a window without doing anything.
		buttons.Add(wx.Button(self, wx.ID_CANCEL, label=_("Cancel")))
		sizer.Add(buttons, 0, wx.ALL, 10)
		self.SetSizerAndFit(sizer)
		self.CentreOnScreen()
		self.chosen: dict | None = None
		self.searchBox.SetFocus()
		# Translators: Shown in the list of a new chat while the contacts load.
		self.list.Set([_("Loading contacts…")])
		loadContacts(self._gotContacts, lambda error: None)

	def _gotContacts(self, contacts: list[dict]) -> None:
		if not self:
			return
		self._contacts = [
			{"id": c["id"], "title": c["name"], "username": c["username"], "kind": "user", "contact": True}
			for c in contacts
		]
		if not self.searchBox.GetValue().strip():
			self._show(self._contacts)

	def _onKey(self, evt: wx.KeyEvent) -> None:
		if evt.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
			self._choose()
			return
		evt.Skip()

	def _schedule(self) -> None:
		if self._timer is not None:
			self._timer.Stop()
		self._timer = wx.CallLater(self.SEARCH_DELAY_MS, self._lookUp)

	def _isAddress(self, text: str) -> bool:
		return text.startswith(("@", "+", "http", "t.me", "www.t.me", "telegram.me")) or (
			text.replace(" ", "").isdigit() and len(text) >= 7
		)

	def _lookUp(self) -> None:
		self._timer = None
		text = self.searchBox.GetValue().strip()
		self._generation += 1
		generation = self._generation
		if not text:
			self._show(self._contacts)
			return
		local: list[dict] = []
		for chat in [*self._chats, *self._contacts]:
			if messageText.matchesSearch(chat, text) and chat["id"] not in {c["id"] for c in local}:
				local.append(chat)
		local = local[:30]
		self._show(local, searching=len(text) >= 2)
		if len(text) < 2:
			return
		results: dict[str, list[dict]] = {}
		username = messageText.looksLikeUsername(text)
		if username:
			pending = {"exact", "search"}
		elif self._isAddress(text):
			pending = {"exact"}
		else:
			pending = {"search"}
		notFound: list[str] = []

		def finish(part: str, found: list[dict]) -> None:
			if generation != self._generation or not self:
				return
			results[part] = found
			pending.discard(part)
			shown = list(results.get("exact", []))
			for item in [*local, *results.get("search", [])]:
				if item.get("invite") or item["id"] not in {s.get("id") for s in shown}:
					shown.append(item)
			self._show(shown, searching=bool(pending), note="" if shown or pending else " ".join(notFound))

		def exactFailed(error: object) -> None:
			code = getattr(error, "code", "")
			if code == "usernameInvalid":
				notFound.append(
					# Translators: Said in a new chat's list when nobody on Telegram has the username typed.
					_("Nobody on Telegram has the username @{name}.").format(name=text.lstrip("@"))
				)
			elif code:
				notFound.append(messageText.errorText(code, getattr(error, "detail", "")))
			finish("exact", [])

		if "exact" in pending:
			self._resolve(text, lambda chat: finish("exact", [chat]), exactFailed)
		if "search" in pending:
			self._search(
				text.lstrip("@"), lambda found: finish("search", found), lambda error: finish("search", [])
			)

	def _show(self, items: list[dict], searching: bool = False, note: str = "") -> None:
		self._found = items
		lines = []
		for item in items:
			parts = [item.get("title", "")]
			if item.get("username"):
				parts.append("@" + item["username"])
			kind = messageText.chatKindText(item)
			if kind:
				parts.append(kind)
			if item.get("invite"):
				# Translators: Said for a group or channel found by its invite link, which the user is not in yet.
				parts.append(_("invite link, {count} members").format(count=item.get("members") or 0))
			lines.append(", ".join(parts))
		if searching:
			# Translators: The last line of what was found while Telegram is still being searched.
			lines.append(_("Searching Telegram…"))
		# Translators: Shown in the list of what was found when nothing was found.
		self.list.Set(lines or [note or _("Nothing found")])
		if note and not lines:
			ui.message(note)
		if lines:
			self.list.SetSelection(0)

	def _choose(self) -> None:
		index = self.list.GetSelection()
		if index == wx.NOT_FOUND or index >= len(self._found):
			# On "Nothing found" Enter searches again; on "Searching Telegram…" it waits.
			if not self._found and self.searchBox.GetValue().strip() and self._timer is None:
				self._lookUp()
			return
		self.chosen = self._found[index]
		self.EndModal(wx.ID_OK)


# Choices in the account settings: the values Telegram's own apps offer.
MESSAGE_TTL_SECONDS = (0, 86400, 7 * 86400, 31 * 86400)
ACCOUNT_TTL_DAYS = (30, 90, 180, 365, 548, 730)
SESSION_TTL_DAYS = (7, 30, 90, 183, 365)


def _nearest(values: tuple[int, ...], value: int) -> int:
	return min(range(len(values)), key=lambda index: abs(values[index] - value))


class AccountSettingsDialog(wx.Dialog):
	"""Telegram's settings for the whole account: notifications, deleting old messages, the archive and more."""

	def __init__(self, parent: wx.Window, values: dict) -> None:
		# Translators: The title of the window with Telegram's settings for the whole account.
		super().__init__(parent, title=_("Account settings"))
		self._before = values
		sizer = wx.BoxSizer(wx.VERTICAL)
		note = wx.StaticText(
			self,
			label=_(
				# Translators: Explains the notification settings in the account settings.
				"Notifications are your Telegram account's, for your phone and Telegram's own apps. What NVDA "
				"reads out is in the add-on's settings."
			),
		)
		note.Wrap(460)
		sizer.Add(note, 0, wx.ALL, 10)
		self.notifyChecks: dict[str, tuple[wx.CheckBox, wx.CheckBox]] = {}
		kinds = {
			# Translators: Notifications for messages from people, in the account settings.
			"users": (_("Notify for &personal chats"), _("Show message text for personal chats")),
			# Translators: Notifications for messages in groups, in the account settings.
			"chats": (_("Notify for &groups"), _("Show message text for groups")),
			# Translators: Notifications for posts in channels, in the account settings.
			"channels": (_("Notify for c&hannels"), _("Show message text for channels")),
		}
		for kind, (notifyLabel, previewLabel) in kinds.items():
			notify = wx.CheckBox(self, label=notifyLabel)
			notify.SetValue(values["notify"][kind]["on"])
			preview = wx.CheckBox(self, label=previewLabel)
			preview.SetValue(values["notify"][kind]["preview"])
			sizer.Add(notify, 0, wx.LEFT | wx.RIGHT, 10)
			sizer.Add(preview, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
			self.notifyChecks[kind] = (notify, preview)
		grid = wx.FlexGridSizer(cols=2, vgap=6, hgap=10)

		def addChoice(label: str, choices: list[str], selection: int) -> wx.Choice:
			grid.Add(wx.StaticText(self, label=label), 0, wx.ALIGN_CENTER_VERTICAL)
			choice = wx.Choice(self, choices=choices)
			choice.SetSelection(selection)
			grid.Add(choice)
			return choice

		self.messageTtlChoice = addChoice(
			# Translators: The label of the choice of when messages in new chats delete themselves.
			_("&Auto-delete messages in new chats:"),
			[
				# Translators: A choice of auto-deleting messages: never.
				_("Off"),
				# Translators: A choice of auto-deleting messages.
				_("After 1 day"),
				# Translators: A choice of auto-deleting messages.
				_("After 1 week"),
				# Translators: A choice of auto-deleting messages.
				_("After 1 month"),
			],
			_nearest(MESSAGE_TTL_SECONDS, values["messageTtl"]),
		)
		months = [
			# Translators: A length of time in the account settings.
			_("1 month"),
			# Translators: A length of time in the account settings.
			_("3 months"),
			# Translators: A length of time in the account settings.
			_("6 months"),
			# Translators: A length of time in the account settings.
			_("1 year"),
			# Translators: A length of time in the account settings.
			_("18 months"),
			# Translators: A length of time in the account settings.
			_("2 years"),
		]
		self.accountTtlChoice = addChoice(
			# Translators: The label of the choice of when Telegram deletes the account if the user is away.
			_("&Delete my account if I am away for:"),
			months,
			_nearest(ACCOUNT_TTL_DAYS, values["accountTtl"]),
		)
		self.sessionTtlChoice = addChoice(
			# Translators: The label of the choice of when devices not used for a while are logged out.
			_("&Log out devices not used for:"),
			[
				# Translators: A length of time in the account settings.
				_("1 week"),
				months[0],
				months[1],
				months[2],
				months[3],
			],
			_nearest(SESSION_TTL_DAYS, values["sessionTtl"]),
		)
		sizer.Add(grid, 0, wx.ALL, 10)
		self.archiveCheck = wx.CheckBox(
			self,
			# Translators: A setting: new chats from people not in the contacts go to the archive, muted.
			label=_("A&rchive and mute new chats from people not in your contacts"),
		)
		self.archiveCheck.SetValue(values["archiveUnknown"])
		self.keepArchivedCheck = wx.CheckBox(
			self,
			# Translators: A setting: archived chats that are not muted stay archived when a new message comes.
			label=_("&Keep chats in the archive when new messages come"),
		)
		self.keepArchivedCheck.SetValue(values["keepArchivedUnmuted"])
		self.hideReadCheck = wx.CheckBox(
			self,
			# Translators: A setting: others don't see when the user read their messages, and the other way round.
			label=_("&Hide when I read messages (then you don't see others' read time either)"),
		)
		self.hideReadCheck.SetValue(values["hideReadTime"])
		# Translators: A setting: show media marked as sensitive without blurring it.
		self.sensitiveCheck = wx.CheckBox(self, label=_("Show &sensitive content"))
		self.sensitiveCheck.SetValue(values["sensitive"])
		self.sensitiveCheck.Show(values["sensitiveCanChange"])
		for check in (self.archiveCheck, self.keepArchivedCheck, self.hideReadCheck, self.sensitiveCheck):
			sizer.Add(check, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
		buttons = self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
		# Translators: The button that saves the account settings.
		self.FindWindowById(wx.ID_OK).SetLabel(_("&Save"))
		# Translators: The button that closes a window without saving.
		self.FindWindowById(wx.ID_CANCEL).SetLabel(_("Cancel"))
		sizer.Add(buttons, 0, wx.ALL, 10)
		self.SetSizerAndFit(sizer)
		self.CentreOnScreen()
		self.notifyChecks["users"][0].SetFocus()

	def values(self) -> dict:
		"""The settings as chosen, in the shape accountSettings gives them."""
		return {
			**self._before,
			"notify": {
				kind: {"on": notify.GetValue(), "preview": preview.GetValue()}
				for kind, (notify, preview) in self.notifyChecks.items()
			},
			"messageTtl": MESSAGE_TTL_SECONDS[self.messageTtlChoice.GetSelection()],
			"accountTtl": ACCOUNT_TTL_DAYS[self.accountTtlChoice.GetSelection()],
			"sessionTtl": SESSION_TTL_DAYS[self.sessionTtlChoice.GetSelection()],
			"archiveUnknown": self.archiveCheck.GetValue(),
			"keepArchivedUnmuted": self.keepArchivedCheck.GetValue(),
			"hideReadTime": self.hideReadCheck.GetValue(),
			"sensitive": self.sensitiveCheck.GetValue(),
		}
