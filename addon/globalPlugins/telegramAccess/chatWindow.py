# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""The add-on's Telegram window, laid out as WhatsApp Access's: the sections and chat list on the left, the open
chat on the right, with the same keys. Groups with topics show their topics first; a channel's post opens its
comments."""

import os
import time
import webbrowser
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

import api
import ui
import wx
from logHandler import log

from . import (
	companion,
	dataFolder,
	fileSafety,
	gestureKeys,
	messageText,
	shortcuts,
	sounds,
	transfers,
	updateCheck,
	volumes,
)
from .chatExtras import ChatExtras
from .composeSuggestions import ComposeSuggestions
from .dialogs import (
	AccountSettingsDialog,
	ChatPickerDialog,
	ListDialog,
	NewChatDialog,
	PollDialog,
	PrivacyDialog,
	ProfileDialog,
	TextDialog,
)
from .groupAdmin import GroupAdmin, PeoplePickerDialog
from .localization import gettext as _
from .media import Media
from .questions import askThreeWay, askYesNo
from .stories import StoriesSection
from .telegram import GENERAL_TOPIC, TelegramError
from .translation import Translation
from .voiceMessages import VoiceMessages

if TYPE_CHECKING:
	from . import GlobalPlugin

# Progress comes from Telethon's thread; NVDA speaks from its main one.
transfers.current.say = lambda text: wx.CallAfter(ui.message, text)

# The least width of the sections beside an open chat, and of the open chat, in pixels.
SIDE_MIN_WIDTH = 300
CONVERSATION_MIN_WIDTH = 450
# Telling the others "typing…" again after this many seconds of writing.
TYPING_REPEAT_SECONDS = 5
# How long someone counts as typing after Telegram last said so, as Telegram's own apps.
TYPING_SHOWN_SECONDS = 6
REACTIONS = ("👍", "❤️", "😂", "😮", "😢", "🙏", "👎", "🔥", "🎉", "👏")
# Formatting in the message box: the key, and Telegram Desktop's mark. Ctrl+B, Ctrl+I and Ctrl+Shift+X as in
# WhatsApp Access; Ctrl+Shift+M and Ctrl+Shift+P as in Telegram Desktop.
FORMAT_KEYS = {
	(wx.MOD_CONTROL, ord("B")): ("**", "bold"),
	(wx.MOD_CONTROL, ord("I")): ("__", "italic"),
	(wx.MOD_CONTROL | wx.MOD_SHIFT, ord("X")): ("~~", "strikethrough"),
	(wx.MOD_CONTROL | wx.MOD_SHIFT, ord("M")): ("`", "monospace"),
	(wx.MOD_CONTROL | wx.MOD_SHIFT, ord("P")): ("||", "spoiler"),
}
# The sections, in the order Ctrl+1 to Ctrl+4 open them, as WhatsApp Access has Status second.
SECTIONS = ("chats", "stories", "archived", "settings")
ARCHIVED = SECTIONS.index("archived")
STORIES = SECTIONS.index("stories")


def sectionNames() -> list[str]:
	return [
		# Translators: A section of the Telegram window: the chat list.
		_("Chats"),
		# Translators: A section of the Telegram window: stories of contacts and channels.
		_("Stories"),
		# Translators: A section of the Telegram window: archived chats.
		_("Archived"),
		# Translators: A section of the Telegram window: settings.
		_("Settings"),
	]


def _selectedId(listBox: wx.ListBox, items: list[dict]) -> Any:
	index = listBox.GetSelection()
	if index == wx.NOT_FOUND or index >= len(items):
		return None
	return items[index].get("id")


def _fillList(
	listBox: wx.ListBox, lines: list[str], items: list[dict] | None = None, selectedId: Any = None
) -> None:
	"""Put lines in a list, changing nothing when nothing changed, and keeping the selection on the same item.

	Items move as messages arrive: Enter, Delete or the menu must act on the item the user last heard, never on
	one that moved into its place.
	"""
	if listBox.GetItems() == lines:
		return
	selection = listBox.GetSelection()
	listBox.Set(lines)
	if not lines:
		return
	if items is not None and selectedId is not None:
		index = next((i for i, item in enumerate(items) if item.get("id") == selectedId), -1)
		if index >= 0:
			listBox.SetSelection(index)
			return
	listBox.SetSelection(min(max(selection, 0), len(lines) - 1))


class ChatWindow(wx.Dialog):
	"""The chat list and one conversation. Escape goes back a step at a time, then closes the window."""

	def __init__(self, parent: wx.Window, plugin: "GlobalPlugin") -> None:
		# Translators: The title of the add-on's window.
		super().__init__(parent, title=_("Telegram"), style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
		self.plugin = plugin
		self.session = plugin.session
		self.store = plugin.store
		self.chat: dict | None = None
		self.thread: dict | None = None
		"""The topic or comments open in the chat: {"kind": "topic" or "comments", "id", "title"}, or None."""
		self.view = "messages"
		"""What the messages list shows: "messages", or "topics" for a group with topics."""
		self._messages: list[dict] = []
		self._topics: list[dict] = []
		self._shownChats: list[dict] = []
		self._shownArchived: list[dict] = []
		self._replyTo: dict | None = None
		self._editing: dict | None = None
		self._loadingEarlier = False
		self._noMoreEarlier = False
		self._loadGeneration = 0
		self._lastTyping = 0.0
		self._typing: dict[str, float] = {}
		self._callTimer: wx.CallLater | None = None
		self._picked: set[tuple[int, int]] = set()
		"""Messages selected with Space, by (chat id, message id), to forward or delete together."""
		self._typingTimer: wx.CallLater | None = None
		self._refreshTimer: wx.CallLater | None = None
		self._topicsTimer: wx.CallLater | None = None
		self._sending = False
		self._firstUnreadIndex = -1
		self._commentsFrom: tuple[dict, int] | None = None
		"""The channel and post whose comments are open, to go back to them with Escape."""
		self.voice = VoiceMessages(self)
		self._folders: list[dict] = []
		"""The user's Telegram folders, offered after the filters."""
		self.suggestions = ComposeSuggestions(self)
		self.translation = Translation(self)
		self.extras = ChatExtras(self)
		self.groups = GroupAdmin(self)
		self.media = Media(self)

		main = wx.BoxSizer(wx.VERTICAL)
		# During a call, as in WhatsApp Access: who it is with, and buttons back to it and for the microphone.
		self.callPanel = wx.Panel(self)
		callSizer = wx.BoxSizer(wx.HORIZONTAL)
		self.callText = wx.StaticText(self.callPanel, label="")
		callSizer.Add(self.callText, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
		self.returnToCallButton = wx.Button(self.callPanel, label="")
		self.returnToCallButton.Bind(wx.EVT_BUTTON, lambda evt: self.plugin.calls.answerOrShow())
		callSizer.Add(self.returnToCallButton, 0, wx.RIGHT, 6)
		self.callMuteButton = wx.Button(self.callPanel, label="")
		self.callMuteButton.Bind(wx.EVT_BUTTON, lambda evt: self.plugin.calls.toggleMute())
		callSizer.Add(self.callMuteButton)
		self.callPanel.SetSizer(callSizer)
		self.callPanel.Hide()
		main.Add(self.callPanel, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 6)
		self.tabs = wx.Simplebook(self)
		self.chatsPanel = wx.Panel(self.tabs)
		self.storiesPanel = wx.Panel(self.tabs)
		self.archivedPanel = wx.Panel(self.tabs)
		self.settingsPanel = wx.Panel(self.tabs)
		self.stories = StoriesSection(self, self.storiesPanel)
		self._buildChatsPanel(self.chatsPanel)
		self._buildArchivedPanel(self.archivedPanel)
		self._buildSettingsPanel(self.settingsPanel)
		for page, label in zip(
			(self.chatsPanel, self.storiesPanel, self.archivedPanel, self.settingsPanel),
			sectionNames(),
			strict=True,
		):
			self.tabs.AddPage(page, label)
		self.conversationPanel = wx.Panel(self)
		self._buildConversationPanel(self.conversationPanel)
		# Made after the sections, so Tab from a section's last control reaches it.
		self.sectionsPanel = wx.Panel(self)
		sectionsSizer = wx.BoxSizer(wx.VERTICAL)
		# Translators: The label of the list that moves between Chats, Archived and Settings.
		sectionsSizer.Add(wx.StaticText(self.sectionsPanel, label=_("Sections (Enter opens):")))
		self.sectionList = wx.ListBox(self.sectionsPanel, choices=sectionNames(), style=wx.LB_SINGLE)
		self.sectionList.SetSelection(0)
		self.sectionList.Bind(
			wx.EVT_LISTBOX_DCLICK, lambda evt: self.showTab(self.sectionList.GetSelection())
		)
		sectionsSizer.Add(self.sectionList, 0, wx.EXPAND)
		self.sectionsPanel.SetSizer(sectionsSizer)
		for part in (self.tabs, self.sectionsPanel):
			part.SetMinSize(wx.Size(SIDE_MIN_WIDTH, -1))
		self.conversationPanel.SetMinSize(wx.Size(CONVERSATION_MIN_WIDTH, -1))
		side = wx.BoxSizer(wx.VERTICAL)
		side.Add(self.tabs, 1, wx.EXPAND | wx.ALL, 6)
		side.Add(self.sectionsPanel, 0, wx.EXPAND | wx.ALL, 6)
		body = wx.BoxSizer(wx.HORIZONTAL)
		body.Add(side, 2, wx.EXPAND)
		body.Add(self.conversationPanel, 3, wx.EXPAND | wx.ALL, 6)
		main.Add(body, 1, wx.EXPAND)
		# As in WhatsApp Access, Tab goes through the open chat, then on to the chat list.
		self.conversationPanel.MoveBeforeInTabOrder(self.tabs)
		self.conversationPanel.Hide()
		self.SetSizer(main)
		self.SetSize(wx.Size(1000, 650))
		self.CentreOnScreen()
		self.Bind(wx.EVT_CHAR_HOOK, self._onCharHook)
		self.Bind(wx.EVT_CLOSE, self._onClose)
		self.Bind(wx.EVT_ACTIVATE, self._onActivate)
		self.refreshChats()
		self.loadFolders()

	# Building -------------------------------------------------------------------------------------------

	def _buildChatsPanel(self, panel: wx.Panel) -> None:
		sizer = wx.BoxSizer(wx.VERTICAL)
		# Translators: The label of the box that filters the chat list by name.
		sizer.Add(wx.StaticText(panel, label=_("&Search chats:")))
		self.searchBox = wx.TextCtrl(panel)
		self.searchBox.Bind(wx.EVT_TEXT, lambda evt: self.refreshChats())
		sizer.Add(self.searchBox, 0, wx.EXPAND | wx.BOTTOM, 6)
		# Translators: The label of the choice of which chats to list.
		sizer.Add(wx.StaticText(panel, label=_("&Filter (Alt+Shift+1 to Alt+Shift+6):")))
		self.filterChoice = wx.Choice(panel, choices=messageText.filterNames())
		self.filterChoice.SetSelection(0)
		self.filterChoice.Bind(wx.EVT_CHOICE, lambda evt: self.refreshChats())
		sizer.Add(self.filterChoice, 0, wx.BOTTOM, 6)
		# Translators: The label of the list of chats.
		sizer.Add(wx.StaticText(panel, label=_("&Chats:")))
		self.chatList = wx.ListBox(panel, style=wx.LB_SINGLE)
		self.chatList.Bind(wx.EVT_LISTBOX_DCLICK, lambda evt: self._openSelectedChat())
		self.chatList.Bind(wx.EVT_CONTEXT_MENU, lambda evt: self._chatMenu())
		sizer.Add(self.chatList, 1, wx.EXPAND | wx.BOTTOM, 6)
		# The list first, then the search and filter: Tab from an open chat's last button reaches the chats.
		self.chatList.MoveBeforeInTabOrder(self.searchBox)
		buttons = wx.BoxSizer(wx.HORIZONTAL)
		# Translators: A button under the chat list: finds someone to write to (Ctrl+N).
		newButton = wx.Button(panel, label=_("&New chat (Ctrl+N)"))
		newButton.Bind(wx.EVT_BUTTON, lambda evt: self._newChat())
		buttons.Add(newButton, 0, wx.RIGHT, 6)
		# Translators: A button that closes the add-on's window. Telegram stays connected.
		closeButton = wx.Button(panel, wx.ID_CLOSE, label=_("Close"))
		closeButton.Bind(wx.EVT_BUTTON, lambda evt: self.Close())
		buttons.Add(closeButton)
		sizer.Add(buttons)
		panel.SetSizer(sizer)

	def _buildArchivedPanel(self, panel: wx.Panel) -> None:
		sizer = wx.BoxSizer(wx.VERTICAL)
		# Translators: The label of the list of archived chats.
		sizer.Add(wx.StaticText(panel, label=_("&Archived chats:")))
		self.archivedList = wx.ListBox(panel, style=wx.LB_SINGLE)
		self.archivedList.Bind(wx.EVT_LISTBOX_DCLICK, lambda evt: self._openSelectedChat())
		self.archivedList.Bind(wx.EVT_CONTEXT_MENU, lambda evt: self._chatMenu())
		sizer.Add(self.archivedList, 1, wx.EXPAND)
		panel.SetSizer(sizer)

	def _buildSettingsPanel(self, panel: wx.Panel) -> None:
		sizer = wx.BoxSizer(wx.VERTICAL)
		# Translators: The label of the list of Telegram settings.
		sizer.Add(wx.StaticText(panel, label=_("Se&ttings:")))
		self._settingsItems = [
			# Translators: An item in the Settings section: the user's name, bio and username.
			(_("Your profile: name, bio and username"), self._editProfile),
			# Translators: An item in the Settings section.
			(_("Privacy: last seen, phone number, calls, groups and more"), self._editPrivacy),
			(
				# Translators: An item in the Settings section: Telegram's settings for the whole account.
				_("Account: notifications, auto-delete, archive, read time and more"),
				self._editAccountSettings,
			),
			# Translators: An item in the Settings section: the calls the user made and got.
			(_("Calls"), lambda: self._callHistory()),
			# Translators: An item in the Settings section: the user's contacts.
			(_("Contacts"), lambda: self.media.contactsList()),
			# Translators: An item in the Settings section: saves a phone number as a contact.
			(_("Add a contact"), lambda: self.media.addContact()),
			# Translators: An item in the Settings section: switch between Telegram accounts, or add one.
			(_("Accounts: switch or add one (Ctrl+Shift+A)"), self._accounts),
			# Translators: An item in the Settings section: looks for a new version of the add-on.
			(_("Check for updates"), lambda: updateCheck.check(True)),
			# Translators: An item in the Settings section: where the account is logged in.
			(_("Devices: where you are logged in"), self._showDevices),
			# Translators: An item in the Settings section.
			(_("Blocked people and bots"), self._showBlocked),
			# Translators: An item in the Settings section: the add-on's own settings in NVDA.
			(_("Add-on settings: notifications, sounds and volumes"), self.plugin.openAddonSettings),
			# Translators: An item in the Settings section that opens the list of keyboard shortcuts.
			(_("Keyboard shortcuts"), self._showShortcuts),
			# Translators: An item in the Settings section: logs out of Telegram on this computer.
			(_("Log out of Telegram here"), self._logOut),
		]
		self.settingsList = wx.ListBox(panel, choices=[label for label, action in self._settingsItems])
		self.settingsList.SetSelection(0)
		self.settingsList.Bind(wx.EVT_LISTBOX_DCLICK, lambda evt: self._openSetting())
		sizer.Add(self.settingsList, 1, wx.EXPAND)
		panel.SetSizer(sizer)

	def _buildConversationPanel(self, panel: wx.Panel) -> None:
		sizer = wx.BoxSizer(wx.VERTICAL)
		header = wx.BoxSizer(wx.HORIZONTAL)
		# The chat's name and what Telegram shows under it (online, last seen, typing). It opens the chat's info.
		self.chatButton = wx.Button(panel, label="")
		self.chatButton.Bind(wx.EVT_BUTTON, lambda evt: self._showChatInfo())
		header.Add(self.chatButton, 1, wx.RIGHT, 6)
		# Shown only in chats with a person: Telegram has no calls to bots, groups or Saved Messages here.
		# Translators: A button beside a person's name in a chat: calls them (Ctrl+Shift+C).
		self.callButton = wx.Button(panel, label=_("Voice call (Ctrl+Shift+C)"))
		self.callButton.Bind(wx.EVT_BUTTON, lambda evt: self.chat and self.plugin.calls.startCall(self.chat))
		self.callButton.Hide()
		header.Add(self.callButton, 0, wx.RIGHT, 6)
		# Translators: A button beside the chat's name: opens the chat's menu.
		self.moreButton = wx.Button(panel, label=_("More options"))
		self.moreButton.Bind(wx.EVT_BUTTON, lambda evt: self._chatMenu(self.chat))
		header.Add(self.moreButton, 0)
		sizer.Add(header, 0, wx.EXPAND | wx.BOTTOM, 6)
		# Translators: The label of the list of messages in a conversation.
		self.messagesLabel = wx.StaticText(panel, label=_("&Messages:"))
		sizer.Add(self.messagesLabel)
		self.messageList = wx.ListBox(panel, style=wx.LB_SINGLE)
		self.messageList.Bind(wx.EVT_CONTEXT_MENU, lambda evt: self._messageMenu())
		self.messageList.Bind(wx.EVT_LISTBOX_DCLICK, lambda evt: self._activateMessage())
		self.messageList.Bind(wx.EVT_KEY_DOWN, self._onMessageListKey)
		sizer.Add(self.messageList, 1, wx.EXPAND | wx.BOTTOM, 6)
		self.replyingText = wx.StaticText(panel, label="")
		sizer.Add(self.replyingText, 0, wx.BOTTOM, 3)
		# Translators: The label of the box where the user writes a message. Enter sends it.
		self.composeLabel = wx.StaticText(panel, label=_("Typ&e a message:"))
		sizer.Add(self.composeLabel)
		self.composeBox = wx.TextCtrl(panel, style=wx.TE_MULTILINE | wx.TE_RICH2, size=(-1, 54))
		self.composeBox.Bind(wx.EVT_TEXT, lambda evt: self._onComposeText())
		sizer.Add(self.composeBox, 0, wx.EXPAND | wx.BOTTOM, 6)
		# In place of the message box where the user cannot write, saying why; Alt+E reaches it as the box.
		self.cannotSendBox = wx.TextCtrl(panel, style=wx.TE_READONLY | wx.TE_MULTILINE, size=(-1, 54))
		self.cannotSendBox.Hide()
		sizer.Add(self.cannotSendBox, 0, wx.EXPAND | wx.BOTTOM, 6)
		buttons = wx.BoxSizer(wx.HORIZONTAL)
		# Translators: A button that stops replying to a message, or stops editing one.
		self.cancelReplyButton = wx.Button(panel, label=_("Cancel reply"))
		self.cancelReplyButton.Bind(wx.EVT_BUTTON, lambda evt: self._cancelReplyOrEdit())
		self.cancelReplyButton.Hide()
		# Translators: A button that chooses files to send.
		self.attachButton = wx.Button(panel, label=_("&Attach"))
		self.attachButton.Bind(wx.EVT_BUTTON, lambda evt: self.media.attachMenu())
		# Translators: A button that sends what the user wrote.
		self.sendButton = wx.Button(panel, label=_("&Send"))
		self.sendButton.Bind(wx.EVT_BUTTON, lambda evt: self._sendText())
		for button in (self.cancelReplyButton, self.attachButton, self.sendButton):
			buttons.Add(button, 0, wx.RIGHT, 6)
		sizer.Add(buttons)
		panel.SetSizer(sizer)

	# Sections and the chat list ---------------------------------------------------------------------------

	def showTab(self, index: int) -> None:
		if not 0 <= index < len(SECTIONS):
			return
		self.tabs.SetSelection(index)
		self.sectionList.SetSelection(index)
		focus = (self.chatList, self.stories.list, self.archivedList, self.settingsList)[index]
		focus.SetFocus()
		if index == ARCHIVED and not self._shownArchived:
			self.plugin.loadArchived()
		if index == STORIES:
			self.stories.load()

	def _filterKind(self) -> str:
		index = max(self.filterChoice.GetSelection(), 0)
		return messageText.FILTERS[index] if index < len(messageText.FILTERS) else "folder"

	def _folder(self) -> dict | None:
		index = self.filterChoice.GetSelection() - len(messageText.FILTERS)
		return self._folders[index] if 0 <= index < len(self._folders) else None

	def loadFolders(self) -> None:
		"""Add the user's Telegram folders after the filters, keeping the one chosen."""

		def got(folders: list[dict]) -> None:
			if not self:
				return
			chosen = self._folder()
			index = self.filterChoice.GetSelection()
			self._folders = folders
			self.filterChoice.Set(
				messageText.filterNames()
				# Translators: A chat folder the user made in Telegram, in the chat list's filter.
				+ [_("Folder: {name}").format(name=f["title"]) for f in folders]
			)
			if chosen is not None:
				ids = [f["id"] for f in folders]
				index = len(messageText.FILTERS) + ids.index(chosen["id"]) if chosen["id"] in ids else 0
			self.filterChoice.SetSelection(min(index, self.filterChoice.GetCount() - 1))
			self.refreshChats()

		self.session.loadFolders(got, lambda error: None)

	def refreshChats(self) -> None:
		"""Show the chats as they are now; called whenever a message arrives or a chat changes."""
		if not self:
			return
		now = time.time()
		selected = _selectedId(self.chatList, self._shownChats)
		query = self.searchBox.GetValue()
		kind = self._filterKind()
		folder = self._folder()
		if folder is not None:
			chats = messageText.folderOrder(
				[c for c in self.store.everyChat() if messageText.inFolder(c, folder)], folder
			)
		else:
			chats = [c for c in self.store.ordered(False) if messageText.matchesFilter(c, kind)]
		self._shownChats = [c for c in chats if messageText.matchesSearch(c, query)]
		lines = [messageText.chatLine(c, now) for c in self._shownChats]
		if not lines:
			# Translators: Shown in the chat list while the chats load, or when none match the search.
			lines = [_("No chats") if self.plugin.chatsLoaded else _("Loading chats…")]
		_fillList(self.chatList, lines, self._shownChats, selected)
		selectedArchived = _selectedId(self.archivedList, self._shownArchived)
		self._shownArchived = self.store.ordered(True)
		archivedLines = [messageText.chatLine(c, now) for c in self._shownArchived] or [
			# Translators: Shown in the Archived section when no chat is archived.
			_("No archived chats")
		]
		_fillList(self.archivedList, archivedLines, self._shownArchived, selectedArchived)
		unread = self.store.unreadChats()
		# Translators: The title of the add-on's window.
		title = _("Telegram")
		if len(self.plugin.accounts) > 1 and self.plugin.account.name:
			title = f"{title} - {self.plugin.account.name}"
		if self.chat:
			title = f"{self.chat.get('title', '')} - {title}"
		self.SetTitle(f"({unread}) {title}" if unread else title)

	def refreshChatsSoon(self) -> None:
		"""Refresh the lists once a burst of updates has passed, not once per update."""
		if self._refreshTimer is not None and self._refreshTimer.IsRunning():
			return
		self._refreshTimer = wx.CallLater(250, self.refreshChats)

	def _focusedChatList(self) -> tuple[wx.ListBox, list[dict]]:
		if wx.Window.FindFocus() is self.archivedList or self.tabs.GetSelection() == ARCHIVED:
			return self.archivedList, self._shownArchived
		return self.chatList, self._shownChats

	def _selectedChat(self) -> dict | None:
		listBox, items = self._focusedChatList()
		index = listBox.GetSelection()
		if index == wx.NOT_FOUND or index >= len(items):
			return None
		return items[index]

	def _openSelectedChat(self) -> None:
		chat = self._selectedChat()
		if chat is not None:
			self.openChat(chat)

	def _nextUnread(self) -> None:
		items = self._shownChats
		start = self.chatList.GetSelection() + 1
		for offset in range(len(items)):
			index = (start + offset) % len(items)
			if messageText.isUnread(items[index]):
				self.showTab(0)
				self.chatList.SetSelection(index)
				self.chatList.SetFocus()
				return
		# Translators: Said when no chat has unread messages.
		ui.message(_("No unread chats"))

	def _setFilter(self, index: int) -> None:
		self.filterChoice.SetSelection(index)
		self.refreshChats()
		self.showTab(0)
		ui.message(self.filterChoice.GetString(index))

	# Opening a chat ---------------------------------------------------------------------------------------

	def openChat(self, chat: dict, thread: dict | None = None) -> None:
		"""Open a chat: its messages, or for a group with topics its topics, unless a topic is given."""
		changed = self.chat is None or self.chat["id"] != chat["id"]
		if changed:
			self.extras.keepDraft(self.chat, self.thread)
			sounds.play(sounds.CHAT_OPEN)
			self._typing.clear()
			self.suggestions.chatChanged()
			self.composeBox.SetValue("")
			self._commentsFrom = None
		self._cancelReplyOrEdit(quiet=True)
		self._picked.clear()
		self.chat = chat
		self.thread = thread
		if changed and thread is None:
			self.extras.restoreDraft(chat)
		self._messages = []
		self._topics = []
		self._firstUnreadIndex = -1
		self._noMoreEarlier = False
		# Set before the message box, which a group's topics list replaces.
		self.view = "topics" if chat.get("forum") and thread is None else "messages"
		self.conversationPanel.Show()
		self.callButton.Show(chat.get("kind") == "user")
		self.Layout()
		self._updateHeader()
		self._updateCompose()
		self._loadGeneration += 1
		generation = self._loadGeneration
		# Translators: Shown in the messages list while they load.
		self.messageList.Set([_("Loading…")])
		self.messageList.SetSelection(0)
		self.messageList.SetFocus()
		if chat.get("forum") and thread is None:
			self.view = "topics"
			# Translators: The label of the list of a group's topics.
			self.messagesLabel.SetLabel(_("&Topics:"))
			self.session.loadTopics(
				chat["id"], lambda topics: self._gotTopics(generation, topics), self._showError
			)
		else:
			self.view = "messages"
			self.messagesLabel.SetLabel(
				# Translators: The label of the list of comments on a channel's post.
				_("&Comments:") if thread and thread["kind"] == "comments" else _("&Messages:")
			)
			self.session.loadMessages(
				chat["id"],
				0,
				thread,
				lambda messages: self._gotMessages(generation, messages),
				self._showError,
			)
		self.refreshChats()

	def _gotTopics(self, generation: int, topics: list[dict], keepSelection: bool = False) -> None:
		if not self or generation != self._loadGeneration or self.view != "topics":
			return
		selected = _selectedId(self.messageList, self._topics) if keepSelection else None
		self._topics = topics
		now = time.time()
		# Translators: Shown in the topics list of a group without topics.
		lines = [messageText.topicLine(t, now) for t in topics] or [_("No topics")]
		if keepSelection:
			_fillList(self.messageList, lines, topics, selected)
		else:
			self.messageList.Set(lines)
			self.messageList.SetSelection(0)

	def _gotMessages(self, generation: int, messages: list[dict]) -> None:
		if not self or generation != self._loadGeneration:
			return
		self._messages = messages
		self._noMoreEarlier = len(messages) < 20
		self._showMessages()
		chat = self.chat
		unread = (chat or {}).get("unread", 0) if self.thread is None else 0
		if messages:
			index = len(messages) - min(unread, len(messages)) if unread else len(messages) - 1
			self._firstUnreadIndex = index if unread else -1
			self.messageList.SetSelection(index)
		self._markSeen()

	def _messageLines(self) -> list[str]:
		now = time.time()
		readUpTo = (self.chat or {}).get("readOutboxMaxId", 0)
		for message in self._messages:
			if message.get("out") and message["id"] <= readUpTo:
				message["read"] = True
		lines = []
		for message in self._messages:
			line = messageText.messageLine(message, now)
			if (message["chatId"], message["id"]) in self._picked:
				# Translators: Before a message the user selected with Space, to forward or delete several.
				line = _("Selected, {message}").format(message=line)
			lines.append(line)
		# Translators: Shown in the messages list of a chat without messages.
		return lines or [_("No messages yet")]

	def _showMessages(self) -> None:
		_fillList(
			self.messageList,
			self._messageLines(),
			self._messages,
			_selectedId(self.messageList, self._messages),
		)

	def _markSeen(self, arrived: bool = False) -> None:
		"""Mark the open chat read, as Telegram does when the chat is open in front of the user.

		:param arrived: A message just came in while the user had the chat in front. The list already counts it
			as read, so Telegram is told without looking at the unread count.
		"""
		if not self.chat or not self._messages or not self.IsActive():
			return
		last = max(m["id"] for m in self._messages)
		chat = self.store.get(self.chat["id"])
		if (
			not arrived
			and self.thread is None
			and chat is not None
			and not (chat.get("unread") or chat.get("markedUnread") or chat.get("mentions"))
		):
			return
		self.session.markRead(self.chat["id"], last, self.thread)
		if self.thread is None:
			self.store.readInbox(self.chat["id"], last)
			self.refreshChatsSoon()

	def _updateHeader(self) -> None:
		chat = self.chat
		if chat is None:
			return
		now = time.time()
		self._typing = {n: t for n, t in self._typing.items() if now - t < TYPING_SHOWN_SECONDS}
		parts = [chat.get("title", "")]
		if self.thread:
			parts.append(self.thread.get("title", ""))
		presence = messageText.presenceText(chat, messageText.typingText(list(self._typing)), now)
		if presence:
			parts.append(presence)
		self.chatButton.SetLabel(", ".join(p for p in parts if p))

	def _updateCompose(self) -> None:
		chat = self.chat or {}
		reason = ""
		if self.view == "topics" or (chat.get("forum") and self.thread is None):
			# Translators: In place of the message box in a group with topics, before a topic is open.
			reason = _("Open a topic to read and write in it.")
		elif chat.get("joined") is False:
			# Translators: In place of the message box in a group or channel the user has not joined.
			reason = _("You are not in this chat. Join it from More options.")
		elif not chat.get("canSend", True) and not (self.thread and self.thread["kind"] == "comments"):
			reason = messageText.cannotSendText(chat)
		elif self.thread and self.thread["kind"] == "topic" and self.thread.get("closed"):
			# Translators: In place of the message box in a topic its admins closed.
			reason = _("This topic is closed.")
		self.cannotSendBox.SetValue(reason)
		self.cannotSendBox.Show(bool(reason))
		self.composeBox.Show(not reason)
		self.attachButton.Show(not reason)
		self.sendButton.Show(not reason)
		self.conversationPanel.Layout()

	def closeChat(self) -> None:
		if self.chat is None:
			return
		closedId = self.chat["id"]
		self.extras.keepDraft(self.chat, self.thread)
		self.voice.stopPlaying()
		self.suggestions.chatChanged()
		self.chat = None
		self.thread = None
		self._commentsFrom = None
		self._cancelReplyOrEdit(quiet=True)
		self.conversationPanel.Hide()
		self.Layout()
		sounds.play(sounds.CHAT_CLOSE)
		self.refreshChats()
		listBox, items = self._focusedChatList()
		index = next((i for i, c in enumerate(items) if c["id"] == closedId), -1)
		if index >= 0:
			listBox.SetSelection(index)
		listBox.SetFocus()

	def _back(self) -> bool:
		"""Escape in a chat: from a topic to the topics, from comments to the channel. Whether it went back."""
		if self.chat is None:
			return False
		if self.thread and self.thread["kind"] == "topic":
			topicId = self.thread["id"]
			self.openChat(self.chat)
			self._selectTopicWhenLoaded(topicId)
			return True
		if self.thread and self.thread["kind"] == "savedFrom":
			self.openChat(self.chat)
			return True
		if self.thread and self.thread["kind"] == "comments" and self._commentsFrom:
			channel, postId = self._commentsFrom
			self._commentsFrom = None
			self.openChat(channel)
			self._selectMessageWhenLoaded(postId)
			return True
		return False

	def _selectTopicWhenLoaded(self, topicId: int) -> None:
		def select() -> None:
			if not self or self.view != "topics":
				return
			if not self._topics:
				wx.CallLater(200, select)
				return
			index = next((i for i, t in enumerate(self._topics) if t["id"] == topicId), -1)
			if index >= 0:
				self.messageList.SetSelection(index)

		wx.CallLater(200, select)

	def _selectMessageWhenLoaded(self, messageId: int) -> None:
		def select() -> None:
			if not self or self.view != "messages":
				return
			if not self._messages:
				wx.CallLater(200, select)
				return
			index = next((i for i, m in enumerate(self._messages) if m["id"] == messageId), -1)
			if index >= 0:
				self.messageList.SetSelection(index)

		wx.CallLater(200, select)

	def _switchChat(self, step: int) -> None:
		"""Ctrl+Tab in a chat: the next chat in the list, as WhatsApp Access."""
		items = self._shownChats
		if not items or self.chat is None:
			return
		index = next((i for i, c in enumerate(items) if c["id"] == self.chat["id"]), -1)
		chat = items[(index + step) % len(items)]
		self.openChat(chat)

	# Topics and comments ----------------------------------------------------------------------------------

	def _openTopic(self) -> None:
		index = self.messageList.GetSelection()
		if index == wx.NOT_FOUND or index >= len(self._topics) or self.chat is None:
			return
		topic = self._topics[index]
		self.openChat(
			self.chat,
			{
				"kind": "topic",
				"id": topic["id"],
				"title": topic["title"],
				"closed": topic.get("closed", False),
			},
		)

	def _openComments(self, message: dict | None = None) -> None:
		message = message or self._selectedMessage()
		if message is None or self.chat is None:
			return
		if message.get("comments") is None:
			# Translators: Said when Alt+O is pressed on a message without comments.
			ui.message(_("This post has no comments"))
			return
		channel = self.chat
		# Translators: The name of the comments of a channel's post, after the channel's name in the header.
		title = _("Comments")
		self.openChat(channel, {"kind": "comments", "id": message["id"], "title": title})
		self._commentsFrom = (channel, message["id"])

	# Messages ---------------------------------------------------------------------------------------------

	def _selectedMessage(self) -> dict | None:
		if self.view != "messages":
			return None
		index = self.messageList.GetSelection()
		if index == wx.NOT_FOUND or index >= len(self._messages):
			return None
		return self._messages[index]

	def belongsHere(self, message: dict) -> bool:
		"""Whether a new message belongs in what the window shows now."""
		if self.chat is None or message["chatId"] != self.chat["id"]:
			return False
		if self.thread is None:
			return not self.chat.get("forum")
		if self.thread["kind"] == "topic":
			return message.get("topicId", GENERAL_TOPIC) == self.thread["id"]
		return False

	def isSeen(self, message: dict) -> bool:
		"""Whether the user sees a new message as it arrives: its chat is open, in front."""
		return self.IsActive() and self.belongsHere(message)

	def onMessage(self, message: dict) -> None:
		if self.chat and message["chatId"] == self.chat["id"] and self.view == "topics":
			self._reloadTopicsSoon()
		if self.belongsHere(message) or self._isOwnComment(message):
			self._addMessage(message)
			if not message.get("out"):
				self._markSeen(arrived=True)
		self.refreshChatsSoon()

	def _isOwnComment(self, message: dict) -> bool:
		return bool(self.thread and self.thread["kind"] == "comments" and message.get("justSent"))

	def _reloadTopicsSoon(self) -> None:
		if self._topicsTimer is not None and self._topicsTimer.IsRunning():
			return
		generation = self._loadGeneration

		def reload() -> None:
			if self and self.chat and self.view == "topics":
				self.session.loadTopics(
					self.chat["id"],
					lambda topics: self._gotTopics(generation, topics, keepSelection=True),
					None,
				)

		self._topicsTimer = wx.CallLater(800, reload)

	def _addMessage(self, message: dict) -> None:
		"""Put a message in the list in its place, or replace it there; an arrival never moves the selection."""
		index = next((i for i, m in enumerate(self._messages) if m["id"] == message["id"]), -1)
		if index >= 0:
			self._messages[index] = message
		else:
			self._messages.append(message)
			self._messages.sort(key=lambda m: m["id"])
		wasEmpty = self.messageList.GetSelection() == wx.NOT_FOUND or len(self._messages) == 1
		self._showMessages()
		if wasEmpty:
			self.messageList.SetSelection(len(self._messages) - 1)

	def onEdited(self, message: dict) -> None:
		if self.chat and any(
			m["id"] == message["id"] and m["chatId"] == message["chatId"] for m in self._messages
		):
			self._addMessage(message)
		self.refreshChatsSoon()

	def onDeleted(self, chatId: int | None, ids: list[int]) -> None:
		if self.chat and (chatId is None or chatId == self.chat["id"] or self.thread):
			before = len(self._messages)
			self._messages = [
				m for m in self._messages if m["id"] not in ids or (chatId and m["chatId"] != chatId)
			]
			if len(self._messages) != before:
				self._showMessages()
		self.refreshChatsSoon()

	def onReadOutbox(self, chatId: int, maxId: int) -> None:
		if self.chat and self.chat["id"] == chatId:
			changed = False
			for message in self._messages:
				if message.get("out") and message["id"] <= maxId and not message.get("read"):
					message["read"] = True
					changed = True
			if changed:
				self._showMessages()
		self.refreshChatsSoon()

	def onTyping(self, chatId: int, name: str, typing: bool) -> None:
		if not self.chat or self.chat["id"] != chatId:
			return
		name = name or self.chat.get("title", "")
		if typing:
			self._typing[name] = time.time()
		else:
			self._typing.pop(name, None)
		self._updateHeader()
		if self._typingTimer is None or not self._typingTimer.IsRunning():
			self._typingTimer = wx.CallLater(TYPING_SHOWN_SECONDS * 1000, self._updateHeader)

	def onStatus(self, chatId: int) -> None:
		if self.chat and self.chat["id"] == chatId:
			self._updateHeader()

	def _searchMessages(self) -> None:
		"""Ctrl+F: find messages in the open chat, topic or comments, and go to the one chosen."""
		with wx.TextEntryDialog(
			self,
			# Translators: The label of the box with words to find in the open chat.
			_("Find messages containing:"),
			# Translators: The title of the window that finds messages in the open chat.
			_("Search in chat"),
		) as dialog:
			if dialog.ShowModal() != wx.ID_OK or not dialog.GetValue().strip():
				return
			query = dialog.GetValue().strip()
		chat, thread = self.chat, self.thread
		# Translators: Said while messages are searched for.
		ui.message(_("Searching…"))

		def got(found: list[dict]) -> None:
			if not self or self.chat is not chat or self.thread != thread:
				return
			if not found:
				# Translators: Said when no message in the chat has the words searched for.
				ui.message(_("Nothing found"))
				return
			now = time.time()

			def goTo(index: int) -> bool:
				self._goToMessage(found[index]["id"])
				return False

			ListDialog(
				self,
				# Translators: The title of the list of messages found in a chat, with how many.
				_("{count} found").format(count=len(found)),
				# Translators: The label of the list of messages found in a chat.
				_("&Messages found, newest first:"),
				[messageText.messageLine(m, now) for m in found],
				# Translators: The button that goes to the chosen message in the chat.
				[(_("&Go to message"), goTo)],
			).ShowModal()

		self.session.searchMessages(chat["id"], query, thread, got, self._showError)

	def _goToMessage(self, messageId: int) -> None:
		"""Select a message, loading the messages around it when it is not in the list."""
		index = next((i for i, m in enumerate(self._messages) if m["id"] == messageId), -1)
		if index >= 0:
			self.messageList.SetSelection(index)
			self.messageList.SetFocus()
			return
		self._loadGeneration += 1
		generation = self._loadGeneration
		# Translators: Shown in the messages list while they load.
		self.messageList.Set([_("Loading…")])

		def got(messages: list[dict]) -> None:
			if not self or generation != self._loadGeneration:
				return
			self._messages = messages
			self._noMoreEarlier = False
			self._showMessages()
			found = next((i for i, m in enumerate(messages) if m["id"] == messageId), len(messages) - 1)
			if found >= 0:
				self.messageList.SetSelection(found)
			self.messageList.SetFocus()

		self.session.loadMessages(self.chat["id"], 0, self.thread, got, self._showError, aroundId=messageId)

	def _loadEarlier(self) -> None:
		if self._loadingEarlier or self._noMoreEarlier or not self._messages or self.chat is None:
			if self._noMoreEarlier:
				# Translators: Said on the first message of a chat when there are no older ones.
				ui.message(_("Beginning of the chat"))
			return
		self._loadingEarlier = True
		generation = self._loadGeneration
		firstId = self._messages[0]["id"]
		# Translators: Said while older messages load.
		ui.message(_("Loading older messages"))

		def got(messages: list[dict]) -> None:
			self._loadingEarlier = False
			if not self or generation != self._loadGeneration:
				return
			known = {m["id"] for m in self._messages}
			older = [m for m in messages if m["id"] not in known]
			if not older:
				self._noMoreEarlier = True
				# Translators: Said on the first message of a chat when there are no older ones.
				ui.message(_("Beginning of the chat"))
				return
			self._messages = older + self._messages
			self.messageList.Set(self._messageLines())
			self.messageList.SetSelection(len(older) - 1)
			ui.message(self.messageList.GetString(len(older) - 1))

		def failed(error: TelegramError) -> None:
			self._loadingEarlier = False
			self._showError(error)

		self.session.loadMessages(self.chat["id"], firstId, self.thread, got, failed)

	def _onMessageListKey(self, evt: wx.KeyEvent) -> None:
		key = evt.GetKeyCode()
		if key == wx.WXK_SPACE and not evt.HasAnyModifiers() and self.view == "messages":
			self._togglePicked()
			return
		if key == wx.WXK_UP and not evt.HasAnyModifiers() and self.messageList.GetSelection() == 0:
			if self.view == "messages":
				self._loadEarlier()
			return
		if key in (wx.WXK_LEFT, wx.WXK_RIGHT) and not evt.HasAnyModifiers() and self.view == "messages":
			message = self._selectedMessage()
			if message is not None and self.voice.seek(message, -1 if key == wx.WXK_LEFT else 1):
				return
		evt.Skip()

	def _activateMessage(self) -> None:
		"""Enter on a message: open a topic, poll, file or comments; or show the whole text."""
		if self.view == "topics":
			self._openTopic()
			return
		message = self._selectedMessage()
		if message is None:
			return
		if message.get("kind") == "voice":
			self.voice.play(message)
		elif message.get("kind") == "poll":
			self._showPoll(message)
		elif message.get("hasFile"):
			self._openFile(message)
		elif message.get("comments") is not None:
			self._openComments(message)
		elif message.get("buttons"):
			self._pressButton(message)
		elif message.get("text"):
			# Translators: The title of the window showing a message's whole text.
			TextDialog(self, _("Message"), message["text"]).ShowModal()

	def track(
		self, name: str, upload: bool, onDone: Callable[[Any], None]
	) -> tuple[Callable[[Any], None], Callable[[TelegramError], None], Callable[[int, int], None]]:
		"""Follow a file on its way: the onDone, onError and onProgress to give the session for it."""
		transfer = transfers.current.begin(name, upload, source=self.session)

		def done(result: Any) -> None:
			transfer.finish()
			onDone(result)

		def failed(error: TelegramError) -> None:
			transfer.finish()
			self._showError(error)

		return done, failed, transfer.report

	def _openFile(self, message: dict) -> None:
		folder = dataFolder.downloadsPath(self.plugin.dataPath)
		# Translators: Said while a file from a message downloads, before it opens.
		ui.message(_("Downloading…"))

		def got(path: str) -> None:
			fileSafety.markFromInternet(path)
			if fileSafety.isSafeToOpen(path):
				os.startfile(path)
				return
			ui.message(
				# Translators: Said when a downloaded file is of a kind that could run code, so it is not opened.
				_("This kind of file is not opened, to keep your computer safe. Save it with Alt+D instead.")
			)

		self.session.download(
			message["chatId"], message["id"], folder, *self.track(message.get("fileName", ""), False, got)
		)

	def _download(self, message: dict | None = None) -> None:
		message = message or self._selectedMessage()
		if message is None or not message.get("hasFile"):
			# Translators: Said when Alt+D is pressed on a message without a file.
			ui.message(_("This message has no file"))
			return
		folder = os.path.join(os.path.expanduser("~"), "Downloads")
		# Translators: Said while a file from a message downloads.
		ui.message(_("Downloading…"))

		def got(path: str) -> None:
			fileSafety.markFromInternet(path)
			# Translators: Said when a file was saved, with its name.
			ui.message(_("Saved in Downloads: {name}").format(name=os.path.basename(path)))

		self.session.download(
			message["chatId"], message["id"], folder, *self.track(message.get("fileName", ""), False, got)
		)

	def _showPoll(self, message: dict) -> None:
		def vote(choices: list[int]) -> None:
			def voted(updated: dict) -> None:
				self._addMessage(updated)
				# Translators: Said after voting in a poll, or taking the vote back.
				ui.message(_("Vote sent") if choices else _("Vote taken back"))

			self.session.vote(message["chatId"], message["id"], choices, voted, self._showError)

		PollDialog(self, message, vote).ShowModal()

	def _pressButton(self, message: dict | None = None) -> None:
		message = message or self._selectedMessage()
		if message is None or not message.get("buttons"):
			# Translators: Said when Alt+B is pressed on a message without bot buttons.
			ui.message(_("This message has no buttons"))
			return
		positions = [(r, c) for r, row in enumerate(message["buttons"]) for c in range(len(row))]
		labels = [message["buttons"][r][c] for r, c in positions]

		def press(index: int) -> None:
			row, column = positions[index]

			def answered(text: str) -> None:
				if text:
					ui.message(text)

			self.session.pressButton(message["chatId"], message["id"], row, column, answered, self._showError)

		ListDialog(
			self,
			# Translators: The title of the window listing a bot's buttons under its message.
			_("Bot buttons"),
			# Translators: The label of the list of a bot's buttons.
			_("&Buttons:"),
			labels,
			# Translators: The button that presses the chosen bot button.
			[(_("&Press"), press)],
		).ShowModal()

	def _react(self) -> None:
		message = self._selectedMessage()
		if message is None:
			return
		mine = next((emoji for emoji, _count, chosen in message.get("reactions") or [] if chosen), "")
		choices = list(REACTIONS)
		if mine:
			# Translators: In the list of reactions: takes back the user's own reaction.
			choices.append(_("Remove my reaction"))

		def choose(index: int) -> None:
			emoji = "" if index >= len(REACTIONS) else REACTIONS[index]

			def done(result: object) -> None:
				# Translators: Said after reacting to a message, with the emoji.
				ui.message(_("Reacted {emoji}").format(emoji=emoji) if emoji else _("Reaction removed"))

			self.session.react(message["chatId"], message["id"], emoji, done, self._showError)

		# Translators: The title of the window to choose a reaction to a message.
		ListDialog(self, _("React"), _("&Reactions:"), choices, [(_("&React"), choose)]).ShowModal()

	def _pickedMessages(self) -> list[dict]:
		return [m for m in self._messages if (m["chatId"], m["id"]) in self._picked]

	def _togglePicked(self) -> None:
		"""Space on a message: select it or not, to forward (Alt+F) or delete (Delete) several at once."""
		message = self._selectedMessage()
		if message is None:
			return
		key = (message["chatId"], message["id"])
		if key in self._picked:
			self._picked.discard(key)
			# Translators: Said after Space unselected a message, with how many are still selected.
			said = _("Not selected, {count} selected").format(count=len(self._picked))
		else:
			self._picked.add(key)
			# Translators: Said after Space selected a message, with how many are selected now.
			said = _("Selected, {count} selected").format(count=len(self._picked))
		self._showMessages()
		ui.message(said)

	def _forwardPicked(self, picked: list[dict]) -> None:
		"""Alt+F with messages selected: forward them all, to one chat or several."""
		chats = [
			{"id": c["id"], "name": c.get("title", "")}
			for c in self.store.ordered(False) + self.store.ordered(True)
		]
		dialog = PeoplePickerDialog(
			self,
			# Translators: The title of the window to choose chats to forward selected messages to.
			_("Forward {count} messages to").format(count=len(picked)),
			chats,
			# Translators: The button that forwards the selected messages.
			_("&Forward"),
			# Translators: The label of the list of chats to forward to; Space checks one.
			_("&Chats (Space checks):"),
		)
		if dialog.ShowModal() != wx.ID_OK or not dialog.chosen:
			dialog.Destroy()
			return
		targets = dialog.chosen
		dialog.Destroy()
		fromChat = picked[0]["chatId"]
		ids = [m["id"] for m in picked if m["chatId"] == fromChat]
		left = [len(targets)]

		def done(result: object) -> None:
			left[0] -= 1
			if left[0]:
				return
			self._picked.clear()
			self._showMessages()
			sounds.play(sounds.SENT)
			ui.message(
				# Translators: Said after forwarding selected messages, with how many and to how many chats.
				_("Forwarded {count} messages to {chats} chats").format(count=len(ids), chats=len(targets))
			)

		for target in targets:
			self.session.forward(fromChat, ids, target, done, self._showError)

	def _forward(self) -> None:
		picked = self._pickedMessages()
		if picked:
			self._forwardPicked(picked)
			return
		message = self._selectedMessage()
		if message is None:
			return
		chats = self.store.ordered(False) + self.store.ordered(True)
		# Translators: The title of the window to choose where to forward a message.
		dialog = ChatPickerDialog(self, _("Forward to"), chats, _("&Forward"))
		if dialog.ShowModal() != wx.ID_OK or dialog.chosen is None:
			dialog.Destroy()
			return
		target = dialog.chosen
		dialog.Destroy()

		def done(result: object) -> None:
			sounds.play(sounds.SENT)
			# Translators: Said after forwarding a message, with the chat it went to.
			ui.message(_("Forwarded to {chat}").format(chat=target.get("title", "")))

		self.session.forward(message["chatId"], [message["id"]], target["id"], done, self._showError)

	def _saveToSaved(self, message: dict | None = None) -> None:
		message = message or self._selectedMessage()
		if message is None:
			return

		def done(result: object) -> None:
			sounds.play(sounds.SENT)
			# Translators: Said after a message was saved in the user's Saved Messages.
			ui.message(_("Saved in Saved Messages"))

		self.session.saveToSaved(message["chatId"], message["id"], done, self._showError)

	def _copyLink(self, message: dict | None = None) -> None:
		message = message or self._selectedMessage()
		if message is None:
			return

		def got(link: str) -> None:
			if api.copyToClip(link):
				# Translators: Said after a message's link was copied.
				ui.message(_("Link copied"))

		self.session.messageLink(message["chatId"], message["id"], got, self._showError)

	def _searchEverywhere(self) -> None:
		"""Ctrl+Shift+F: messages with some words in all chats; Enter goes to one."""
		with wx.TextEntryDialog(
			self,
			# Translators: The label of the box that searches messages in all chats.
			_("Words to find in all your chats:"),
			# Translators: The title of the window that searches messages in all chats.
			_("Search all chats"),
		) as dialog:
			if dialog.ShowModal() != wx.ID_OK or not dialog.GetValue().strip():
				return
			query = dialog.GetValue().strip()
		# Translators: Said while messages are searched.
		ui.message(_("Searching…"))

		def got(found: list[dict]) -> None:
			now = time.time()

			def goTo(index: int) -> bool:
				message = found[index]
				chat = self.store.get(message["chatId"])

				def opened(chat: dict) -> None:
					self.openChat(chat)
					self._goToMessage(message["id"])

				if chat is not None:
					opened(chat)
				else:
					self.session.openChat(message["chatId"], opened, self._showError)
				return False

			ListDialog(
				self,
				# Translators: The title of the messages found in all chats, with the words searched.
				_("Found: {query}").format(query=query),
				# Translators: The label of the messages found in all chats, newest first.
				_("&Messages, newest first:"),
				[f"{m['chatTitle']}: {messageText.messageLine(m, now)}" for m in found]
				# Translators: Shown when no message has the words searched.
				or [_("Nothing found")],
				# Translators: The button that goes to the chosen message in its chat.
				[(_("&Go to message"), goTo)] if found else [],
			).ShowModal()

		self.session.searchEverywhere(query, got, self._showError)

	def _copy(self) -> None:
		message = self._selectedMessage()
		if message is None:
			return
		if api.copyToClip(messageText.copiedText([message])):
			# Translators: Said after copying a message.
			ui.message(_("Copied"))

	def _readText(self) -> None:
		"""Alt+C: the message's text alone, in a box to read by character, word or line, as in WhatsApp Access."""
		message = self._selectedMessage()
		if message is None:
			return
		text = message.get("text") or ""
		if not text:
			# Translators: Said by Alt+C on a message without text.
			ui.message(_("No text"))
			return
		# Translators: The title of the window showing a message's whole text.
		title = messageText.sender(message) or _("Message")
		TextDialog(self, title, text).ShowModal()
		self.messageList.SetFocus()

	def _openLink(self) -> None:
		message = self._selectedMessage()
		links = messageText.linksIn((message or {}).get("text", ""))
		if not links:
			# Translators: Said when Alt+L is pressed on a message without links.
			ui.message(_("This message has no links"))
			return
		if len(links) == 1:
			self._followLink(links[0])
			return
		ListDialog(
			self,
			# Translators: The title of the window listing a message's links.
			_("Links"),
			# Translators: The label of the list of a message's links.
			_("&Links:"),
			links,
			# Translators: The button that opens the chosen link.
			[(_("&Open"), lambda index: self._followLink(links[index]))],
		).ShowModal()

	def _followLink(self, link: str) -> None:
		"""Telegram links open here, in the add-on; others in the web browser."""
		lowered = link.lower().split("://", 1)[-1]
		if lowered.startswith(("t.me/", "telegram.me/", "www.t.me/")):
			self.session.resolve(link, self._openFound, lambda error: webbrowser.open(link))
			return
		webbrowser.open(link)

	def _togglePin(self) -> None:
		message = self._selectedMessage()
		if message is None:
			return
		pinned = not message.get("pinned")

		def done(result: object) -> None:
			message["pinned"] = pinned
			self._showMessages()
			# Translators: Said after pinning or unpinning a message.
			ui.message(_("Pinned") if pinned else _("Unpinned"))

		self.session.setMessagePinned(message["chatId"], message["id"], pinned, done, self._showError)

	def _deletePicked(self, picked: list[dict]) -> None:
		chatId = picked[0]["chatId"]
		picked = [m for m in picked if m["chatId"] == chatId]
		count = len(picked)
		if all(m.get("out") for m in picked) and (self.chat or {}).get("kind") in ("user", "bot", "group"):
			answer = askThreeWay(
				self,
				# Translators: Asked before deleting several messages the user selected and sent.
				_("Delete {count} selected messages?").format(count=count),
				# Translators: The title of the question before deleting selected messages.
				_("Delete messages"),
				# Translators: Deletes a message for everyone in the chat.
				_("Delete for &everyone"),
				# Translators: Deletes a message only for the user.
				_("Delete for &me"),
				# Translators: Does not delete the message.
				_("Cancel"),
			)
			from gui.message import ReturnCode

			if answer == ReturnCode.CANCEL:
				return
			forEveryone = answer == ReturnCode.YES
		else:
			if not askYesNo(
				self,
				# Translators: Asked before deleting several messages the user selected.
				_("Delete {count} selected messages?").format(count=count),
				# Translators: The title of the question before deleting selected messages.
				_("Delete messages"),
			):
				return
			forEveryone = True

		def done(ids: list[int]) -> None:
			self._messages = [m for m in self._messages if m["id"] not in ids or m["chatId"] != chatId]
			self._picked.clear()
			self._showMessages()
			sounds.play(sounds.DISCARD)
			# Translators: Said after selected messages were deleted, with how many.
			ui.message(_("{count} messages deleted").format(count=len(ids)))

		self.session.deleteMessages(chatId, [m["id"] for m in picked], forEveryone, done, self._showError)

	def _delete(self) -> None:
		picked = self._pickedMessages()
		if picked:
			self._deletePicked(picked)
			return
		message = self._selectedMessage()
		if message is None:
			return
		summary = messageText.messageLine(message)[:200]
		if message.get("out") and (self.chat or {}).get("kind") in ("user", "bot", "group"):
			answer = askThreeWay(
				self,
				# Translators: Asked before deleting a message the user sent. {message} is the message.
				_("Delete this message?\n\n{message}").format(message=summary),
				# Translators: The title of the question before deleting a message.
				_("Delete message"),
				# Translators: Deletes a message for everyone in the chat.
				_("Delete for &everyone"),
				# Translators: Deletes a message only for the user.
				_("Delete for &me"),
				# Translators: Does not delete the message.
				_("Cancel"),
			)
			from gui.message import ReturnCode

			if answer == ReturnCode.CANCEL:
				return
			forEveryone = answer == ReturnCode.YES
		else:
			if not askYesNo(
				self,
				# Translators: Asked before deleting a message. {message} is the message.
				_("Delete this message?\n\n{message}").format(message=summary),
				# Translators: The title of the question before deleting a message.
				_("Delete message"),
			):
				return
			forEveryone = True

		def done(ids: list[int]) -> None:
			self._messages = [
				m for m in self._messages if m["id"] not in ids or m["chatId"] != message["chatId"]
			]
			self._showMessages()
			sounds.play(sounds.DISCARD)
			# Translators: Said after a message was deleted.
			ui.message(_("Deleted"))

		self.session.deleteMessages(message["chatId"], [message["id"]], forEveryone, done, self._showError)

	def _messageMenu(self) -> None:
		if self.view == "topics":
			return
		message = self._selectedMessage()
		if message is None:
			return
		menu = wx.Menu()
		items = []
		if self.composeBox.IsShown():
			# Translators: An item of a message's menu.
			items.append((_("Reply (Alt+R)"), lambda: self._startReply(message)))
		# Translators: An item of a message's menu.
		items.append((_("React (Alt+Y)"), self._react))
		# Translators: An item of a message's menu: forwards it to the user's Saved Messages.
		items.append((_("Save to Saved Messages (Alt+M)"), lambda: self._saveToSaved(message)))
		if (self.chat or {}).get("kind") in ("group", "channel"):
			# Translators: An item of a message's menu: copies its t.me link.
			items.append((_("Copy link (Alt+K)"), lambda: self._copyLink(message)))
		# Translators: An item of a message's menu.
		items.append((_("Forward (Alt+F)"), self._forward))
		# Translators: An item of a message's menu.
		items.append((_("Copy (Ctrl+C)"), self._copy))
		if message.get("out") and message.get("kind") != "service" and self.composeBox.IsShown():
			# Translators: An item of a message's menu: changes a message the user sent.
			items.append((_("Edit"), lambda: self._startEdit(message)))
		if message.get("hasFile"):
			# Translators: An item of a message's menu.
			items.append((_("Download to Downloads (Alt+D)"), self._download))
		if messageText.linksIn(message.get("text", "")):
			# Translators: An item of a message's menu.
			items.append((_("Open link (Alt+L)"), self._openLink))
		if message.get("buttons"):
			# Translators: An item of a message's menu.
			items.append((_("Bot buttons (Alt+B)"), self._pressButton))
		if message.get("comments") is not None:
			# Translators: An item of a message's menu: opens the comments on a channel's post.
			items.append((_("Comments (Alt+O)"), self._openComments))
		if message.get("kind") == "poll":
			# Translators: An item of a message's menu: shows a poll to vote.
			items.append((_("Poll: vote and results"), lambda: self._showPoll(message)))
		if message.get("replyTo"):
			# Translators: An item of a message's menu: goes to the message it answers.
			items.append((_("Go to the message it answers (Alt+Q)"), self.extras.replied))
		if message.get("out") and (self.chat or {}).get("kind") == "group":
			# Translators: An item of a message's menu: who in the group read the user's message.
			items.append((_("Read by"), lambda: self.extras.readers(message)))
		if message.get("reactions"):
			# Translators: An item of a message's menu: who reacted to it, and with what.
			items.append((_("Who reacted"), lambda: self.extras.reactions(message)))
		if message.get("kind") == "photo":
			# Translators: An item of a message's menu: reads the text in a photo (Alt+P).
			items.append((_("Read the text in the photo (Alt+P)"), lambda: self.media.photoText(message)))
		# Translators: Items of a message's menu: pins or unpins it in the chat.
		items.append((_("Unpin") if message.get("pinned") else _("Pin"), self._togglePin))
		# Translators: An item of a message's menu.
		items.append((_("Delete (Delete)"), self._delete))
		for label, action in items:
			item = menu.Append(wx.ID_ANY, label)
			menu.Bind(wx.EVT_MENU, lambda evt, action=action: action(), item)
		self.messageList.PopupMenu(menu)
		menu.Destroy()

	# Writing ----------------------------------------------------------------------------------------------

	def _onComposeText(self) -> None:
		self.suggestions.update()
		if self.chat is None or not self.composeBox.GetValue():
			return
		now = time.time()
		if now - self._lastTyping > TYPING_REPEAT_SECONDS:
			self._lastTyping = now
			self.session.sendTyping(self.chat["id"])

	def _format(self, mark: str, kind: str) -> None:
		"""Put the selected text between the marks, or take them away if it has them. With nothing selected,
		the marks go in with the cursor between them."""
		box = self.composeBox
		start, end = box.GetSelection()
		selected = box.GetValue()[start:end]
		name = messageText.formatName(kind)
		size = len(mark)
		if len(selected) > 2 * size and selected.startswith(mark) and selected.endswith(mark):
			inner = selected[size:-size]
			box.Replace(start, end, inner)
			box.SetSelection(start, start + len(inner))
			# Translators: Said when formatting such as bold is taken off the selected text.
			ui.message(_("{format} off").format(format=name))
			return
		core = selected.strip()
		if not core:
			box.WriteText(mark * 2)
			box.SetInsertionPoint(box.GetInsertionPoint() - size)
			ui.message(name)
			return
		# The marks touch the text, so spaces around it stay outside.
		lead = len(selected) - len(selected.lstrip())
		formatted = mark + core + mark
		box.Replace(start, end, selected[:lead] + formatted + selected[lead + len(core) :])
		box.SetSelection(start + lead, start + lead + len(formatted))
		ui.message(name)

	def _startReply(self, message: dict | None = None) -> None:
		message = message or self._selectedMessage()
		if message is None or not self.composeBox.IsShown():
			return
		self._editing = None
		self._replyTo = message
		preview = messageText.content(message)[:60]
		self.replyingText.SetLabel(
			# Translators: Shown above the message box while replying, such as "Replying to Budi: Halo".
			_("Replying to {sender}: {text}").format(sender=messageText.sender(message), text=preview)
		)
		# Translators: A button that stops replying to a message.
		self.cancelReplyButton.SetLabel(_("Cancel reply"))
		self.cancelReplyButton.Show()
		self.conversationPanel.Layout()
		self.composeBox.SetFocus()

	def _startEdit(self, message: dict) -> None:
		if not self.composeBox.IsShown():
			return
		self._replyTo = None
		self._editing = message
		# Translators: Shown above the message box while changing a message the user sent.
		self.replyingText.SetLabel(_("Editing your message"))
		# Translators: A button that stops editing a message.
		self.cancelReplyButton.SetLabel(_("Cancel edit"))
		self.cancelReplyButton.Show()
		self.conversationPanel.Layout()
		self.composeBox.SetValue(message.get("markedText") or message.get("text", ""))
		self.composeBox.SetFocus()
		self.composeBox.SetInsertionPointEnd()
		# Translators: Said when the user starts changing a message they sent.
		ui.message(_("Editing your message"))

	def _editLastMessage(self) -> None:
		mine = [m for m in self._messages if m.get("out") and m.get("kind") != "service"]
		if not mine:
			# Translators: Said when Up Arrow in the empty message box finds no message of the user's to edit.
			ui.message(_("No message of yours to edit"))
			return
		self._startEdit(mine[-1])

	def _cancelReplyOrEdit(self, quiet: bool = False) -> None:
		wasEditing = self._editing is not None
		had = wasEditing or self._replyTo is not None
		self._replyTo = None
		self._editing = None
		self.replyingText.SetLabel("")
		self.cancelReplyButton.Hide()
		if wasEditing:
			self.composeBox.SetValue("")
		self.conversationPanel.Layout()
		if had and not quiet:
			# Translators: Said when the user stops replying to or editing a message.
			ui.message(_("Cancelled"))

	def _sendText(self, silent: bool = False, schedule: float = 0) -> None:
		"""Send what was written; silent, without a notification sound for the others; schedule, at that time."""
		if self.suggestions.chosen:
			self.suggestions.insert()
			return
		self.suggestions.close()
		if self.chat is None or not self.composeBox.IsShown() or self._sending:
			return
		text = self.composeBox.GetValue().strip()
		if not text:
			return
		chat, thread = self.chat, self.thread
		if self._editing is not None:
			editing = self._editing

			def edited(message: dict) -> None:
				self._addMessage(message)
				sounds.play(sounds.SENT)
				# Translators: Said after a message was changed.
				ui.message(_("Edited"))

			def editFailed(error: TelegramError) -> None:
				self.composeBox.SetValue(text)
				self._showError(error)

			self.composeBox.SetValue("")
			self._cancelReplyOrEdit(quiet=True)
			self.session.editText(editing["chatId"], editing["id"], text, edited, editFailed)
			return
		replyTo = self._replyTo
		mentioned = self.suggestions.takeMentioned()
		self.composeBox.SetValue("")
		self._cancelReplyOrEdit(quiet=True)
		self._sending = True
		# An answer to a comment goes to the comment's own chat, the channel's discussion group.
		targetId = replyTo["chatId"] if replyTo else chat["id"]

		def sent(message: dict) -> None:
			self._sending = False
			sounds.play(sounds.SENT)
			if schedule:
				# Translators: Said after a message was scheduled, with when it will be sent.
				ui.message(_("Scheduled for {time}").format(time=messageText.timeText(schedule)))
				return
			if silent:
				# Translators: Said after a message was sent without a notification sound for the others.
				ui.message(_("Sent silently"))
			message["justSent"] = True
			if self and self.chat is chat and self.thread == thread:
				self._addMessage(message)
				self.messageList.SetSelection(len(self._messages) - 1)
			if thread is None:
				self.store.addMessage(message, True)
				self.refreshChatsSoon()

		def failed(error: TelegramError) -> None:
			self._sending = False
			if self and not self.composeBox.GetValue():
				self.composeBox.SetValue(text)
			self._showError(error)

		self.session.sendText(
			targetId,
			text,
			replyTo["id"] if replyTo else None,
			thread,
			sent,
			failed,
			mentioned=mentioned,
			silent=silent,
			schedule=schedule,
		)

	def _attach(self) -> None:
		if self.chat is None or not self.composeBox.IsShown():
			return
		with wx.FileDialog(
			self,
			# Translators: The title of the window that chooses files to send.
			_("Choose files to send"),
			style=wx.FD_OPEN | wx.FD_MULTIPLE | wx.FD_FILE_MUST_EXIST,
		) as dialog:
			if dialog.ShowModal() != wx.ID_OK:
				return
			paths = dialog.GetPaths()
		caption = self.composeBox.GetValue().strip()
		self.composeBox.SetValue("")
		replyTo = self._replyTo
		self._cancelReplyOrEdit(quiet=True)
		chat, thread = self.chat, self.thread
		# Translators: Said while files are sent, with how many.
		ui.message(_("Sending {count} files…").format(count=len(paths)) if len(paths) > 1 else _("Sending…"))
		for index, path in enumerate(paths):

			def sent(message: dict) -> None:
				message["justSent"] = True
				sounds.play(sounds.SENT)
				if self and self.chat is chat and self.thread == thread:
					self._addMessage(message)

			self.session.sendFile(
				replyTo["chatId"] if replyTo else chat["id"],
				path,
				caption if index == 0 else "",
				replyTo["id"] if replyTo else None,
				thread,
				*self.track(os.path.basename(path), True, sent),
			)

	# Chats' menu and info ---------------------------------------------------------------------------------

	def _chatMenu(self, chat: dict | None = None) -> None:
		chat = chat or self._selectedChat()
		if chat is None:
			return
		menu = wx.Menu()
		items = []
		if chat.get("joined") is False:
			# Translators: An item of a chat's menu: joins a group or channel.
			items.append((_("Join"), lambda: self._join(chat)))
		# Translators: An item of a chat's menu: shows the person's or group's info.
		items.append((_("Info"), lambda: self._showChatInfo(chat)))
		if chat.get("kind") == "user":
			# Translators: An item of a person's chat menu: makes a voice call to them.
			items.append((_("Voice call (Ctrl+Shift+C)"), lambda: self.plugin.calls.startCall(chat)))
		if chat.get("unread") or chat.get("markedUnread"):
			# Translators: An item of a chat's menu.
			items.append((_("Mark as read"), lambda: self._markChatRead(chat)))
		else:
			# Translators: An item of a chat's menu.
			items.append((_("Mark as unread"), lambda: self._markChatUnread(chat)))
		if chat.get("joined") is not False:
			# Translators: Items of a chat's menu: pins or unpins the chat at the top of the list.
			items.append((_("Unpin") if chat.get("pinned") else _("Pin"), lambda: self._toggleChatPin(chat)))
			# Translators: Items of a chat's menu: turns its notifications off or on.
			items.append((_("Unmute") if chat.get("muted") else _("Mute"), lambda: self._toggleMute(chat)))
			items.append(
				# Translators: Items of a chat's menu: moves it to or from the archive.
				(_("Unarchive") if chat.get("archived") else _("Archive"), lambda: self._toggleArchive(chat))
			)
		if chat.get("kind") in ("group", "channel") and chat.get("joined") is not False:
			# Translators: An item of a group's or channel's menu: its people.
			items.append((_("People"), lambda: self.groups.members(chat)))
			if chat.get("admin") or chat.get("kind") == "group":
				# Translators: An item of a group's or channel's menu: adds contacts to it.
				items.append((_("Add people"), lambda: self.groups.addPeople(chat)))
			if chat.get("admin"):
				# Translators: An item of a group's or channel's menu: its invite link.
				items.append((_("Invite link"), lambda: self.groups.inviteLink(chat)))
				# Translators: An item of a group's or channel's menu: changes its name and description.
				items.append((_("Name and description"), lambda: self.groups.editInfo(chat)))
		if chat.get("joined") is not False and chat.get("kind") != "channel":
			# Translators: An item of a chat's menu: messages sent from now on disappear after a time.
			items.append((_("Auto-delete messages…"), lambda: self._autoDelete(chat)))
			# Translators: An item of a chat's menu: deletes its messages for the user, keeping the chat.
			items.append((_("Clear history"), lambda: self._clearHistory(chat)))
		if chat.get("kind") == "saved":
			# Translators: An item of Saved Messages' menu: shows the messages saved from one chat.
			items.append((_("Saved from a chat…"), lambda: self.extras.savedFrom(chat)))
		# Translators: An item of a chat's menu: writes the whole chat to a text file.
		items.append((_("Export chat…"), lambda: self.extras.exportChat(chat)))
		# Translators: An item of a chat's menu: marks every chat as read.
		items.append((_("Mark all chats as read"), self._markAllRead))
		if chat.get("joined") is not False and chat.get("canSend", True):
			# Translators: An item of a chat's menu: messages waiting to be sent at a set time.
			items.append((_("Scheduled messages"), lambda: self.extras.scheduled(chat)))
		if chat.get("kind") in ("user", "bot"):
			# Translators: An item of a chat's menu: blocks the person or bot.
			items.append((_("Block"), lambda: self._block(chat)))
		if chat.get("kind") in ("group", "channel"):
			# Translators: An item of a chat's menu: leaves the group or channel.
			items.append((_("Leave"), lambda: self._deleteChat(chat)))
		elif chat.get("kind") != "saved":
			# Translators: An item of a chat's menu: deletes the chat.
			items.append((_("Delete chat"), lambda: self._deleteChat(chat)))
		for label, action in items:
			item = menu.Append(wx.ID_ANY, label)
			menu.Bind(wx.EVT_MENU, lambda evt, action=action: action(), item)
		window = wx.Window.FindFocus() or self
		window.PopupMenu(menu)
		menu.Destroy()

	def _showChatInfo(self, chat: dict | None = None) -> None:
		chat = chat or self.chat
		if chat is None:
			return

		from .chatInfo import ChatInfoDialog

		dialog = ChatInfoDialog(self, chat)
		try:
			dialog.ShowModal()
		finally:
			dialog.Destroy()

	def _markChatRead(self, chat: dict) -> None:
		last = (chat.get("last") or {}).get("id", 0)
		self.session.markRead(chat["id"], last)
		self.store.readInbox(chat["id"], last)
		self.refreshChats()
		# Translators: Said after marking a chat as read.
		ui.message(_("Marked as read"))

	def _markAllRead(self) -> None:
		chats = [
			c
			for c in self.store.ordered(False) + self.store.ordered(True)
			if c.get("unread") or c.get("mentions")
		]
		for chat in chats:
			self._markChatReadQuietly(chat)
		self.refreshChats()
		# Translators: Said after marking all chats as read, with how many had unread messages.
		ui.message(_("{count} chats marked as read").format(count=len(chats)))

	def _markChatReadQuietly(self, chat: dict) -> None:
		last = (chat.get("last") or {}).get("id", 0)
		self.session.markRead(chat["id"], last)
		self.store.readInbox(chat["id"], last)

	def _clearHistory(self, chat: dict) -> None:
		if not askYesNo(
			self,
			# Translators: Asked before clearing a chat's history.
			_(
				"Clear all messages in {chat}? They are deleted for you only, and cannot be brought back."
			).format(chat=chat.get("title", "")),
			# Translators: The title of the question before clearing a chat's history.
			_("Clear history"),
		):
			return

		def done(result: object) -> None:
			chat["last"] = None
			chat["unread"] = 0
			if self.chat is not None and self.chat["id"] == chat["id"]:
				self._messages = []
				self._showMessages()
			self.refreshChats()
			sounds.play(sounds.DISCARD)
			# Translators: Said after a chat's history was cleared.
			ui.message(_("History cleared"))

		self.session.clearHistory(chat["id"], done, self._showError)

	def _autoDelete(self, chat: dict) -> None:
		periods = [
			# Translators: A choice of how long before messages disappear: never.
			(0, _("Off")),
			# Translators: A choice of how long before messages disappear.
			(86400, _("After 1 day")),
			# Translators: A choice of how long before messages disappear.
			(7 * 86400, _("After 1 week")),
			# Translators: A choice of how long before messages disappear.
			(31 * 86400, _("After 1 month")),
		]
		dialog = wx.SingleChoiceDialog(
			self,
			# Translators: The question when choosing how long messages stay in a chat.
			_("New messages in {chat} disappear:").format(chat=chat.get("title", "")),
			# Translators: The title of the window that sets a chat's auto-delete time.
			_("Auto-delete messages"),
			[label for seconds, label in periods],
		)
		try:
			if dialog.ShowModal() != wx.ID_OK:
				return
			seconds, label = periods[dialog.GetSelection()]
		finally:
			dialog.Destroy()

		def done(result: object) -> None:
			# Translators: Said after setting how long messages stay in a chat, such as "Auto-delete: After 1 day".
			ui.message(_("Auto-delete: {period}").format(period=label))

		self.session.setAutoDelete(chat["id"], seconds, done, self._showError)

	def _markChatUnread(self, chat: dict) -> None:
		def done(result: object) -> None:
			chat["markedUnread"] = True
			self.refreshChats()
			# Translators: Said after marking a chat as unread.
			ui.message(_("Marked as unread"))

		self.session.markUnread(chat["id"], done, self._showError)

	def _toggleChatPin(self, chat: dict) -> None:
		pinned = not chat.get("pinned")

		def done(result: object) -> None:
			chat["pinned"] = pinned
			self.refreshChats()
			# Translators: Said after pinning or unpinning a chat.
			ui.message(_("Pinned") if pinned else _("Unpinned"))

		self.session.setPinned(chat["id"], pinned, done, self._showError)

	def _toggleMute(self, chat: dict) -> None:
		muted = not chat.get("muted")

		def done(result: object) -> None:
			chat["muted"] = muted
			self.refreshChats()
			# Translators: Said after turning a chat's notifications off or on.
			ui.message(_("Muted") if muted else _("Unmuted"))

		self.session.setMuted(chat["id"], muted, done, self._showError)

	def _toggleArchive(self, chat: dict) -> None:
		archived = not chat.get("archived")

		def done(result: object) -> None:
			chat["archived"] = archived
			self.refreshChats()
			# Translators: Said after moving a chat to or from the archive.
			ui.message(_("Archived") if archived else _("Unarchived"))

		self.session.setArchived(chat["id"], archived, done, self._showError)

	def _block(self, chat: dict) -> None:
		if not askYesNo(
			self,
			# Translators: Asked before blocking someone. {name} is who.
			_("Block {name}? They will not be able to write to you or call you.").format(
				name=chat.get("title", "")
			),
			# Translators: The title of the question before blocking someone.
			_("Block"),
		):
			return

		def done(result: object) -> None:
			# Translators: Said after blocking someone.
			ui.message(_("Blocked"))

		self.session.setBlocked(chat["id"], True, done, self._showError)

	def _deleteChat(self, chat: dict) -> None:
		if chat.get("kind") in ("group", "channel"):
			# Translators: Asked before leaving a group or channel. {name} is its name.
			question = _("Leave {name}?").format(name=chat.get("title", ""))
		else:
			# Translators: Asked before deleting a chat. {name} is its name.
			question = _("Delete the chat with {name}? Its messages are deleted for you.").format(
				name=chat.get("title", "")
			)
		# Translators: The title of the question before leaving or deleting a chat.
		if not askYesNo(self, question, _("Delete chat")):
			return

		def done(result: object) -> None:
			self.store.remove(chat["id"])
			if self.chat and self.chat["id"] == chat["id"]:
				self.closeChat()
			self.refreshChats()
			sounds.play(sounds.DISCARD)
			# Translators: Said after leaving or deleting a chat.
			ui.message(_("Done"))

		self.session.deleteChat(chat["id"], done, self._showError)

	def _join(self, chat: dict) -> None:
		def joined(result: dict) -> None:
			chat.update(result)
			chat["joined"] = True
			self.store.add(chat)
			self._updateCompose()
			self.refreshChats()
			# Translators: Said after joining a group or channel.
			ui.message(_("Joined"))

		if chat.get("invite"):
			self.session.joinInvite(
				chat["invite"], lambda result: self.openChat(self.store.add(result)), self._showError
			)
		else:
			self.session.join(chat["id"], joined, self._showError)

	def _newChat(self) -> None:
		chats = self.store.ordered(False) + self.store.ordered(True)
		dialog = NewChatDialog(
			self, chats, self.session.searchPeople, self.session.resolve, self.session.contacts
		)
		chosen = dialog.chosen if dialog.ShowModal() == wx.ID_OK else None
		dialog.Destroy()
		if chosen is not None:
			self._openFound(chosen)

	def _openFound(self, found: dict) -> None:
		"""Open a chat found by search or a link: the one in the list, or a new one."""
		if found.get("invite"):
			question = _(
				# Translators: Asked before joining a group or channel from its invite link.
				"Join {name}? It has {count} members."
			).format(name=found.get("title", ""), count=found.get("members") or 0)
			# Translators: The title of the question before joining from an invite link.
			if askYesNo(self, question, _("Join"), warning=False):
				self._join(found)
			return
		known = self.store.get(found["id"])
		if known is not None:
			self.openChat(known)
			return
		self.session.openChat(found["id"], lambda chat: self.openChat({**found, **chat}), self._showError)

	def _callHistory(self) -> None:
		"""The last calls, newest first: call back, or write to the person."""

		def got(calls: list[dict]) -> None:
			now = time.time()

			def line(call: dict) -> str:
				if call["missed"]:
					# Translators: In the list of calls: a call the user did not answer, or that was not answered.
					kind = _("missed") if not call["outgoing"] else _("not answered")
				elif call["outgoing"]:
					# Translators: In the list of calls: a call the user made, with how long it lasted.
					kind = _("outgoing, {duration}").format(duration=messageText.duration(call["duration"]))
				else:
					# Translators: In the list of calls: a call the user got, with how long it lasted.
					kind = _("incoming, {duration}").format(duration=messageText.duration(call["duration"]))
				return f"{call['name']}, {kind}, {messageText.timeText(call['date'], now)}"

			def callBack(index: int) -> bool:
				call = calls[index]
				self.plugin.calls.startCall({"id": call["userId"], "title": call["name"], "kind": "user"})
				return False

			def write(index: int) -> bool:
				self.session.openChat(calls[index]["userId"], self.openChat, self._showError)
				return False

			ListDialog(
				self,
				# Translators: The title of the list of calls.
				_("Calls"),
				# Translators: The label of the list of calls, newest first.
				_("&Calls, newest first:"),
				# Translators: Shown when the user has made or got no calls.
				[line(c) for c in calls] or [_("No calls")],
				[
					# Translators: A button in the list of calls: calls the person again.
					(_("&Call back"), callBack),
					# Translators: A button in the list of calls: opens the chat with the person.
					(_("&Message"), write),
				]
				if calls
				else [],
			).ShowModal()

		self.session.callHistory(got, self._showError)

	# Settings ---------------------------------------------------------------------------------------------

	def _openSetting(self) -> None:
		index = self.settingsList.GetSelection()
		if 0 <= index < len(self._settingsItems):
			self._settingsItems[index][1]()

	def _editProfile(self) -> None:
		def got(profile: dict) -> None:
			dialog = ProfileDialog(self, profile)
			if dialog.ShowModal() == wx.ID_OK:
				after = {**profile, **dialog.values()}

				def saved(result: object) -> None:
					# Translators: Said after the user's profile was saved.
					ui.message(_("Profile saved"))

				self.session.saveProfile(profile, after, saved, self._showError)
			dialog.Destroy()

		self.session.profile(got, self._showError)

	def _editPrivacy(self) -> None:
		# Translators: Said while the privacy settings load.
		ui.message(_("Loading…"))

		def got(values: dict) -> None:
			dialog = PrivacyDialog(self, values)
			if dialog.ShowModal() == wx.ID_OK and (changes := dialog.changes()):

				def saved(result: object) -> None:
					# Translators: Said after privacy settings were saved.
					ui.message(_("Privacy saved"))

				self.session.setPrivacy(changes, saved, self._showError)
			dialog.Destroy()

		self.session.privacy(got, self._showError)

	def _editAccountSettings(self) -> None:
		# Translators: Said while the account settings load.
		ui.message(_("Loading…"))

		def got(values: dict) -> None:
			dialog = AccountSettingsDialog(self, values)
			if dialog.ShowModal() == wx.ID_OK:

				def saved(result: object) -> None:
					# Translators: Said after the account settings were saved.
					ui.message(_("Settings saved"))

				self.session.saveAccountSettings(values, dialog.values(), saved, self._showError)
			dialog.Destroy()

		self.session.accountSettings(got, self._showError)

	def _showDevices(self) -> None:
		def got(devices: list[dict]) -> None:
			now = time.time()
			others = [d for d in devices if not d["current"]]
			ordered = [d for d in devices if d["current"]] + others

			def end(index: int) -> bool:
				device = ordered[index]
				if device["current"]:
					# Translators: Said when the user tries to log out this device from the devices list.
					ui.message(_("This is this computer. Use Log out of Telegram here instead."))
					return True
				if not askYesNo(
					self,
					# Translators: Asked before logging out another device. {device} describes it.
					_("Log out {device}?").format(device=device["name"]),
					# Translators: The title of the question before logging out another device.
					_("Log out device"),
				):
					return True
				# Translators: Said after logging out another device.
				said = _("Logged out")
				self.session.endDevice(device["hash"], lambda result: ui.message(said), self._showError)
				return False

			ListDialog(
				self,
				# Translators: The title of the list of devices where the account is logged in.
				_("Devices"),
				# Translators: The label of the list of devices where the account is logged in.
				_("&Logged in on:"),
				[messageText.deviceLine(d, now) for d in ordered],
				# Translators: The button that logs out the chosen device.
				[(_("Log &out this device"), end)],
			).ShowModal()

		self.session.devices(got, self._showError)

	def _showBlocked(self) -> None:
		def got(people: list[dict]) -> None:
			def unblock(index: int) -> None:
				# Translators: Said after unblocking someone.
				said = _("Unblocked")
				self.session.setBlocked(
					people[index]["id"], False, lambda result: ui.message(said), self._showError
				)

			ListDialog(
				self,
				# Translators: The title of the list of blocked people.
				_("Blocked"),
				# Translators: The label of the list of blocked people and bots.
				_("&Blocked people and bots:"),
				# Translators: Shown when nobody is blocked.
				[p["title"] for p in people] or [_("Nobody is blocked")],
				# Translators: The button that unblocks the chosen person.
				[(_("&Unblock"), unblock)] if people else [],
			).ShowModal()

		self.session.blockedPeople(got, self._showError)

	def _showShortcuts(self) -> None:
		# Translators: The title of the window listing the keyboard shortcuts.
		TextDialog(self, _("Keyboard shortcuts"), shortcuts.shortcutsText()).ShowModal()

	def onCallChanged(self, call: dict | None, connectedAt: float | None) -> None:
		"""The call bar above the sections: shown during a call, hidden when there is none."""
		if not call:
			if self.callPanel.IsShown():
				self.callPanel.Hide()
				self.Layout()
			return
		from .callWindow import callStatus

		plugin = self.plugin
		self.callText.SetLabel(callStatus(call, connectedAt))
		if self._callTimer is None:
			# Keeps the call's length up to date beside the buttons.
			self._callTimer = wx.CallLater(1000, self._callTick)
		self.returnToCallButton.SetLabel(
			# Translators: A button in the Telegram window during a call: shows the call's window again.
			gestureKeys.withKey(_("Return to call"), gestureKeys.scriptKey(plugin, "answerCall"))
		)
		muteKey = gestureKeys.scriptKey(plugin, "toggleCallMute")
		self.callMuteButton.SetLabel(
			# Translators: A button in the Telegram window during a call: turns the microphone back on.
			gestureKeys.withKey(_("Turn microphone on"), muteKey)
			if call.get("muted")
			# Translators: A button in the Telegram window during a call: turns the microphone off.
			else gestureKeys.withKey(_("Mute microphone"), muteKey)
		)
		self.callMuteButton.Show(bool(call.get("connected")))
		if not self.callPanel.IsShown():
			self.callPanel.Show()
		self.callPanel.Layout()
		self.Layout()

	def _callTick(self) -> None:
		self._callTimer = None
		if not self:
			return
		calls = self.plugin.calls
		if calls.active:
			self.onCallChanged(calls.call, calls.connectedAt)
		else:
			self.onCallChanged(None, None)

	def _accounts(self) -> None:
		"""The Telegram accounts logged in here: switch to one, or add one more."""
		plugin = self.plugin
		accounts = [a for a in plugin.accounts if a.hasLogin]
		lines = []
		for account in accounts:
			name = account.name or account.dataPath
			if account is plugin.account:
				# Translators: The account the window shows, in the list of accounts.
				name = _("{account}, open now").format(account=name)
			elif not account.connected:
				# Translators: An account not connected yet, in the list of accounts.
				name = _("{account}, connecting").format(account=name)
			lines.append(name)

		# Switching closes this window, so it waits until the list is closed.
		chosen: list = []

		def switch(index: int) -> None:
			chosen.append(lambda: plugin.switchAccount(accounts[index]))

		def add(index: int) -> None:
			chosen.append(plugin.addAccount)

		ListDialog(
			self,
			# Translators: The title of the list of Telegram accounts.
			_("Accounts"),
			# Translators: The label of the list of Telegram accounts; new messages arrive on all of them.
			_("&Accounts (new messages and calls come on all of them):"),
			lines,
			# Translators: The buttons of the list of accounts.
			[(_("&Switch to it"), switch), (_("A&dd an account"), add)],
		).ShowModal()
		for action in chosen:
			action()

	def _logOut(self) -> None:
		if askYesNo(
			self,
			# Translators: Asked before logging out of Telegram on this computer.
			_("Log out of Telegram on this computer? You will need a new login code to come back."),
			# Translators: The title of the question before logging out.
			_("Log out"),
		):
			self.plugin.logOut()

	# Errors -----------------------------------------------------------------------------------------------

	def _showError(self, error: TelegramError) -> None:
		if error.code == "unknown":
			log.error(f"Telegram Access: {error.detail}")
		ui.message(messageText.errorText(error.code, error.detail))

	# Keys -------------------------------------------------------------------------------------------------

	def _focusInConversation(self) -> bool:
		focus = wx.Window.FindFocus()
		while focus is not None:
			if focus is self.conversationPanel:
				return True
			focus = focus.GetParent()
		return False

	def _onCharHook(self, evt: wx.KeyEvent) -> None:
		key = evt.GetKeyCode()
		modifiers = evt.GetModifiers()
		if volumes.handleKey(key, modifiers, self.voice.setVolume):
			return
		focus = wx.Window.FindFocus()
		chatOpen = self.chat is not None and self.conversationPanel.IsShown()
		inConversation = self._focusInConversation()
		if key == wx.WXK_ESCAPE and not modifiers:
			if focus is self.composeBox and self.suggestions.isOpen:
				self.suggestions.close(announce=True)
			elif focus is self.messageList and self._picked:
				self._picked.clear()
				self._showMessages()
				# Translators: Said after Escape cleared the messages selected with Space.
				ui.message(_("Selection cleared"))
			elif self.voice.hasRecording:
				self.voice.discard()
			elif inConversation and (self._editing or self._replyTo):
				self._cancelReplyOrEdit()
			elif chatOpen and self._back():
				pass
			elif chatOpen:
				self.closeChat()
			else:
				self.Close()
			return
		if modifiers == wx.MOD_CONTROL:
			if key == ord("W"):
				if chatOpen:
					self.closeChat()
				else:
					# Translators: Said when Ctrl+W is pressed while no chat is open.
					ui.message(_("No chat open"))
				return
			if ord("1") <= key <= ord(str(len(SECTIONS))):
				self.showTab(key - ord("1"))
				return
			if key == ord("N"):
				self._newChat()
				return
			if key == ord("/"):
				self._showShortcuts()
				return
			if key == ord("J"):
				ui.message(transfers.current.statusText())
				return
			if key == wx.WXK_TAB:
				if chatOpen:
					self._switchChat(1)
				else:
					self.showTab((self.tabs.GetSelection() + 1) % len(SECTIONS))
				return
			if key == ord("C") and focus is self.messageList and self.view == "messages":
				self._copy()
				return
			if key == ord("S") and chatOpen:
				self.voice.nextSpeed()
				return
			if key == ord("F") and chatOpen and self.view == "messages":
				self._searchMessages()
				return
			if key == ord("T") and focus is self.composeBox:
				self.translation.myText()
				return
			if key == ord("T") and focus is self.messageList and self.view == "messages":
				message = self._selectedMessage()
				if message is not None:
					self.translation.message(message)
				return
			if key == ord("R") and chatOpen:
				self.voice.record()
				return
			if key == ord("D") and self.voice.discard():
				return
		if modifiers == wx.MOD_CONTROL | wx.MOD_SHIFT and key == ord("F"):
			self._searchEverywhere()
			return
		if modifiers == wx.MOD_CONTROL | wx.MOD_SHIFT and key == ord("C"):
			chat = self.chat if chatOpen else self._selectedChat()
			if chat is not None:
				self.plugin.calls.startCall(chat)
			return
		if modifiers == wx.MOD_CONTROL | wx.MOD_SHIFT and key == ord("A"):
			self._accounts()
			return
		if modifiers == wx.MOD_CONTROL | wx.MOD_SHIFT and key == ord("N"):
			self.groups.newGroup()
			return
		if (
			modifiers == wx.MOD_CONTROL | wx.MOD_SHIFT
			and chatOpen
			and focus is not self.composeBox
			and key in (ord("M"), ord("Y"))
		):
			self.extras.nextUnread(reactions=key == ord("Y"))
			return
		if modifiers == wx.MOD_CONTROL | wx.MOD_SHIFT and chatOpen:
			if key == ord("R"):
				self.voice.send()
				return
			if key == ord("D"):
				self.voice.pauseRecording()
				return
		if modifiers == wx.MOD_CONTROL | wx.MOD_SHIFT and key == wx.WXK_TAB:
			if chatOpen:
				self._switchChat(-1)
			else:
				self.showTab((self.tabs.GetSelection() - 1) % len(SECTIONS))
			return
		if modifiers == wx.MOD_ALT | wx.MOD_SHIFT and ord("1") <= key <= ord("9"):
			if key - ord("1") < self.filterChoice.GetCount():
				self._setFilter(key - ord("1"))
			else:
				# Translators: Said by Alt+Shift+7 to 9 when the user has fewer Telegram folders.
				ui.message(_("No such folder"))
			return
		if modifiers == wx.MOD_ALT and self._altKey(key, chatOpen, focus):
			return
		if focus is self.composeBox and (modifiers, key) in FORMAT_KEYS:
			self._format(*FORMAT_KEYS[(modifiers, key)])
			return
		if focus is self.composeBox and not modifiers and self.suggestions.handlesKey(key):
			self.suggestions.move(key)
			return
		if focus is self.composeBox:
			if key in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
				if modifiers == wx.MOD_CONTROL | wx.MOD_SHIFT:
					self._sendText(silent=True)
					return
				if modifiers == wx.MOD_CONTROL | wx.MOD_ALT:
					self.extras.schedule()
					return
				if modifiers == wx.MOD_SHIFT:
					self.composeBox.WriteText("\n")
					return
				if not modifiers:
					self._sendText()
					return
			if (
				key == wx.WXK_UP
				and not modifiers
				and not self.composeBox.GetValue()
				and self._editing is None
			):
				self._editLastMessage()
				return
		if key in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) and not modifiers:
			if focus in (self.chatList, self.archivedList):
				self._openSelectedChat()
				return
			if focus is self.messageList:
				self._activateMessage()
				return
			if focus is self.sectionList:
				self.showTab(self.sectionList.GetSelection())
				return
			if focus is self.settingsList:
				self._openSetting()
				return
			if focus is self.stories.list:
				self.stories.openSelected()
				return
		if key == wx.WXK_DELETE and not modifiers:
			if focus in (self.chatList, self.archivedList):
				chat = self._selectedChat()
				if chat is not None:
					self._deleteChat(chat)
				return
			if focus is self.messageList and self.view == "messages":
				self._delete()
				return
		evt.Skip()

	def _altKey(self, key: int, chatOpen: bool, focus: wx.Window | None) -> bool:
		"""Alt with a letter or digit, as in WhatsApp Access. Whether the key was used."""
		onMessage = focus is self.messageList and self.view == "messages"
		if key == ord("S"):
			self.showTab(0)
			self.searchBox.SetFocus()
			return True
		if key == ord("U"):
			self._nextUnread()
			return True
		if not chatOpen:
			return False
		if key == ord("1"):
			self.messageList.SetFocus()
			return True
		if key == ord("2"):
			index = self._firstUnreadIndex
			if 0 <= index < len(self._messages):
				self.messageList.SetSelection(index)
				self.messageList.SetFocus()
			else:
				# Translators: Said by Alt+2 when the open chat had no unread messages.
				ui.message(_("No unread messages"))
			return True
		if key == ord("3"):
			self._focusedChatList()[0].SetFocus()
			return True
		if key == ord("4") and self.view == "messages":
			self.extras.pinned()
			return True
		if key == ord("E"):
			(self.composeBox if self.composeBox.IsShown() else self.cannotSendBox).SetFocus()
			return True
		if key == ord("T"):
			chat = self.chat or {}
			presence = messageText.presenceText(chat, messageText.typingText(list(self._typing)))
			ui.message(presence or chat.get("title", ""))
			return True
		if key == ord("A"):
			self.media.attachMenu()
			return True
		if not onMessage:
			return False
		actions = {
			ord("R"): self._startReply,
			ord("Y"): self._react,
			ord("F"): self._forward,
			ord("C"): self._readText,
			ord("D"): self._download,
			ord("L"): self._openLink,
			ord("B"): self._pressButton,
			ord("O"): self._openComments,
			ord("Q"): self.extras.replied,
			ord("P"): self.media.photoText,
			ord("V"): self.media.voiceText,
			ord("M"): self._saveToSaved,
			ord("K"): self._copyLink,
		}
		action = actions.get(key)
		if action is None:
			return False
		action()
		return True

	# The window -------------------------------------------------------------------------------------------

	def _onActivate(self, evt: wx.ActivateEvent) -> None:
		evt.Skip()
		if evt.GetActive():
			wx.CallAfter(self._markSeen)

	def _onClose(self, evt: wx.CloseEvent) -> None:
		self.extras.keepDraft(self.chat, self.thread)
		self.voice.close()
		for timer in (self._refreshTimer, self._typingTimer, self._topicsTimer, self._callTimer):
			if timer is not None:
				timer.Stop()
		self.plugin.windowClosed()
		self.Destroy()

	def bringToFront(self) -> None:
		companion.bringForward(self)
		if self.chat is not None:
			self.messageList.SetFocus()
		else:
			self._focusedChatList()[0].SetFocus()
