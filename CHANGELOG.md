# Changelog

## Unreleased

- NVDA no longer lags while files download or are sent. Telegram's encryption was done in Python, at about
  90 KB a second, and kept NVDA waiting; now the OpenSSL library that comes with NVDA does it, some 300 times
  faster. If that library is missing, it works as before.
- Downloads and uploads say how far they are: at 25, 50 and 75 percent when they take more than a few seconds,
  and whenever you press Ctrl+J in the Telegram window.

## 0.1.3

- Logging in: asking for the code again when Telegram has no other way left to send it no longer ends in an
  error. The add-on goes on to the code box and says to type the code Telegram sent before, from the Telegram
  app on another device or from SMS.

## 0.1.2

Telegram Access and WhatsApp Access now feel like one add-on (see "With WhatsApp Access" in the help):

- NVDA+Ctrl+Tab in the Telegram window goes to WhatsApp Access's window, and back. It works only in these two
  windows; everywhere else the key does what it always did. It did nothing in 0.1.1, as the add-on asked for the
  window in front from NVDA's keyboard thread, where wx knows no window.
- Going back to a window that was already open brings it to the front: from WhatsApp Access's window, Telegram's
  stayed behind.
- One window at a time: the window you leave is hidden once the other is in front, so Escape closes only the one
  you are in. NVDA+Ctrl+Tab or its own key brings the hidden one back as you left it. A window with a dialog
  open is not hidden.
- Without WhatsApp Access, NVDA+Ctrl+Tab says whether it is not installed or installed but not running.
- Needs WhatsApp Access 0.13.1 or later for all of this; with an older one the call keys still work together.

## 0.1.1

- The global key that answers or shows a call works: showing the call window from inside the command failed.
- During a call, the Telegram window has Return to call and Mute microphone at the top, as WhatsApp Access does;
  buttons and hints name the keys the user chose.
- Works together with WhatsApp Access: the call keys are NVDA+Alt+A, H and M, as in WhatsApp Access, and each
  works on whichever add-on has the call; NVDA+Ctrl+Tab in either window opens the other.

## 0.1.0

The first version: Telegram in a window laid out like WhatsApp Access, talking to Telegram directly through Telethon.

- Logging in with your phone number, the code and the two-step verification password. The add-on has its own API
  ID, put in when it is built; your own, from my.telegram.org, is optional.
- Chats, archived chats, filters and search; new messages read out with WhatsApp Access's sounds, also with the window closed.
  New messages can be read out in full, only with who sent them, or not at all, with only their sound.
- Marking a chat read, or reading it to the end, clears its mentions and reactions too.
- Voice messages play up to three times faster at the same pitch (Ctrl+S), with Sonic; Alt+V shows what one says.
- Space selects several messages to forward (to several chats too) or delete together.
- Inline bots in the message box, such as "@gif cats"; exporting a chat to a text file; Saved Messages by the chat
  they came from.
- Several accounts (Ctrl+Shift+A), all connected, with new messages and calls from each.
- F6 chooses a volume (sound effects, notifications, voice messages, the other person in a call), F7 and F8
  lower and raise it; the add-on plays calls itself for that.
- The status box in the call window and the phone number in the profile are reached with Tab.
- Groups with topics, channels with views and comments, polls, bot buttons, reactions, replies, edits, forwards,
  pins, deleting for everyone or for you, files to send, open and download.
- Online, last seen and typing in the chat's header.
- Pinned messages (Alt+4), unread mentions (Ctrl+Shift+M) and reactions (Ctrl+Shift+Y), the message a reply
  answers (Alt+Q), who read and who reacted, sending silently and scheduling, drafts kept in Telegram.
- Stories (Ctrl+2): listening to and opening them, and posting a photo story.
- Making groups and channels (Ctrl+Shift+N), their people, admins, invite links, name and description.
- Updates from the add-on's GitHub releases, checked once a day or from the Settings section, verified
  with GitHub's checksum and installed by NVDA's own installer.
- Searching all chats (Ctrl+Shift+F), saving to Saved Messages (Alt+M), copying a message's link (Alt+K),
  auto-delete for a chat, clearing its history, and marking all chats as read.
- A chat's info with tabs, as in Telegram's apps: people or groups in common, photos and videos, files, links,
  music, voice messages and GIFs, to open, save or go to.
- Voice calls with ntgcalls (NVDA 2026.1 or later, 64-bit): calling (Ctrl+Shift+C), answering and ending from
  any program (NVDA+Alt+Shift+A, H and M), a call window, the encryption key, a ringtone, and the list of calls.
- Contacts; sending a contact, a poll or quiz, a sticker or a GIF; reading the text in a photo (Alt+P).
- Your Telegram chat folders in the chat list's filter; Ctrl+F searches messages in a chat and goes to one.
- Formatting as in Telegram Desktop: Ctrl+B, Ctrl+I, Ctrl+Shift+X, Ctrl+Shift+M and Ctrl+Shift+P, or typing the
  marks (**bold**, __italic__, ~~strikethrough~~, `monospace`, ||spoiler||); editing keeps it.
- Suggestions in the message box: a bot's commands after "/", people to mention after "@" (also those without a
  username), and emoji after ":" with NVDA's English and local emoji names.
- Voice messages: recorded clear (48 kHz, up to 192 kbps, stereo with a stereo microphone) with WhatsApp Access's
  keys, listened to before sending, and played in the window with pause and moving back and on.
- Settings laid out as WhatsApp Access's, in groups: sounds for personal chats and groups with your own WAV files,
  a folder of your own sounds, a speaker for voice messages, playing the next voice message, hints.
- Ctrl+T translates a message into your language, or what you wrote into another, through Google Translate.
- Your profile, privacy settings (date of birth too), logged-in devices and blocked people.
- Account settings: Telegram's notifications, auto-delete, deleting the account when away, logging out unused
  devices, the archive, read time and sensitive content.
- English and Indonesian.
