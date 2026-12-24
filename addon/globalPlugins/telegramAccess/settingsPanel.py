# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""The add-on's panel in NVDA's settings, laid out as WhatsApp Access's: the language and which messages are read
out, then a button for each group of settings, which opens it in a dialog of its own so the panel stays short.
"""

import os
from collections.abc import Callable
from typing import Any

import config
import ui
import wx
from gui import guiHelper, nvdaControls
from gui.settingsDialogs import SettingsPanel

from . import apiKeys, localization, recorder, sounds, updateCheck
from .configSpec import ANNOUNCE_CHOICES, ANNOUNCE_STYLES, CONFIG_SECTION, VOICE_SPEEDS
from .localization import gettext as _

# Opus bit rates offered for voice messages, in kbps. Telegram's own apps send about 32.
VOICE_QUALITIES = (32, 64, 128, 192)
# The settings the section dialogs change; the panel keeps them until NVDA's OK or Apply saves them.
SECTION_SETTINGS = (
	"startWithNVDA",
	"checkUpdates",
	"apiId",
	"apiHash",
	"announceStyle",
	"hints",
	"playNextVoice",
	"sounds",
	"personalSound",
	"groupSound",
	"ringSound",
	"notificationVolume",
	"effectsVolume",
	"callVolume",
	"voiceVolume",
	"voiceSpeed",
	"microphone",
	"speaker",
	"stereoVoice",
	"voiceKbps",
	"translateMessagesTo",
	"translateMyTextTo",
)


def qualityName(kbps: int) -> str:
	names = {
		# Translators: A choice of voice message quality: small files, as Telegram's own apps.
		32: _("Standard, as Telegram's apps (32 kbps)"),
		# Translators: A choice of voice message quality.
		64: _("Clear (64 kbps)"),
		# Translators: A choice of voice message quality.
		128: _("Very clear (128 kbps)"),
		# Translators: A choice of voice message quality: the clearest, for music.
		192: _("Studio, for music (192 kbps)"),
	}
	return names[kbps]


def messageSoundNames() -> list[tuple[str, str]]:
	return [
		# Translators: A sound for new messages.
		("received", _("Classic")),
		# Translators: A sound for new messages.
		("notifyBell", _("Bell")),
		# Translators: A sound for new messages.
		("notifyKalimba", _("Kalimba")),
		# Translators: A sound for new messages.
		("notifyFlute", _("Flute")),
		# Translators: No sound for new messages.
		("none", _("None")),
	]


def ringSoundNames() -> list[tuple[str, str]]:
	return [
		# Translators: The add-on's own ringtone for calls.
		("ring", _("Telegram Access ring")),
		# Translators: No ringtone: calls are only announced.
		("none", _("None")),
	]


def openOwnSoundsFolder() -> None:
	"""Open the folder whose WAV files replace the add-on's sounds of the same name, making it first."""
	folder = sounds.ownSoundsFolder()
	if not folder:
		return
	os.makedirs(folder, exist_ok=True)
	names = sorted(
		os.path.splitext(name)[0] for name in os.listdir(sounds.SOUNDS_DIR) if name.endswith(".wav")
	)
	with open(os.path.join(folder, "sound names.txt"), "w", encoding="utf-8") as file:
		file.write(
			# Translators: The text file in the folder for the user's own sounds.
			_(
				"Put WAV files here named as the add-on's sounds below, such as sent.wav. "
				"They play instead of the add-on's own."
			)
			+ "\n\n"
			+ "\n".join(f"{name}.wav" for name in names)
			+ "\n"
		)
	os.startfile(folder)


class SettingsSection(wx.Dialog):
	"""A group of the add-on's settings in a dialog of its own. OK hands what it shows to the panel, which saves
	it with NVDA's OK or Apply; Cancel changes nothing."""

	def __init__(self, parent: wx.Window, title: str) -> None:
		super().__init__(parent, title=title)
		self.helper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		self.readers: dict[str, Callable[[], Any]] = {}
		"""What each control shows, by the setting it is for: read when the user presses OK."""
		self.check: Callable[[], bool] = lambda: True
		"""Whether what is entered can be kept; it says what is wrong when not."""

	def finish(self) -> None:
		self.helper.addDialogDismissButtons(wx.OK | wx.CANCEL, separated=True)
		self.Bind(wx.EVT_BUTTON, self._onOk, id=wx.ID_OK)
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		mainSizer.Add(self.helper.sizer, border=guiHelper.BORDER_FOR_DIALOGS, flag=wx.ALL)
		mainSizer.Fit(self)
		self.SetSizer(mainSizer)
		self.CentreOnScreen()

	def _onOk(self, evt: wx.CommandEvent) -> None:
		if self.check():
			evt.Skip()


