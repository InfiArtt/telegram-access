# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""A chat's info, as Telegram's apps show it when a chat's name is clicked: tabs for its info, its people (or the
groups shared with a person), and what was sent in it: photos and videos, files, links, music, voice messages and
GIFs, each to open, save in Downloads, or go to in the chat. Ctrl+Tab moves between the tabs.
"""

import time
from typing import TYPE_CHECKING

import ui
import wx

from . import messageText
from .localization import gettext as _
from .telegram import SHARED_PAGE

if TYPE_CHECKING:
	from .chatWindow import ChatWindow


def sharedKinds() -> list[tuple[str, str]]:
	"""The tabs of what was sent in a chat, as (kind, name), in Telegram's apps' order."""
	return [
		# Translators: A tab of a chat's info: the photos and videos sent in it.
		("media", _("Photos and videos")),
		# Translators: A tab of a chat's info: the files sent in it.
		("files", _("Files")),
		# Translators: A tab of a chat's info: the links sent in it.
		("links", _("Links")),
		# Translators: A tab of a chat's info: the music sent in it.
		("music", _("Music")),
		# Translators: A tab of a chat's info: the voice and video messages sent in it.
		("voice", _("Voice messages")),
		# Translators: A tab of a chat's info: the GIFs sent in it.
		("gifs", _("GIFs")),
	]


def tabName(name: str, count: int | None) -> str:
	if count is None:
		return name
	# Translators: A tab of a chat's info with how many things it has, such as "Files (12)".
	return _("{name} ({count})").format(name=name, count=count)


class SharedPage(wx.Panel):
	"""One kind of what was sent: a list, newest first, with Open, Save and Go to message."""

	def __init__(self, parent: wx.Window, dialog: "ChatInfoDialog", kind: str, name: str) -> None:
		super().__init__(parent)
		self.dialog = dialog
		self.kind = kind
		self.messages: list[dict] = []
		self.loaded = False
		self.loading = False
		self.more = False
		sizer = wx.BoxSizer(wx.VERTICAL)
		# Translators: The label of a list in a chat's info, such as "Files, newest first:".
		sizer.Add(wx.StaticText(self, label=_("{name}, newest first:").format(name=name)), 0, wx.ALL, 4)
		self.list = wx.ListBox(self, style=wx.LB_SINGLE, size=(560, 280))
		self.list.Bind(wx.EVT_LISTBOX_DCLICK, lambda evt: self.open())
		self.list.Bind(wx.EVT_KEY_DOWN, self._onKey)
		sizer.Add(self.list, 1, wx.EXPAND | wx.ALL, 4)
		buttons = wx.BoxSizer(wx.HORIZONTAL)
		for label, action in (
			# Translators: A button in a chat's info: opens the chosen photo, file or link, or plays it.
			(_("&Open"), self.open),
			# Translators: A button in a chat's info: saves the chosen file in the Downloads folder.
			(_("Save in &Downloads"), self.save),
			# Translators: A button in a chat's info: goes to the chosen message in the chat.
			(_("&Go to message"), self.goTo),
		):
			button = wx.Button(self, label=label)
			button.Bind(wx.EVT_BUTTON, lambda evt, action=action: action())
			buttons.Add(button, 0, wx.RIGHT, 6)
		# Translators: A button in a chat's info: loads older photos, files or links.
		self.moreButton = wx.Button(self, label=_("Load &more"))
		self.moreButton.Bind(wx.EVT_BUTTON, lambda evt: self.load())
		self.moreButton.Hide()
		buttons.Add(self.moreButton)
		sizer.Add(buttons, 0, wx.ALL, 4)
		self.SetSizer(sizer)

	def load(self) -> None:
		if self.loading:
			return
		self.loading = True
		offset = self.messages[-1]["id"] if self.messages else 0
		if not self.messages:
			# Translators: Shown in a list of a chat's info while it loads.
			self.list.Set([_("Loading…")])

		def got(found: list[dict]) -> None:
			if not self:
				return
			self.loading = False
			self.loaded = True
			first = len(self.messages)
			self.messages += found
			self.more = len(found) >= SHARED_PAGE
			now = time.time()
			# Translators: Shown in a list of a chat's info when the chat has nothing of that kind.
			self.list.Set([messageText.messageLine(m, now) for m in self.messages] or [_("Nothing here")])
			if self.messages:
				self.list.SetSelection(min(first, len(self.messages) - 1))
			self.moreButton.Show(self.more)
			self.Layout()

		def failed(error) -> None:
			self.loading = False
			self.dialog.window._showError(error)

		self.dialog.window.session.sharedMedia(self.dialog.chat["id"], self.kind, offset, got, failed)

	def selected(self) -> dict | None:
		index = self.list.GetSelection()
		if index == wx.NOT_FOUND or index >= len(self.messages):
			return None
		return self.messages[index]

	def open(self) -> None:
		message = self.selected()
		if message is None:
			return
		window = self.dialog.window
		if self.kind == "links":
			links = messageText.linksIn(message.get("text", ""))
			if not links:
				# Translators: Said when the chosen message has no links.
				ui.message(_("This message has no links"))
			elif len(links) == 1:
				window._followLink(links[0])
			else:
				menu = wx.Menu()
				for link in links:
					item = menu.Append(wx.ID_ANY, link)
					self.Bind(wx.EVT_MENU, lambda evt, link=link: window._followLink(link), item)
				self.list.PopupMenu(menu)
				menu.Destroy()
		elif message.get("kind") == "voice":
			window.voice.play(message)
		elif message.get("hasFile"):
			window._openFile(message)

	def save(self) -> None:
		message = self.selected()
		if message is not None:
			self.dialog.window._download(message)

	def goTo(self) -> None:
		message = self.selected()
		if message is not None:
			self.dialog.goToMessage(message["id"])

	def _onKey(self, evt: wx.KeyEvent) -> None:
		key = evt.GetKeyCode()
		if key in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) and not evt.HasAnyModifiers():
			self.open()
			return
		if key == wx.WXK_END and self.more and self.list.GetSelection() == len(self.messages) - 1:
			# Already at the last one: End again loads older ones.
			self.load()
			return
		evt.Skip()


class PeoplePage(wx.Panel):
	"""A group's or channel's people, or the groups shared with a person: Enter opens the chat."""

	def __init__(self, parent: wx.Window, dialog: "ChatInfoDialog", label: str, common: bool) -> None:
		super().__init__(parent)
		self.dialog = dialog
		self.common = common
		self.items: list[dict] = []
		self.loaded = False
		sizer = wx.BoxSizer(wx.VERTICAL)
		sizer.Add(wx.StaticText(self, label=label), 0, wx.ALL, 4)
		self.list = wx.ListBox(self, style=wx.LB_SINGLE, size=(560, 280))
		self.list.Bind(wx.EVT_LISTBOX_DCLICK, lambda evt: self.open())
		self.list.Bind(wx.EVT_KEY_DOWN, self._onKey)
		sizer.Add(self.list, 1, wx.EXPAND | wx.ALL, 4)
		buttons = wx.BoxSizer(wx.HORIZONTAL)
		openButton = wx.Button(
			self,
			# Translators: A button in a chat's info: opens the chosen group, or a chat with the chosen person.
			label=_("&Open chat") if common else _("&Message"),
		)
		openButton.Bind(wx.EVT_BUTTON, lambda evt: self.open())
		buttons.Add(openButton, 0, wx.RIGHT, 6)
		chat = dialog.chat
		if not common and chat.get("admin"):
			# Translators: A button in a group's info: removes people or makes them admins.
			manageButton = wx.Button(self, label=_("Manage &people…"))
			manageButton.Bind(wx.EVT_BUTTON, lambda evt: dialog.window.groups.members(chat))
			buttons.Add(manageButton, 0, wx.RIGHT, 6)
		if not common and (chat.get("admin") or chat.get("kind") == "group"):
			# Translators: A button in a group's info: adds contacts to it.
			addButton = wx.Button(self, label=_("&Add people…"))
			addButton.Bind(wx.EVT_BUTTON, lambda evt: dialog.window.groups.addPeople(chat))
			buttons.Add(addButton)
		sizer.Add(buttons, 0, wx.ALL, 4)
		self.SetSizer(sizer)

	def load(self) -> None:
		self.loaded = True
		# Translators: Shown in a list of a chat's info while it loads.
		self.list.Set([_("Loading…")])
		session = self.dialog.window.session
		chat = self.dialog.chat

		def failed(error) -> None:
			if self:
				self.list.Set([messageText.errorText(error.code, error.detail)])

		if self.common:
			session.commonChats(chat["id"], self._gotChats, failed)
		else:
			session.memberList(chat["id"], self._gotPeople, failed)

	def _gotPeople(self, people: list[dict]) -> None:
		if not self:
			return
		from .groupAdmin import roleName

		self.items = people
		lines = []
		for person in people:
			parts = [person["name"]]
			if person.get("username"):
				parts.append(f"@{person['username']}")
			if role := roleName(person["role"]):
				parts.append(role)
			lines.append(", ".join(parts))
		self._show(lines)

	def _gotChats(self, chats: list[dict]) -> None:
		if not self:
			return
		self.items = chats
		self._show([f"{c['title']}, {messageText.chatKindText(c)}" for c in chats])

	def _show(self, lines: list[str]) -> None:
		# Translators: Shown in a list of a chat's info when it is empty.
		self.list.Set(lines or [_("Nothing here")])
		if lines:
			self.list.SetSelection(0)

	def open(self) -> None:
		index = self.list.GetSelection()
		if index == wx.NOT_FOUND or index >= len(self.items):
			return
		item = self.items[index]
		window = self.dialog.window
		self.dialog.EndModal(wx.ID_OK)
		if self.common:
			window._openFound(item)
		else:
			window.session.openChat(item["id"], window.openChat, window._showError)

	def _onKey(self, evt: wx.KeyEvent) -> None:
		if evt.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) and not evt.HasAnyModifiers():
			self.open()
			return
		evt.Skip()


class ChatInfoDialog(wx.Dialog):
	def __init__(self, window: "ChatWindow", chat: dict) -> None:
		# Translators: The title of a chat's info, with the chat's name.
		super().__init__(window, title=_("Info: {name}").format(name=chat.get("title", "")))
		self.window = window
		self.chat = chat
		sizer = wx.BoxSizer(wx.VERTICAL)
		self.tabs = wx.Notebook(self)
		infoPanel = wx.Panel(self.tabs)
		infoSizer = wx.BoxSizer(wx.VERTICAL)
		self.infoBox = wx.TextCtrl(infoPanel, style=wx.TE_MULTILINE | wx.TE_READONLY, size=(560, 280))
		infoSizer.Add(self.infoBox, 1, wx.EXPAND | wx.ALL, 4)
		infoPanel.SetSizer(infoSizer)
		# Translators: The first tab of a chat's info: its name, username, description and the like.
		self.tabs.AddPage(infoPanel, _("Info"))
		self.pages: list[wx.Panel] = [infoPanel]
		kind = chat.get("kind")
		if kind in ("group", "channel"):
			self._addPage(
				# Translators: The label of the list of a group's or channel's people.
				PeoplePage(self.tabs, self, _("&People, owner and admins first:"), common=False),
				# Translators: A tab of a group's or channel's info: its people.
				_("People"),
			)
		elif kind == "user":
			self._addPage(
				# Translators: The label of the list of groups the user shares with a person.
				PeoplePage(self.tabs, self, _("&Groups you are both in:"), common=True),
				# Translators: A tab of a person's info: the groups the user shares with them.
				_("Groups in common"),
			)
		self.shared: dict[str, int] = {}
		for sharedKind, name in sharedKinds():
			self.shared[sharedKind] = len(self.pages)
			self._addPage(SharedPage(self.tabs, self, sharedKind, name), name)
		sizer.Add(self.tabs, 1, wx.EXPAND | wx.ALL, 6)
		# Translators: Closes a chat's info.
		closeButton = wx.Button(self, wx.ID_CLOSE, label=_("Close"))
		closeButton.Bind(wx.EVT_BUTTON, lambda evt: self.EndModal(wx.ID_CLOSE))
		self.SetEscapeId(wx.ID_CLOSE)
		sizer.Add(closeButton, 0, wx.ALIGN_RIGHT | wx.ALL, 6)
		self.SetSizerAndFit(sizer)
		self.CentreOnParent()
		self.tabs.Bind(wx.EVT_NOTEBOOK_PAGE_CHANGED, self._onPage)
		self.Bind(wx.EVT_CHAR_HOOK, self._onKey)
		self._fillInfo()
		self._loadCounts()
		self.infoBox.SetFocus()

	def _addPage(self, page: wx.Panel, name: str) -> None:
		self.tabs.AddPage(page, name)
		self.pages.append(page)

	def _fillInfo(self) -> None:
		chat = self.chat
		header = [chat.get("title", ""), messageText.chatKindText(chat), messageText.presenceText(chat)]

		def got(lines: list[str]) -> None:
			if self:
				self.infoBox.SetValue("\n".join([p for p in header if p] + lines))
				self.infoBox.SetInsertionPoint(0)

		self.infoBox.SetValue("\n".join(p for p in header if p))
		self.window.session.chatInfo(chat["id"], got, lambda error: None)

	def _loadCounts(self) -> None:
		names = dict(sharedKinds())

		def got(counts: dict[str, int]) -> None:
			if not self:
				return
			for kind, index in self.shared.items():
				self.tabs.SetPageText(index, tabName(names[kind], counts.get(kind)))

		self.window.session.sharedCounts(self.chat["id"], got, lambda error: None)

	def _onPage(self, evt: wx.BookCtrlEvent) -> None:
		evt.Skip()
		page = self.pages[evt.GetSelection()] if 0 <= evt.GetSelection() < len(self.pages) else None
		if page is not None and hasattr(page, "loaded") and not page.loaded:
			page.load()

	def _onKey(self, evt: wx.KeyEvent) -> None:
		key, modifiers = evt.GetKeyCode(), evt.GetModifiers()
		if modifiers == wx.MOD_CONTROL and key == wx.WXK_TAB:
			self._moveTab(1)
			return
		if modifiers == wx.MOD_CONTROL | wx.MOD_SHIFT and key == wx.WXK_TAB:
			self._moveTab(-1)
			return
		evt.Skip()

	def _moveTab(self, step: int) -> None:
		"""Ctrl+Tab from anywhere in the window: the next tab, with focus on its list."""
		index = (self.tabs.GetSelection() + step) % self.tabs.GetPageCount()
		self.tabs.SetSelection(index)
		page = self.pages[index]
		if hasattr(page, "loaded") and not page.loaded:
			page.load()
		(getattr(page, "list", None) or self.infoBox).SetFocus()

	def goToMessage(self, messageId: int) -> None:
		window = self.window
		chat = self.chat
		self.EndModal(wx.ID_OK)
		if window.chat is None or window.chat["id"] != chat["id"] or window.thread is not None:
			window.openChat(chat)
		window._goToMessage(messageId)
