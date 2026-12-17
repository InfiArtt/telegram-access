# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""What can be sent besides text, from the Attach menu (Alt+A): files, a contact, a poll, a sticker or a GIF.
Also the contacts list, and reading the text in a photo with Windows' own OCR (Alt+P), as NVDA's own OCR does.
"""

import ctypes
import io
from typing import TYPE_CHECKING

import ui
import wx
from logHandler import log

from . import messageText, sounds
from .dialogs import ListDialog, TextDialog
from .localization import gettext as _
from .questions import askYesNo

if TYPE_CHECKING:
	from .chatWindow import ChatWindow

# A poll has 2 to 10 answers in Telegram's apps.
POLL_MIN_OPTIONS = 2
POLL_MAX_OPTIONS = 10


class PollMakerDialog(wx.Dialog):
	"""A new poll: the question, the answers one per line, and how people vote."""

	def __init__(self, parent: wx.Window) -> None:
		# Translators: The title of the window that makes a poll to send.
		super().__init__(parent, title=_("New poll"))
		sizer = wx.BoxSizer(wx.VERTICAL)
		# Translators: The label of the box with a new poll's question.
		sizer.Add(wx.StaticText(self, label=_("&Question:")), 0, wx.LEFT | wx.TOP, 10)
		self.questionBox = wx.TextCtrl(self, size=(440, -1))
		sizer.Add(self.questionBox, 0, wx.ALL, 10)
		# Translators: The label of the box with a new poll's answers, one on each line.
		sizer.Add(wx.StaticText(self, label=_("&Answers, one on each line (2 to 10):")), 0, wx.LEFT, 10)
		self.optionsBox = wx.TextCtrl(self, style=wx.TE_MULTILINE, size=(440, 140))
		sizer.Add(self.optionsBox, 0, wx.ALL, 10)
		# Translators: A setting of a new poll: nobody sees who voted for what.
		self.anonymousCheck = wx.CheckBox(self, label=_("A&nonymous: nobody sees who voted for what"))
		self.anonymousCheck.SetValue(True)
		sizer.Add(self.anonymousCheck, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
		# Translators: A setting of a new poll: people may choose more than one answer.
		self.multipleCheck = wx.CheckBox(self, label=_("&More than one answer can be chosen"))
		sizer.Add(self.multipleCheck, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
		# Translators: A setting of a new poll: it is a quiz with one right answer.
		self.quizCheck = wx.CheckBox(self, label=_("&Quiz: one answer is right"))
		sizer.Add(self.quizCheck, 0, wx.LEFT | wx.RIGHT, 10)
		# Translators: The label of the box with the number of a quiz's right answer.
		sizer.Add(wx.StaticText(self, label=_("Number of the &right answer (for a quiz):")), 0, wx.ALL, 10)
		self.correctBox = wx.SpinCtrl(self, min=1, max=POLL_MAX_OPTIONS, initial=1)
		sizer.Add(self.correctBox, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
		buttons = self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
		# Translators: The button that sends the new poll.
		self.FindWindowById(wx.ID_OK).SetLabel(_("&Send poll"))
		# Translators: The button that closes a window without doing anything.
		self.FindWindowById(wx.ID_CANCEL).SetLabel(_("Cancel"))
		self.Bind(wx.EVT_BUTTON, self._onOk, id=wx.ID_OK)
		sizer.Add(buttons, 0, wx.ALL, 10)
		self.SetSizerAndFit(sizer)
		self.CentreOnScreen()
		self.questionBox.SetFocus()

	@property
	def options(self) -> list[str]:
		return [line.strip() for line in self.optionsBox.GetValue().splitlines() if line.strip()]

	def _onOk(self, evt: wx.CommandEvent) -> None:
		if not self.questionBox.GetValue().strip():
			# Translators: Said when a new poll has no question.
			ui.message(_("Write the question first."))
			self.questionBox.SetFocus()
			return
		if not POLL_MIN_OPTIONS <= len(self.options) <= POLL_MAX_OPTIONS:
			# Translators: Said when a new poll has too few or too many answers.
			ui.message(_("Write 2 to 10 answers, one on each line."))
			self.optionsBox.SetFocus()
			return
		if self.quizCheck.GetValue() and self.correctBox.GetValue() > len(self.options):
			# Translators: Said when the right answer of a quiz is not one of its answers.
			ui.message(_("The right answer's number is more than the answers."))
			self.correctBox.SetFocus()
			return
		evt.Skip()

	def poll(self) -> dict:
		quiz = self.quizCheck.GetValue()
		return {
			"question": self.questionBox.GetValue().strip(),
			"options": self.options,
			"anonymous": self.anonymousCheck.GetValue(),
			"multiple": self.multipleCheck.GetValue(),
			"correct": self.correctBox.GetValue() - 1 if quiz else None,
		}


def _phoneDialog(parent: wx.Window) -> tuple[str, str, str] | None:
	dialog = wx.Dialog(
		parent,
		# Translators: The title of the window that saves a new contact.
		title=_("Add a contact"),
	)
	sizer = wx.BoxSizer(wx.VERTICAL)
	boxes = []
	for label in (
		# Translators: The label of a new contact's first name.
		_("&First name:"),
		# Translators: The label of a new contact's last name.
		_("&Last name (optional):"),
		# Translators: The label of a new contact's phone number.
		_("&Phone number, with the country code, such as +62 812 3456 7890:"),
	):
		sizer.Add(wx.StaticText(dialog, label=label), 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
		box = wx.TextCtrl(dialog, size=(380, -1))
		sizer.Add(box, 0, wx.LEFT | wx.RIGHT, 10)
		boxes.append(box)
	buttons = dialog.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
	# Translators: The button that saves the new contact.
	dialog.FindWindowById(wx.ID_OK).SetLabel(_("&Save"))
	# Translators: The button that closes a window without doing anything.
	dialog.FindWindowById(wx.ID_CANCEL).SetLabel(_("Cancel"))
	sizer.Add(buttons, 0, wx.ALL, 10)
	dialog.SetSizerAndFit(sizer)
	dialog.CentreOnScreen()
	boxes[0].SetFocus()
	try:
		if dialog.ShowModal() != wx.ID_OK:
			return None
		first, last, phone = (box.GetValue().strip() for box in boxes)
		if not first or not phone:
			return None
		return first, last, phone
	finally:
		dialog.Destroy()


class Media:
	def __init__(self, window: "ChatWindow") -> None:
		self.window = window

	@property
	def session(self):
		return self.window.session

	def _target(self) -> tuple[int, int | None, dict | None] | None:
		"""Where something sent now goes: the chat, the message replied to, and the topic or comments."""
		window = self.window
		if window.chat is None or not window.composeBox.IsShown():
			return None
		replyTo = window._replyTo
		window._cancelReplyOrEdit(quiet=True)
		return (
			replyTo["chatId"] if replyTo else window.chat["id"],
			replyTo["id"] if replyTo else None,
			window.thread,
		)

	def _sent(self, chat: dict | None, thread: dict | None):
		window = self.window

		def sent(message: dict) -> None:
			message["justSent"] = True
			sounds.play(sounds.SENT)
			if window and window.chat is chat and window.thread == thread:
				window._addMessage(message)
				window.messageList.SetSelection(len(window._messages) - 1)

		return sent

	def attachMenu(self) -> None:
		"""Alt+A, or the Attach button: what to send."""
		window = self.window
		if window.chat is None or not window.composeBox.IsShown():
			return
		menu = wx.Menu()
		for label, action in (
			# Translators: An item of the Attach menu: photos, videos, documents and other files.
			(_("&Files: photos, videos, documents…"), window._attach),
			# Translators: An item of the Attach menu: one of the user's contacts.
			(_("&Contact…"), self.sendContact),
			# Translators: An item of the Attach menu: a new poll.
			(_("&Poll…"), self.sendPoll),
			# Translators: An item of the Attach menu: one of the user's stickers.
			(_("&Sticker…"), lambda: self.sendSticker(gifs=False)),
			# Translators: An item of the Attach menu: one of the user's saved GIFs.
			(_("&GIF…"), lambda: self.sendSticker(gifs=True)),
		):
			item = menu.Append(wx.ID_ANY, label)
			menu.Bind(wx.EVT_MENU, lambda evt, action=action: action(), item)
		(wx.Window.FindFocus() or window).PopupMenu(menu)
		menu.Destroy()

	def sendContact(self) -> None:
		window = self.window
		chat, thread = window.chat, window.thread

		def got(contacts: list[dict]) -> None:
			withPhone = [c for c in contacts if c["phone"]]

			def send(index: int) -> bool:
				target = self._target()
				if target is not None:
					chatId, replyTo, thread_ = target
					self.session.sendContact(
						chatId,
						withPhone[index],
						replyTo,
						thread_,
						self._sent(chat, thread),
						window._showError,
					)
				return False

			ListDialog(
				window,
				# Translators: The title of the list of contacts to send one of.
				_("Send a contact"),
				# Translators: The label of the list of contacts to send one of.
				_("&Contacts:"),
				[f"{c['name']}, +{c['phone']}" for c in withPhone],
				# Translators: The button that sends the chosen contact.
				[(_("&Send"), send)],
			).ShowModal()

		self.session.contacts(got, window._showError)

	def sendPoll(self) -> None:
		window = self.window
		chat, thread = window.chat, window.thread
		dialog = PollMakerDialog(window)
		try:
			if dialog.ShowModal() != wx.ID_OK:
				return
			poll = dialog.poll()
		finally:
			dialog.Destroy()
		target = self._target()
		if target is not None:
			chatId, replyTo, thread_ = target
			self.session.sendPoll(chatId, poll, replyTo, thread_, self._sent(chat, thread), window._showError)

	def sendSticker(self, gifs: bool) -> None:
		window = self.window
		chat, thread = window.chat, window.thread

		def got(found: list[dict]) -> None:
			if not found:
				ui.message(
					# Translators: Said when the user has no saved GIFs.
					_("No saved GIFs. Save GIFs in Telegram's app to send them here.")
					if gifs
					# Translators: Said when the user has no favourite or recent stickers.
					else _("No stickers yet. Send or favourite stickers in Telegram's app to have them here.")
				)
				return

			def send(index: int) -> bool:
				target = self._target()
				if target is not None:
					chatId, replyTo, thread_ = target
					self.session.sendDocument(
						chatId,
						found[index]["id"],
						replyTo,
						thread_,
						self._sent(chat, thread),
						window._showError,
					)
				return False

			lines = [
				# Translators: One sticker or GIF in a list, by number and its emoji or length, such as "3: 😂".
				_("{number}: {label}").format(number=i + 1, label=f["label"])
				for i, f in enumerate(found)
			]
			ListDialog(
				window,
				# Translators: The title of the list of GIFs or stickers to send.
				_("Send a GIF") if gifs else _("Send a sticker"),
				# Translators: The label of the list of GIFs or stickers, favourite and recent first.
				_("&GIFs:") if gifs else _("&Stickers, favourites first:"),
				lines,
				# Translators: The button that sends the chosen sticker or GIF.
				[(_("&Send"), send)],
			).ShowModal()

		self.session.stickers(gifs, got, window._showError)

	# Contacts -------------------------------------------------------------------------------------------

	def contactsList(self) -> None:
		"""The Settings section's Contacts: open a chat, or delete a contact."""
		window = self.window

		def got(contacts: list[dict]) -> None:
			def line(contact: dict) -> str:
				parts = [contact["name"]]
				presence = messageText.presenceText(contact)
				if presence:
					parts.append(presence)
				if contact["phone"]:
					parts.append(f"+{contact['phone']}")
				return ", ".join(parts)

			def message(index: int) -> bool:
				self.session.openChat(contacts[index]["id"], window.openChat, window._showError)
				return False

			def delete(index: int) -> bool:
				contact = contacts[index]
				if askYesNo(
					window,
					# Translators: Asked before deleting a contact.
					_("Delete {name} from your contacts?").format(name=contact["name"]),
					# Translators: The title of the question before deleting a contact.
					_("Delete contact"),
				):
					# Translators: Said after a contact was deleted.
					said = _("Deleted")
					self.session.deleteContact(
						contact["id"], lambda result: ui.message(said), window._showError
					)
					return False
				return True

			ListDialog(
				window,
				# Translators: The title of the list of the user's contacts, with how many.
				_("{count} contacts").format(count=len(contacts)),
				# Translators: The label of the list of the user's contacts.
				_("&Contacts:"),
				# Translators: Shown when the user has no contacts.
				[line(c) for c in contacts] or [_("No contacts")],
				[
					# Translators: A button in the contacts list: opens a chat with the contact.
					(_("&Message"), message),
					# Translators: A button in the contacts list: deletes the contact.
					(_("&Delete contact"), delete),
				]
				if contacts
				else [],
			).ShowModal()

		self.session.contacts(got, window._showError)

	def addContact(self) -> None:
		window = self.window
		entered = _phoneDialog(window)
		if entered is None:
			return
		first, last, phone = entered

		def added(chat: dict) -> None:
			# Translators: Said after a contact was saved, with the name.
			ui.message(_("{name} saved").format(name=chat["title"]))

		self.session.addContact(first, last, phone, added, window._showError)

	# Text in photos -------------------------------------------------------------------------------------

	def photoText(self, message: dict | None = None) -> None:
		"""Alt+P on a photo: read the text in it with Windows' OCR, in the language NVDA's OCR uses."""
		window = self.window
		message = message or window._selectedMessage()
		if message is None or message.get("kind") != "photo":
			# Translators: Said when Alt+P is pressed on a message without a photo.
			ui.message(_("This message has no photo"))
			return
		# Translators: Said while the text in a photo is being read.
		ui.message(_("Reading the photo…"))

		def got(data: bytes) -> None:
			try:
				recognize(data, lambda text: wx.CallAfter(self._showPhotoText, text))
			except Exception:  # noqa: BLE001 - Windows' OCR missing or failing; said to the user
				log.debugWarning("Telegram Access: reading a photo", exc_info=True)
				ui.message(
					# Translators: Said when Windows' text recognition cannot be used.
					_("Windows' text recognition is not available. Check NVDA's Windows OCR settings.")
				)

		self.session.downloadPhoto(message["chatId"], message["id"], got, window._showError)

	def _showPhotoText(self, text: str | None) -> None:
		if text is None:
			# Translators: Said when Windows' text recognition failed on a photo.
			ui.message(_("The photo could not be read."))
		elif not text.strip():
			# Translators: Said when a photo has no text in it.
			ui.message(_("No text found in the photo"))
		else:
			# Translators: The title of the window with the text found in a photo.
			TextDialog(self.window, _("Text in the photo"), text).ShowModal()

	def voiceText(self, message: dict | None = None) -> None:
		"""Alt+V on a voice message or round video: what it says, as Telegram writes it out."""
		window = self.window
		message = message or window._selectedMessage()
		if message is None or message.get("kind") not in ("voice", "videoNote"):
			# Translators: Said when Alt+V is pressed on a message that is not a voice message.
			ui.message(_("This is not a voice message"))
			return
		if message.get("transcript"):
			self._showVoiceText(message["transcript"])
			return
		# Translators: Said while Telegram turns a voice message into text.
		ui.message(_("Turning it into text…"))

		def got(result: dict) -> None:
			text = result["text"].strip()
			if not text:
				# Translators: Said when Telegram found no words in a voice message.
				ui.message(_("No words found in this message"))
				return
			message["transcript"] = text
			self._showVoiceText(text)
			if result["triesLeft"] is not None:
				# Translators: Said after voice to text without Telegram Premium: how many free tries are left.
				ui.message(_("{count} free tries left this week").format(count=result["triesLeft"]))

		self.session.transcribe(message["chatId"], message["id"], got, window._showError)

	def _showVoiceText(self, text: str) -> None:
		# Translators: The title of the window with what a voice message says.
		TextDialog(self.window, _("What the voice message says"), text).ShowModal()