class SoundSetting:
	"""A choice of the add-on's sounds, None, or a WAV file of the user's own, with buttons that play it and
	pick the file. Moving through the choices plays each sound, so the user hears what they choose."""

	def __init__(self, section: SettingsSection, label: str, fileLabel: str, value: str, names=None) -> None:
		self.section = section
		self.value = value
		self._names = names or messageSoundNames
		self.choice = section.helper.addLabeledControl(label, wx.Choice, choices=[])
		row = wx.BoxSizer(wx.HORIZONTAL)
		# Translators: A button after a choice of sound: plays it.
		playButton = wx.Button(section, label=_("Play"))
		playButton.Bind(wx.EVT_BUTTON, lambda evt: self._play())
		fileButton = wx.Button(section, label=fileLabel)
		fileButton.Bind(wx.EVT_BUTTON, lambda evt: self._chooseFile())
		row.Add(playButton, 0, wx.RIGHT, 6)
		row.Add(fileButton)
		section.helper.addItem(row)
		self.choice.Bind(wx.EVT_CHOICE, lambda evt: self._chosen())
		self._fill()

	def _fill(self) -> None:
		self.items = self._names()
		keys = [key for key, label in self.items]
		if os.path.isabs(self.value):
			# Translators: In a choice of sounds: the WAV file the user picked, by its name.
			self.items.append((self.value, _("Your file: {name}").format(name=os.path.basename(self.value))))
			keys.append(self.value)
		self.choice.Set([label for key, label in self.items])
		if self.value not in keys:
			self.value = keys[0]
		self.choice.SetSelection(keys.index(self.value))

	def _chosen(self) -> None:
		self.value = self.items[self.choice.GetSelection()][0]
		sounds.preview(self.value)

	def _play(self) -> None:
		if self.value == "none":
			# Translators: Said when the user presses Play while no sound is chosen.
			ui.message(_("No sound chosen"))
		else:
			sounds.preview(self.value)

	def _chooseFile(self) -> None:
		with wx.FileDialog(
			self.section,
			# Translators: The title of the window that chooses a WAV file as a sound.
			_("Choose a sound"),
			# Translators: The kind of file chosen as a sound.
			wildcard=_("WAV sound files") + " (*.wav)|*.wav",
			style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
		) as dialog:
			if dialog.ShowModal() != wx.ID_OK:
				return
			self.value = dialog.GetPath()
		self._fill()
		self.choice.SetFocus()
		sounds.preview(self.value)


