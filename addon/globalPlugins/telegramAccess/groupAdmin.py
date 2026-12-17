# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""Making and running groups and channels: Ctrl+Shift+N makes one; a group's or channel's menu lists its people
(to remove or make admins), adds people, gives its invite link, and changes its name and description.
"""

from typing import TYPE_CHECKING

import api
import ui
import wx

from . import messageText
from .dialogs import ListDialog
from .localization import gettext as _
from .questions import askYesNo

if TYPE_CHECKING:
	from .chatWindow import ChatWindow


class PeoplePickerDialog(wx.Dialog):
	"""Check people from a list, filtered by typing; Space checks or unchecks."""

	def __init__(
		self, parent: wx.Window, title: str, people: list[dict], okLabel: str, listLabel: str = ""
	) -> None:
		super().__init__(parent, title=title)
		self._people = people
		self._checked: set[int] = set()
		self._shown: list[dict] = []
		sizer = wx.BoxSizer(wx.VERTICAL)
		# Translators: The label of the box that filters a list of people by name.
		sizer.Add(wx.StaticText(self, label=_("&Search:")), 0, wx.LEFT | wx.TOP, 10)
		self.searchBox = wx.TextCtrl(self)
		self.searchBox.Bind(wx.EVT_TEXT, lambda evt: self._fill())
		sizer.Add(self.searchBox, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)
		# Translators: The label of a list of people to check, such as to add to a group.
		label = listLabel or _("&People (Space checks):")
		sizer.Add(wx.StaticText(self, label=label), 0, wx.LEFT | wx.TOP, 10)
		self.list = wx.CheckListBox(self, size=(520, 300))
		self.list.Bind(wx.EVT_CHECKLISTBOX, self._onCheck)
		sizer.Add(self.list, 1, wx.EXPAND | wx.ALL, 10)
		buttons = self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
		self.FindWindowById(wx.ID_OK).SetLabel(okLabel)
		# Translators: The button that closes a window without doing anything.
		self.FindWindowById(wx.ID_CANCEL).SetLabel(_("Cancel"))
		sizer.Add(buttons, 0, wx.ALL, 10)
		self.SetSizerAndFit(sizer)
		self.CentreOnScreen()
		self._fill()
		self.searchBox.SetFocus()

	def _fill(self) -> None:
		query = self.searchBox.GetValue()
		self._shown = [p for p in self._people if messageText.matchesSearch({"title": p["name"], **p}, query)]
		self.list.Set([p["name"] for p in self._shown])
		for index, person in enumerate(self._shown):
			self.list.Check(index, person["id"] in self._checked)
		if self._shown:
			self.list.SetSelection(0)

	def _onCheck(self, evt: wx.CommandEvent) -> None:
		person = self._shown[evt.GetInt()]
		if self.list.IsChecked(evt.GetInt()):
			self._checked.add(person["id"])
		else:
			self._checked.discard(person["id"])

	@property
	def chosen(self) -> list[int]:
		return [p["id"] for p in self._people if p["id"] in self._checked]


class NewGroupDialog(wx.Dialog):
	"""Ctrl+Shift+N: the kind (group or channel), name and description of a new chat."""

	def __init__(self, parent: wx.Window) -> None:
		# Translators: The title of the window that makes a new group or channel.
		super().__init__(parent, title=_("New group or channel"))
		sizer = wx.BoxSizer(wx.VERTICAL)
		# Translators: The label of the choice between a new group and a new channel.
		sizer.Add(wx.StaticText(self, label=_("&Make a:")), 0, wx.LEFT | wx.TOP, 10)
		self.kindChoice = wx.Choice(
			self,
			choices=[
				# Translators: A choice when making a new chat: a group, where everyone writes.
				_("Group: everyone in it can write"),
				# Translators: A choice when making a new chat: a channel, where only admins post.
				_("Channel: only you and admins post"),
			],
		)
		self.kindChoice.SetSelection(0)
		sizer.Add(self.kindChoice, 0, wx.ALL, 10)
		# Translators: The label of the box with a new group's or channel's name.
		sizer.Add(wx.StaticText(self, label=_("&Name:")), 0, wx.LEFT, 10)
		self.nameBox = wx.TextCtrl(self, size=(420, -1))
		sizer.Add(self.nameBox, 0, wx.ALL, 10)
		# Translators: The label of the box with a new group's or channel's description.
		sizer.Add(wx.StaticText(self, label=_("&Description (optional):")), 0, wx.LEFT, 10)
		self.aboutBox = wx.TextCtrl(self, style=wx.TE_MULTILINE, size=(420, 70))
		sizer.Add(self.aboutBox, 0, wx.ALL, 10)
		buttons = self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
		# Translators: The button that goes on to choose people for a new group or channel.
		self.FindWindowById(wx.ID_OK).SetLabel(_("&Next: add people"))
		# Translators: The button that closes a window without doing anything.
		self.FindWindowById(wx.ID_CANCEL).SetLabel(_("Cancel"))
		sizer.Add(buttons, 0, wx.ALL, 10)
		self.SetSizerAndFit(sizer)
		self.CentreOnScreen()
		self.kindChoice.SetFocus()

	@property
	def kind(self) -> str:
		return "group" if self.kindChoice.GetSelection() == 0 else "channel"


def _editInfo(parent: wx.Window, title: str, about: str) -> tuple[str, str] | None:
	dialog = wx.Dialog(
		parent,
		# Translators: The title of the window that changes a group's or channel's name and description.
		title=_("Name and description"),
	)
	sizer = wx.BoxSizer(wx.VERTICAL)
	# Translators: The label of the box with a group's or channel's name.
	sizer.Add(wx.StaticText(dialog, label=_("&Name:")), 0, wx.LEFT | wx.TOP, 10)
	nameBox = wx.TextCtrl(dialog, value=title, size=(420, -1))
	sizer.Add(nameBox, 0, wx.ALL, 10)
	# Translators: The label of the box with a group's or channel's description.
	sizer.Add(wx.StaticText(dialog, label=_("&Description:")), 0, wx.LEFT, 10)
	aboutBox = wx.TextCtrl(dialog, value=about, style=wx.TE_MULTILINE, size=(420, 90))
	sizer.Add(aboutBox, 0, wx.ALL, 10)
	buttons = dialog.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
	# Translators: The button that saves a group's or channel's name and description.
	dialog.FindWindowById(wx.ID_OK).SetLabel(_("&Save"))
	# Translators: The button that closes a window without doing anything.
	dialog.FindWindowById(wx.ID_CANCEL).SetLabel(_("Cancel"))
	sizer.Add(buttons, 0, wx.ALL, 10)
	dialog.SetSizerAndFit(sizer)
	dialog.CentreOnScreen()
	nameBox.SetFocus()
	try:
		if dialog.ShowModal() != wx.ID_OK or not nameBox.GetValue().strip():
			return None
		return nameBox.GetValue().strip(), aboutBox.GetValue().strip()
	finally:
		dialog.Destroy()


def roleName(role: str) -> str:
	return {
		# Translators: Someone's role in a group or channel: the one who made it.
		"creator": _("owner"),
		# Translators: Someone's role in a group or channel.
		"admin": _("admin"),
		"member": "",
	}[role]


class GroupAdmin:
	def __init__(self, window: "ChatWindow") -> None:
		self.window = window

	@property
	def session(self):
		return self.window.session

	def _pickPeople(self, title: str, okLabel: str, then) -> None:
		window = self.window

		def got(contacts: list[dict]) -> None:
			dialog = PeoplePickerDialog(window, title, contacts, okLabel)
			try:
				if dialog.ShowModal() == wx.ID_OK:
					then(dialog.chosen)
			finally:
				dialog.Destroy()

		self.session.contacts(got, window._showError)

	def newGroup(self) -> None:
		"""Ctrl+Shift+N."""
		window = self.window
		dialog = NewGroupDialog(window)
		try:
			if dialog.ShowModal() != wx.ID_OK or not dialog.nameBox.GetValue().strip():
				return
			kind, name, about = (
				dialog.kind,
				dialog.nameBox.GetValue().strip(),
				dialog.aboutBox.GetValue().strip(),
			)
		finally:
			dialog.Destroy()

		def create(userIds: list[int]) -> None:
			def made(chat: dict) -> None:
				window.store.add(chat)
				window.refreshChats()
				# Translators: Said after a new group or channel was made.
				ui.message(_("{name} made").format(name=chat["title"]))
				window.openChat(chat)

			# Translators: Said while a new group or channel is being made.
			ui.message(_("Making…"))
			self.session.createChat(kind, name, about, userIds, made, window._showError)

		self._pickPeople(
			# Translators: The title of the list of contacts to add to a new group or channel.
			_("Add people to {name}").format(name=name),
			# Translators: The button that makes the new group or channel with the people checked.
			_("&Make it"),
			create,
		)

	def members(self, chat: dict) -> None:
		window = self.window

		def got(people: list[dict]) -> None:
			isAdmin = chat.get("admin")

			def line(person: dict) -> str:
				parts = [person["name"]]
				if person["username"]:
					parts.append(f"@{person['username']}")
				if role := roleName(person["role"]):
					parts.append(role)
				return ", ".join(parts)

			def message(index: int) -> bool:
				person = people[index]

				def opened(found: dict) -> None:
					window.openChat(found)

				self.session.openChat(person["id"], opened, window._showError)
				return False

			def remove(index: int) -> bool:
				person = people[index]
				if person["self"] or person["role"] == "creator":
					return True
				if not askYesNo(
					window,
					# Translators: Asked before removing someone from a group or channel.
					_("Remove {name} from {chat}?").format(name=person["name"], chat=chat["title"]),
					# Translators: The title of the question before removing someone from a group.
					_("Remove"),
				):
					return True
				# Translators: Said after someone was removed from a group or channel.
				said = _("{name} removed").format(name=person["name"])
				self.session.removeMember(
					chat["id"], person["id"], lambda result: ui.message(said), window._showError
				)
				return False

			def toggleAdmin(index: int) -> bool:
				person = people[index]
				if person["self"] or person["role"] == "creator":
					return True
				makeAdmin = person["role"] != "admin"

				def done(result: object) -> None:
					ui.message(
						# Translators: Said after someone was made an admin of a group or channel.
						_("{name} is now an admin").format(name=person["name"])
						if makeAdmin
						# Translators: Said after someone stopped being an admin.
						else _("{name} is no longer an admin").format(name=person["name"])
					)

				self.session.setAdmin(chat["id"], person["id"], makeAdmin, done, window._showError)
				return False

			# Translators: A button in the list of a group's people: opens a chat with the person.
			actions = [(_("&Message"), message)]
			if isAdmin:
				actions += [
					# Translators: A button in the list of a group's people: makes them an admin, or stops it.
					(_("Make or stop being &admin"), toggleAdmin),
					# Translators: A button in the list of a group's people: removes them from the group.
					(_("&Remove"), remove),
				]
			ListDialog(
				window,
				# Translators: The title of the list of a group's or channel's people, with how many.
				_("{count} people in {chat}").format(count=len(people), chat=chat["title"]),
				# Translators: The label of the list of a group's or channel's people.
				_("&People, owner and admins first:"),
				[line(p) for p in people],
				actions,
			).ShowModal()

		# Translators: Said while a group's people load.
		ui.message(_("Loading…"))
		self.session.memberList(chat["id"], got, window._showError)

	def addPeople(self, chat: dict) -> None:
		window = self.window

		def add(userIds: list[int]) -> None:
			if not userIds:
				return

			def done(result: object) -> None:
				# Translators: Said after people were added to a group or channel, with how many.
				ui.message(_("{count} added").format(count=len(userIds)))

			self.session.addMembers(chat["id"], userIds, done, window._showError)

		self._pickPeople(
			# Translators: The title of the list of contacts to add to a group or channel.
			_("Add people to {name}").format(name=chat["title"]),
			# Translators: The button that adds the people checked to the group or channel.
			_("&Add"),
			add,
		)

	def inviteLink(self, chat: dict) -> None:
		window = self.window

		def got(link: str) -> None:
			def copy(index: int) -> bool:
				api.copyToClip(link)
				# Translators: Said after the invite link was copied.
				ui.message(_("Copied"))
				return False

			def renew(index: int) -> bool:
				if askYesNo(
					window,
					# Translators: Asked before making a new invite link, which stops the old one.
					_("Make a new link? The old one will stop working."),
					# Translators: The title of the question before making a new invite link.
					_("New invite link"),
				):
					self.session.inviteLink(chat["id"], True, got, window._showError)
					return False
				return True

			ListDialog(
				window,
				# Translators: The title of the window with a group's or channel's invite link.
				_("Invite link"),
				# Translators: The label of the invite link.
				_("&Link:"),
				[link],
				[
					# Translators: A button that copies the invite link.
					(_("&Copy"), copy),
					# Translators: A button that makes a new invite link and stops the old one.
					(_("&New link"), renew),
				],
			).ShowModal()

		self.session.inviteLink(chat["id"], False, got, window._showError)

	def editInfo(self, chat: dict) -> None:
		window = self.window

		def got(about: str) -> None:
			edited = _editInfo(window, chat["title"], about)
			if edited is None:
				return
			title, newAbout = edited

			def done(result: object) -> None:
				chat["title"] = title
				window.refreshChats()
				# Translators: Said after a group's or channel's name and description were saved.
				ui.message(_("Saved"))

			self.session.editChatInfo(
				chat["id"], title, newAbout, (chat["title"], about), done, window._showError
			)

		self.session.chatAbout(chat["id"], got, window._showError)
