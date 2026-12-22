# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""The Stories section (Ctrl+2), as WhatsApp Access's Status: the people and channels with stories, new ones
first. Enter lists someone's stories; Enter on a story opens its photo or video in the usual program, reads its
caption, and marks it seen. A photo can be posted as a story for 24 hours.
"""

import os
import time
from typing import TYPE_CHECKING

import ui
import wx

from . import dataFolder, fileSafety, messageText
from .dialogs import ListDialog
from .localization import gettext as _

if TYPE_CHECKING:
	from .chatWindow import ChatWindow

AUDIENCES = ("contacts", "closeFriends", "everybody")


def storyLine(story: dict, now: float) -> str:
	if story["kind"] == "video":
		# Translators: A video story and how long it is.
		kind = _("Video, {duration}").format(duration=messageText.duration(story["duration"]))
	elif story["kind"] == "photo":
		# Translators: A photo story.
		kind = _("Photo")
	else:
		# Translators: A story whose kind is not known until it is opened.
		kind = _("Story")
	parts = [kind]
	if story["caption"]:
		parts.append(story["caption"])
	if story["date"]:
		parts.append(messageText.timeText(story["date"], now))
	if not story["seen"]:
		# Translators: Said of a story the user has not seen yet.
		parts.append(_("new"))
	return ", ".join(parts)


def peerLine(peer: dict) -> str:
	count = len(peer["stories"])
	if peer["unseen"]:
		# Translators: Someone with stories, with how many are new, such as "Budi, 2 new of 3".
		return _("{name}, {new} new of {count}").format(name=peer["name"], new=peer["unseen"], count=count)
	# Translators: Someone with stories, all seen, with how many, such as "Budi, 3 stories".
	return _("{name}, {count} stories").format(name=peer["name"], count=count)


class StoriesSection:
	def __init__(self, window: "ChatWindow", panel: wx.Panel) -> None:
		self.window = window
		self.peers: list[dict] = []
		sizer = wx.BoxSizer(wx.VERTICAL)
		# Translators: The label of the list of people and channels with stories.
		sizer.Add(wx.StaticText(panel, label=_("&Stories, new first:")))
		self.list = wx.ListBox(panel, style=wx.LB_SINGLE)
		self.list.Bind(wx.EVT_LISTBOX_DCLICK, lambda evt: self.openSelected())
		sizer.Add(self.list, 1, wx.EXPAND | wx.BOTTOM, 6)
		buttons = wx.BoxSizer(wx.HORIZONTAL)
		# Translators: A button in the Stories section: posts a photo as the user's story.
		postButton = wx.Button(panel, label=_("&Post a photo story…"))
		postButton.Bind(wx.EVT_BUTTON, lambda evt: self.post())
		buttons.Add(postButton, 0, wx.RIGHT, 6)
		# Translators: A button in the Stories section: loads the stories again.
		refreshButton = wx.Button(panel, label=_("&Refresh"))
		refreshButton.Bind(wx.EVT_BUTTON, lambda evt: self.load())
		buttons.Add(refreshButton)
		sizer.Add(buttons)
		panel.SetSizer(sizer)
		# Translators: Shown in the Stories section before it is opened.
		self.list.Set([_("Loading…")])

	@property
	def session(self):
		return self.window.session

	def load(self) -> None:
		def got(peers: list[dict]) -> None:
			if not self.window:
				return
			self.peers = peers
			# Translators: Shown when nobody the user follows has stories now.
			self.list.Set([peerLine(p) for p in peers] or [_("No stories now")])
			self.list.SetSelection(0)

		self.session.stories(got, self.window._showError)

	def openSelected(self) -> None:
		index = self.list.GetSelection()
		if not 0 <= index < len(self.peers):
			return
		peer = self.peers[index]
		now = time.time()

		def openStory(storyIndex: int) -> bool:
			self._open(peer, peer["stories"][storyIndex])
			return True

		ListDialog(
			self.window,
			# Translators: The title of the list of someone's stories.
			_("Stories of {name}").format(name=peer["name"]),
			# Translators: The label of the list of someone's stories, oldest first.
			_("&Stories, oldest first:"),
			[storyLine(s, now) for s in peer["stories"]],
			# Translators: The button that opens the chosen story.
			[(_("&Open"), openStory)],
		).ShowModal()
		self.load()

	def _open(self, peer: dict, story: dict) -> None:
		folder = os.path.join(dataFolder.downloadsPath(self.window.plugin.dataPath), "stories")
		if story["caption"]:
			ui.message(story["caption"])
		else:
			# Translators: Said while a story downloads, before it opens.
			ui.message(_("Opening…"))

		def got(path: str) -> None:
			story["seen"] = True
			fileSafety.markFromInternet(path)
			if fileSafety.isSafeToOpen(path):
				os.startfile(path)

		self.session.downloadStory(
			peer["peerId"], story["id"], folder, *self.window.track(peer["name"], False, got)
		)

	def post(self) -> None:
		window = self.window
		with wx.FileDialog(
			window,
			# Translators: The title of the window that chooses a photo to post as a story.
			_("Choose a photo for your story"),
			# Translators: The kind of file chosen for a story.
			wildcard=_("Photos") + " (*.jpg;*.jpeg;*.png)|*.jpg;*.jpeg;*.png",
			style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
		) as dialog:
			if dialog.ShowModal() != wx.ID_OK:
				return
			path = dialog.GetPath()
		details = _askStoryDetails(window)
		if details is None:
			return
		caption, audience = details

		def posted(result: object) -> None:
			# Translators: Said after the user's story was posted.
			ui.message(_("Story posted for 24 hours"))
			self.load()

		# Translators: Said while a story is being posted.
		ui.message(_("Posting…"))
		self.session.postStory(path, caption, audience, posted, window._showError)


def _askStoryDetails(parent: wx.Window) -> tuple[str, str] | None:
	dialog = wx.Dialog(
		parent,
		# Translators: The title of the window with a new story's caption and who sees it.
		title=_("Your story"),
	)
	sizer = wx.BoxSizer(wx.VERTICAL)
	# Translators: The label of the box with a story's caption.
	sizer.Add(wx.StaticText(dialog, label=_("&Caption (optional):")), 0, wx.LEFT | wx.TOP, 10)
	captionBox = wx.TextCtrl(dialog, style=wx.TE_MULTILINE, size=(420, 70))
	sizer.Add(captionBox, 0, wx.ALL, 10)
	# Translators: The label of the choice of who sees a story.
	sizer.Add(wx.StaticText(dialog, label=_("&Who sees it:")), 0, wx.LEFT, 10)
	audienceChoice = wx.Choice(
		dialog,
		choices=[
			# Translators: Who sees a story.
			_("My contacts"),
			# Translators: Who sees a story.
			_("Close friends"),
			# Translators: Who sees a story.
			_("Everybody"),
		],
	)
	audienceChoice.SetSelection(0)
	sizer.Add(audienceChoice, 0, wx.ALL, 10)
	buttons = dialog.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
	# Translators: The button that posts the story.
	dialog.FindWindowById(wx.ID_OK).SetLabel(_("&Post"))
	# Translators: The button that closes a window without doing anything.
	dialog.FindWindowById(wx.ID_CANCEL).SetLabel(_("Cancel"))
	sizer.Add(buttons, 0, wx.ALL, 10)
	dialog.SetSizerAndFit(sizer)
	dialog.CentreOnScreen()
	captionBox.SetFocus()
	try:
		if dialog.ShowModal() != wx.ID_OK:
			return None
		return captionBox.GetValue().strip(), AUDIENCES[audienceChoice.GetSelection()]
	finally:
		dialog.Destroy()