class TelegramSettingsPanel(SettingsPanel):
	# Translators: The title of the add-on's settings in NVDA's settings.
	title = _("Telegram Access")

	def makeSettings(self, settingsSizer: wx.BoxSizer) -> None:
		helper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		settings = config.conf[CONFIG_SECTION]
		self.values = {key: settings[key] for key in SECTION_SETTINGS}
		self._languages = list(localization.LANGUAGES)
		self.languageChoice = helper.addLabeledControl(
			# Translators: The label of the choice of the add-on's language; it applies after NVDA restarts.
			_("&Language (after restarting NVDA):"),
			wx.Choice,
			# Translators: A choice of the add-on's language: the same as NVDA's.
			choices=[_("Same as NVDA"), "English", "Bahasa Indonesia", "Türkçe"],
		)
		self.languageChoice.SetSelection(self._languages.index(settings["interfaceLanguage"]))
		self.announceChoice = helper.addLabeledControl(
			# Translators: The label of the choice of which new messages NVDA reads out.
			_("&Read out new messages:"),
			wx.Choice,
			choices=[
				# Translators: A choice of which new messages NVDA reads out: every one.
				_("All messages, except muted chats"),
				# Translators: A choice of which new messages NVDA reads out: only from people and bots.
				_("Only personal chats"),
				# Translators: A choice of which new messages NVDA reads out: only in the open chat.
				_("Only the open chat"),
				# Translators: A choice of which new messages NVDA reads out: none.
				_("None"),
			],
		)
		self.announceChoice.SetSelection(ANNOUNCE_CHOICES.index(settings["announce"]))
		sections = (
			# Translators: A button in the add-on's settings, and the title of the dialog it opens.
			(_("&Connection and API ID…"), _("Connection and API ID"), self._makeConnection),
			# Translators: A button in the add-on's settings, and the title of the dialog it opens.
			(_("Reading out and &hints…"), _("Reading out and hints"), self._makeReading),
			# Translators: A button in the add-on's settings, and the title of the dialog it opens.
			(_("&Sounds and volumes…"), _("Sounds and volumes"), self._makeSounds),
			(
				# Translators: A button in the add-on's settings: the microphone, speaker and voice messages.
				_("Micro&phone, speaker and voice messages…"),
				# Translators: The title of the dialog with the microphone, speaker and voice message settings.
				_("Microphone, speaker and voice messages"),
				self._makeAudio,
			),
			# Translators: A button in the add-on's settings, and the title of the dialog it opens.
			(_("&Translation…"), _("Translation"), self._makeTranslation),
		)
		for label, title, make in sections:
			self._addSection(helper, label, title, make)

	def _addSection(
		self,
		helper: guiHelper.BoxSizerHelper,
		label: str,
		title: str,
		make: Callable[[SettingsSection], None],
	) -> None:
		button = helper.addItem(wx.Button(self, label=label))

		def onButton(evt: wx.CommandEvent) -> None:
			section = SettingsSection(self, title)
			try:
				make(section)
				section.finish()
				if section.ShowModal() == wx.ID_OK:
					for key, read in section.readers.items():
						self.values[key] = read()
			finally:
				sounds.stopPreview()
				section.Destroy()
			button.SetFocus()

		button.Bind(wx.EVT_BUTTON, onButton)

	def _addCheckBox(self, section: SettingsSection, key: str, label: str) -> None:
		box = section.helper.addItem(wx.CheckBox(section, label=label))
		box.SetValue(self.values[key])
		section.readers[key] = box.GetValue

	def _makeConnection(self, section: SettingsSection) -> None:
		helper = section.helper
		self._addCheckBox(
			section,
			"startWithNVDA",
			# Translators: A setting: connect to Telegram when NVDA starts, to hear new messages.
			_("&Connect to Telegram when NVDA starts, to hear new messages"),
		)
		self._addCheckBox(
			section,
			"checkUpdates",
			# Translators: A setting: look for a new version of the add-on on GitHub once a day.
			_("Check for &updates once a day"),
		)
		# Translators: A button in the add-on's settings: looks for a new version now.
		checkNow = helper.addItem(wx.Button(section, label=_("Check for updates &now")))
		checkNow.Bind(wx.EVT_BUTTON, lambda evt: updateCheck.check(True))
		if apiKeys.builtIn()[0]:
			# Translators: Explains the API ID boxes in the settings, when the add-on has its own API ID.
			note = _("Your own API ID and API hash are optional. Leave them empty to use the add-on's.")
		else:
			# Translators: Explains the API ID boxes in the settings, when the add-on was built without an API ID.
			note = _("This copy of the add-on has no API ID of its own. Enter yours from my.telegram.org.")
		helper.addItem(wx.StaticText(section, label=note))
		# Translators: The label of the box with the user's own API ID from my.telegram.org.
		idBox = helper.addLabeledControl(_("Your own API &ID (from my.telegram.org):"), wx.TextCtrl)
		idBox.SetValue(str(self.values["apiId"] or ""))
		# Translators: The label of the box with the user's own API hash from my.telegram.org.
		hashBox = helper.addLabeledControl(_("Your own API &hash:"), wx.TextCtrl)
		hashBox.SetValue(self.values["apiHash"])

		def check() -> bool:
			apiId, apiHash = idBox.GetValue().strip(), hashBox.GetValue().strip()
			if (apiId or apiHash) and not apiKeys.isValid(apiId, apiHash):
				wx.MessageBox(
					# Translators: Reported in the settings when the API ID or hash the user entered is not right.
					_(
						"The API ID is a number, and the API hash is 32 letters and digits. Check both, or leave "
						"both empty to use the add-on's."
					),
					# Translators: The title of the message about a wrong API ID in the settings.
					_("Telegram Access"),
					wx.OK | wx.ICON_ERROR,
					section,
				)
				idBox.SetFocus()
				return False
			return True

		section.check = check
		section.readers["apiId"] = lambda: int(idBox.GetValue().strip() or 0)
		section.readers["apiHash"] = lambda: hashBox.GetValue().strip()

	def _makeReading(self, section: SettingsSection) -> None:
		styleChoice = section.helper.addLabeledControl(
			# Translators: The label of the choice of how a new message from another chat is read out.
			_("How new messages are read &out:"),
			wx.Choice,
			choices=[
				# Translators: A way new messages are read out: who, where and what it says.
				_("New message in Kantor from Budi: Halo"),
				# Translators: A way new messages are read out: only who sent it, not what it says.
				_("Only who sent it: New message in Kantor from Budi"),
				# Translators: A way new messages are read out: not at all, only the new message sound plays.
				_("Only the sound, nothing is said"),
			],
		)
		styleChoice.SetSelection(ANNOUNCE_STYLES.index(self.values["announceStyle"]))
		section.readers["announceStyle"] = lambda: ANNOUNCE_STYLES[max(styleChoice.GetSelection(), 0)]
		self._addCheckBox(
			section,
			"hints",
			# Translators: A setting: add which keys to press to what NVDA says.
			_("Use &hints, such as which keys send or throw away a voice message"),
		)
		self._addCheckBox(
			section,
			"playNextVoice",
			# Translators: A setting: when a voice message ends, the next one right after it plays too.
			_("&Play the next voice message when one ends, as WhatsApp does"),
		)

	def _makeSounds(self, section: SettingsSection) -> None:
		helper = section.helper
		# Translators: A setting: play the add-on's sounds.
		self._addCheckBox(section, "sounds", _("Play the add-on's so&unds"))
		for key, label, fileLabel in (
			(
				"personalSound",
				# Translators: The label of the choice of sound for new messages in personal chats.
				_("Sound for new messages in pe&rsonal chats:"),
				# Translators: A button after the choice of sound for personal chats.
				_("Choose a WAV file for personal chats…"),
			),
			(
				"groupSound",
				# Translators: The label of the choice of sound for new messages in groups and channels.
				_("Sound for new messages in &groups and channels:"),
				# Translators: A button after the choice of sound for groups.
				_("Choose a WAV file for groups…"),
			),
		):
			setting = SoundSetting(section, label, fileLabel, self.values[key])
			section.readers[key] = lambda setting=setting: setting.value
		ringSetting = SoundSetting(
			section,
			# Translators: The label of the choice of ringtone for calls.
			_("&Ringtone for calls:"),
			# Translators: A button after the choice of ringtone.
			_("Choose a WAV file for the ringtone…"),
			self.values["ringSound"],
			ringSoundNames,
		)
		section.readers["ringSound"] = lambda: ringSetting.value
		# Translators: A button in the add-on's settings: opens the folder for the user's own sounds.
		ownButton = helper.addItem(wx.Button(section, label=_("&Open the folder for your own sounds")))
		ownButton.Bind(wx.EVT_BUTTON, lambda evt: openOwnSoundsFolder())
		for key, label in (
			# Translators: The label of a volume in the add-on's settings, in percent.
			("notificationVolume", _("Volume of new message sounds, in percent:")),
			# Translators: The label of a volume in the add-on's settings, in percent.
			("effectsVolume", _("Volume of other sounds (sent, recording, chat open), in percent:")),
			# Translators: The label of a volume in the add-on's settings, in percent.
			("voiceVolume", _("Volume of voice messages, in percent:")),
			# Translators: The label of a volume in the add-on's settings, in percent.
			("callVolume", _("Volume of the other person in a call, in percent:")),
		):
			slider = helper.addLabeledControl(
				label, nvdaControls.EnhancedInputSlider, value=self.values[key], minValue=0, maxValue=100
			)
			section.readers[key] = slider.GetValue

	def _makeAudio(self, section: SettingsSection) -> None:
		helper = section.helper
		microphones = [""] + [name for name, channels in recorder.microphones()]
		microphoneChoice = helper.addLabeledControl(
			# Translators: The label of the choice of microphone for voice messages.
			_("&Microphone for voice messages:"),
			wx.Choice,
			# Translators: The first choice of microphone: the one Windows uses by default.
			choices=[_("Windows default")] + microphones[1:],
		)
		chosen = self.values["microphone"]
		microphoneChoice.SetSelection(microphones.index(chosen) if chosen in microphones else 0)
		section.readers["microphone"] = lambda: microphones[max(microphoneChoice.GetSelection(), 0)]
		speakers = [("", "")] + sounds.speakers()
		speakerChoice = helper.addLabeledControl(
			# Translators: The label of the choice of speaker or headphones for voice messages.
			_("Sp&eaker for voice messages:"),
			wx.Choice,
			# Translators: The first choice of speaker: the one NVDA speaks through.
			choices=[_("Same as NVDA")] + [name for deviceId, name in speakers[1:]],
		)
		ids = [deviceId for deviceId, name in speakers]
		chosen = self.values["speaker"]
		speakerChoice.SetSelection(ids.index(chosen) if chosen in ids else 0)
		section.readers["speaker"] = lambda: ids[max(speakerChoice.GetSelection(), 0)]
		speedChoice = helper.addLabeledControl(
			# Translators: The label of the choice of how fast voice messages play (also Ctrl+S in a chat).
			_("Voice message &playback speed (Ctrl+S in a chat):"),
			wx.Choice,
			# Translators: A playback speed of voice messages, such as "1.5x".
			choices=[_("{speed}x").format(speed=speed) for speed in VOICE_SPEEDS],
		)
		speedChoice.SetSelection(VOICE_SPEEDS.index(self.values["voiceSpeed"]))
		section.readers["voiceSpeed"] = lambda: VOICE_SPEEDS[max(speedChoice.GetSelection(), 0)]
		self._addCheckBox(
			section,
			"stereoVoice",
			# Translators: A setting: record voice messages in stereo, for microphones with two channels.
			_("Record voice messages in s&tereo (for stereo microphones)"),
		)
		qualityChoice = helper.addLabeledControl(
			# Translators: The label of the choice of how clear recorded voice messages are.
			_("Voice message &quality:"),
			wx.Choice,
			choices=[qualityName(kbps) for kbps in VOICE_QUALITIES],
		)
		kbps = self.values["voiceKbps"]
		qualityChoice.SetSelection(
			min(range(len(VOICE_QUALITIES)), key=lambda index: abs(VOICE_QUALITIES[index] - kbps))
		)
		section.readers["voiceKbps"] = lambda: VOICE_QUALITIES[max(qualityChoice.GetSelection(), 0)]

	def _makeTranslation(self, section: SettingsSection) -> None:
		from .translate import LANGUAGES
		from .translation import languageName

		helper = section.helper
		languages = sorted(LANGUAGES, key=lambda code: languageName(code).lower())
		messagesLanguages = ["", *languages]
		messagesChoice = helper.addLabeledControl(
			# Translators: The label of a choice in the settings: Ctrl+T on a message translates it into this.
			_("&Translate messages into (Ctrl+T):"),
			wx.Choice,
			# Translators: The first choice of language to translate messages into: NVDA's own.
			choices=[_("NVDA's language"), *(languageName(code) for code in languages)],
		)
		chosen = self.values["translateMessagesTo"]
		messagesChoice.SetSelection(messagesLanguages.index(chosen) if chosen in messagesLanguages else 0)
		section.readers["translateMessagesTo"] = lambda: messagesLanguages[messagesChoice.GetSelection()]
		myChoice = helper.addLabeledControl(
			# Translators: The label of a choice in the settings: Ctrl+T in the message box translates what the
			# user wrote into this language.
			_("Translate what I write into (Ctrl+T in the message box):"),
			wx.Choice,
			choices=[languageName(code) for code in languages],
		)
		mine = self.values["translateMyTextTo"]
		myChoice.SetSelection(languages.index(mine) if mine in languages else languages.index("en"))
		section.readers["translateMyTextTo"] = lambda: languages[myChoice.GetSelection()]
		helper.addItem(
			wx.StaticText(
				section,
				# Translators: Explains translation in the settings.
				label=_("Text goes to Google Translate only when you press Ctrl+T."),
			)
		)

	def onSave(self) -> None:
		settings = config.conf[CONFIG_SECTION]
		settings["interfaceLanguage"] = self._languages[self.languageChoice.GetSelection()]
		settings["announce"] = ANNOUNCE_CHOICES[self.announceChoice.GetSelection()]
		for key, value in self.values.items():
			settings[key] = value
		from . import callAudio

		callAudio.volume = int(settings["callVolume"]) / 100
