# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""The add-on's settings in NVDA's configuration."""

CONFIG_SECTION = "telegramAccess"

ANNOUNCE_CHOICES = ("all", "personal", "openChat", "off")
# How a new message outside the open chat is read out: "New message in Kantor from Budi: Halo", only who
# sent it, or nothing: only its sound plays.
ANNOUNCE_STYLES = ("full", "sender", "sound")
VOICE_SPEEDS = ("1", "1.5", "2", "2.5", "3")

CONFIG_SPEC = {
	"interfaceLanguage": 'option("nvda", "en", "id", "tr", default="nvda")',
	# The user's own API ID and hash from my.telegram.org, used in place of the ones the add-on was built with
	# (see apiKeys). 0 and empty: the built-in ones.
	"apiId": "integer(default=0)",
	"apiHash": 'string(default="")',
	# Connect to Telegram when NVDA starts, so new messages are read out without opening the window.
	"startWithNVDA": "boolean(default=True)",
	# Look for a new version on GitHub once a day; see updateCheck.py.
	"checkUpdates": "boolean(default=True)",
	"lastUpdateCheck": "integer(default=0)",
	# Which incoming messages NVDA reads out. Muted chats are never read out, except the open one.
	"announce": 'option("all", "personal", "openChat", "off", default="all")',
	# How new messages are read out; see ANNOUNCE_STYLES.
	"announceStyle": 'option("full", "sender", "sound", default="full")',
	# Add which keys to press to messages, such as "Alt+R replies".
	"hints": "boolean(default=True)",
	# Play the add-on's sounds: sent, new message and so on.
	"sounds": "boolean(default=True)",
	# Voice messages: the microphone's name (empty: Windows' default), stereo when the microphone has two
	# channels, and the Opus bit rate. Telegram's own apps record mono at about 32 kbps; much more is kept clearer.
	"microphone": 'string(default="")',
	"stereoVoice": "boolean(default=False)",
	"voiceKbps": "integer(min=16, max=256, default=128)",
	# How fast voice messages play in the window (Ctrl+S), at the same pitch; see VOICE_SPEEDS.
	"voiceSpeed": 'option("1", "1.5", "2", "2.5", "3", default="1")',
	# How loud voice messages play in the window, in percent.
	"voiceVolume": "integer(min=0, max=100, default=100)",
	# The speaker for voice messages, as NVDA's audio device id; empty: the same as NVDA's.
	"speaker": 'string(default="")',
	# When a voice message ends, play the next one in the chat if it follows straight after, as WhatsApp does.
	"playNextVoice": "boolean(default=True)",
	# The sound of a new message in a personal chat and in a group or channel: one of the add-on's sounds,
	# "none", or a WAV file's full path. Different at first, so a group's message can be told apart.
	"personalSound": 'string(default="received")',
	"groupSound": 'string(default="notifyKalimba")',
	"ringSound": 'string(default="ring")',
	# Ctrl+T translates a message into this language (Google Translate's code), or NVDA's when empty, and
	# what the user writes into the other one.
	"translateMessagesTo": 'string(default="")',
	"translateMyTextTo": 'string(default="en")',
	# Volumes in percent: new-message sounds, and the other sounds.
	"notificationVolume": "integer(min=0, max=100, default=100)",
	"effectsVolume": "integer(min=0, max=100, default=100)",
	# How loud the other person in a call is, in percent (F6 then F7 and F8).
	"callVolume": "integer(min=0, max=100, default=100)",
}