def recognize(data: bytes, onText) -> None:
	"""Read the text in a JPEG or PNG with NVDA's Windows OCR; onText is called from another thread."""
	from contentRecog import RecogImageInfo, uwpOcr

	image = wx.Image(io.BytesIO(data), wx.BITMAP_TYPE_ANY)
	if not image.IsOk():
		raise ValueError("not an image")
	width, height = image.GetWidth(), image.GetHeight()
	recognizer = uwpOcr.UwpOcr()
	factor = recognizer.getResizeFactor(width, height)
	info = RecogImageInfo(0, 0, width, height, factor)
	if factor != 1:
		image = image.Scale(info.recogWidth, info.recogHeight, wx.IMAGE_QUALITY_HIGH)
	rgb = bytes(image.GetData())
	count = info.recogWidth * info.recogHeight
	bgra = bytearray(count * 4)
	bgra[0::4] = rgb[2::3]
	bgra[1::4] = rgb[1::3]
	bgra[2::4] = rgb[0::3]
	bgra[3::4] = b"\xff" * count
	pixels = (ctypes.c_ubyte * len(bgra)).from_buffer(bgra)

	def onResult(result: object) -> None:
		if isinstance(result, Exception) or not hasattr(result, "data"):
			onText(None)
			return
		lines = [" ".join(word["text"] for word in line) for line in result.data]
		onText("\n".join(line for line in lines if line.strip()))

	# Kept alive until the result comes, as NVDA's own OCR keeps it.
	recognize._pixels = pixels  # type: ignore[attr-defined]
	recognizer.recognize(pixels, info, onResult)
