# Telegram Access

Your Telegram in a simple window made for NVDA. It is laid out like [WhatsApp Access](https://github.com/InfiArtt/whatsapp-access), with the same keys, so if you know one you know the other. It has Telegram's own features too: groups with topics, channels and their comments, polls, bots and more.

Telegram Access talks to Telegram directly, through Telegram's own client API. You don't need a browser or the Telegram app running, and NVDA reads standard Windows lists and buttons, so the window stays quick even with hundreds of chats.

It is a different window onto your own account, not a bot. It sends only what you write, when you send it.

## What you need

- NVDA 2025.1 or later.
- A Telegram account, with the Telegram app on your phone to receive the login code.

You don't need to visit my.telegram.org. Telegram Access has its own API ID, the identity every program that uses Telegram as a person needs, so you log in with your phone number alone, as in Telegram's own apps. If you prefer to use your own API ID and API hash, enter them in the add-on's settings.

## Getting started

1. Install the add-on and restart NVDA.
2. Press **NVDA+Control+Shift+T**. The first time, Telegram Access asks for your phone number, then the code Telegram sends you. If your account has two-step verification, it asks for that password too.
3. The Telegram window opens with your chats.

After that, Telegram Access connects when NVDA starts and reads out new messages, even with the window closed. **NVDA+Control+Shift+T** opens the window at any time. Escape closes it, and Telegram stays connected.

You can change the key in NVDA's Input Gestures, under Telegram Access.

## The window

On the left are the sections: **Chats**, **Stories**, **Archived** and **Settings** (Ctrl+1 to Ctrl+4). When you open a chat, it appears on the right and the chat list stays beside it, as in WhatsApp Access.

- **Groups with topics** list their topics first. Enter opens a topic. What you write goes to that topic, and Escape goes back to the topics.
- **Channels** show their posts, with views and comment counts. **Alt+O** on a post opens its comments, where you can read and reply.
- **Polls**: Enter on a poll shows its answers and results, to vote or take your vote back.
- **Bots**: Alt+B on a bot's message lists its buttons to press.
- **Last seen**: the chat's name at the top says online, last seen, or who is typing. Alt+T reads it.
- **A chat's info** (Info in a chat's menu, or the button with the chat's name above its messages) is as in Telegram's apps: tabs for the info, the people of a group or channel (or the groups you share with a person), and what was sent in the chat: photos and videos, files, links, music, voice messages and GIFs, with how many of each. Enter opens or plays one; **Save in Downloads** and **Go to message** do what they say. Ctrl+Tab moves between the tabs.
- **Stories** (Ctrl+2) lists the people and channels with stories, new ones first. Enter lists someone's stories; Enter on one opens its photo or video and reads its caption. **Post a photo story** posts one for 24 hours, for your contacts, close friends or everybody.
- **Groups and channels**: Ctrl+Shift+N makes one and adds your contacts. A group's or channel's menu (Applications key) has its people (to message, remove or make admins), adding people, the invite link, and its name and description.
- **Attach** (Alt+A) sends files, a contact, a new poll or quiz, a sticker or a saved GIF.
- **Contacts** and **Add a contact** are in the Settings section.
- **Voice messages** play right in the window: Enter plays or pauses, Left and Right Arrow go back or on 5 seconds, **Ctrl+S** plays them 1, 1.5, 2, 2.5 or 3 times faster without a higher voice, and **Alt+V** shows what one says, as Telegram writes it out (unlimited with Telegram Premium; without it, a few tries a week).
- **Several messages at once**: Space selects or unselects a message; **Alt+F** then forwards all of them, to one chat or several, and **Delete** deletes them. Escape clears the selection.
- **Inline bots**: type `@gif cats`, `@wiki NVDA` or another inline bot's name and what you want at the start of the message box. Up and Down Arrow go through what it found, and Enter sends one.
- **Export chat…** in a chat's menu writes the whole chat to a text file, oldest message first.
- **Saved from a chat…** in Saved Messages' menu shows the messages you saved from one chat.
- **Several accounts**: **Ctrl+Shift+A** (or **Accounts** in the Settings section) switches to another account or adds one. New messages and calls arrive on all of them; one from an account the window does not show starts with that account's name.

## Voice messages

**Ctrl+R** starts recording. Press it again to stop and listen to what you recorded, **Ctrl+Shift+R** to send, **Ctrl+Shift+D** to pause and go on, and **Ctrl+D** or Escape to throw it away. A voice message goes to the chat, topic or comments that were open when you started, as a reply if you were replying.

Voice messages are recorded at 48 kHz, in mono or, for a stereo microphone, in stereo, and sent at 128 kbps, much clearer than Telegram's own apps. In NVDA's settings under **Telegram Access** you choose the microphone, stereo, the quality (from Telegram's usual 32 kbps up to 192 kbps for music) and how loud voice messages play.

Press **Ctrl+/** in the window for every key. The most used:

| Keys | What they do |
| --- | --- |
| Enter | In the chat list, open the chat. On a message, play its voice message, or open its photo, file, poll or comments |
| Ctrl+R, Ctrl+Shift+R | Record a voice message, send it |
| Alt+1, Alt+3, Alt+E | Messages, chat list, message box |
| Alt+2 | First unread message |
| Alt+R, Alt+F, Alt+Y | Reply, forward, react |
| Alt+C, Ctrl+C | Open the message's text to read it by character or word, copy it |
| Alt+D, Alt+L | Download to the Downloads folder, open a link |
| Ctrl+J | How far downloads and uploads are. Files that take a while also say so by themselves at 25, 50 and 75 percent |
| Delete | Delete the message, for everyone or for you |
| Up Arrow in the empty message box | Edit your last message |
| / at the start, @, :name | In the message box: a bot's commands, people to mention in a group, emoji (such as :smile or :senyum) |
| Applications key | Everything else you can do with a chat or message |
| Ctrl+N | New chat: a name, @username, phone number or t.me link |
| NVDA+Ctrl+Tab | To WhatsApp Access's window, and back from it (only in these two windows) |
| F6, F7, F8 | Choose a volume (sound effects, notifications, voice messages, the other person in a call), then lower or raise it, as in WhatsApp Access |
| Alt+U | Next unread chat |
| Alt+Shift+1 to Alt+Shift+6 | All, Unread, Personal, Groups, Channels, Bots |
| Alt+Shift+7 to Alt+Shift+9 | Your first three Telegram folders; all of them are in the Filter choice |
| Ctrl+F | Search messages in the open chat, topic or comments, and go to one |
| Alt+4 | Pinned messages |
| Ctrl+Shift+M, Ctrl+Shift+Y | Next unread mention, next new reaction to your messages |
| Alt+Q | On a reply, go to the message it answers |
| Alt+P | Read the text in a photo, with Windows' OCR |
| Alt+M | Save the message to Saved Messages |
| Alt+K | Copy the message's link (channels and supergroups) |
| Ctrl+Shift+F | Search messages in all your chats, and go to one |
| Ctrl+Shift+Enter, Ctrl+Alt+Enter | In the message box: send silently, schedule the message |
| Ctrl+B, Ctrl+I, Ctrl+Shift+X, Ctrl+Shift+M, Ctrl+Shift+P | In the message box: bold, italic, strikethrough, monospace, spoiler |

## With WhatsApp Access

Telegram Access and [WhatsApp Access](https://github.com/InfiArtt/whatsapp-access) work as one when both are installed:

- **One set of call keys.** NVDA+Alt+A answers or brings back the call, NVDA+Alt+H declines or ends it and NVDA+Alt+M turns your microphone off or on, whichever of the two the call is in. If both ever had a call, the key works on the one that got it from NVDA first.
- **NVDA+Ctrl+Tab moves between the two windows.** In the Telegram window it opens WhatsApp Access's, and in WhatsApp Access's it comes back here, opening the other first if it was not open yet.
- **One window at a time.** The window you leave is hidden once the other is in front, so Escape closes only the one you are in. A hidden window is not closed: NVDA+Ctrl+Tab, or its own key, brings it back as you left it. A window with one of its dialogs open stays.
- **Elsewhere nothing changes.** Outside these two windows, NVDA+Ctrl+Tab goes to NVDA and the program as before.
- Without WhatsApp Access, NVDA+Ctrl+Tab says it is not installed, or that it is installed but not running.

## Settings

The **Settings** section in the window has:

- your profile: name, bio and username;
- privacy: last seen, phone number, profile photo, bio, date of birth, forwards, calls, and who can add you to groups;
- account: Telegram's notifications for personal chats, groups and channels, auto-deleting messages in new chats, when to delete your account if you are away, when to log out devices you don't use, archiving chats from people not in your contacts, hiding when you read messages, and sensitive content;
- the devices where you are logged in (you can log out others), blocked people, and your contacts.

A message's menu also has who read it (in small groups) and who reacted; a chat's menu has its scheduled messages, auto-delete for new messages (a day, a week or a month), clearing its history for you, and marking all chats as read. What you write in a chat and leave unsent is kept as a draft, in Telegram's other apps too.

The add-on's own settings are in NVDA's settings under **Telegram Access**, laid out as WhatsApp Access's: the language and which new messages are read out, then a button for each group:

- **Connection and API ID**: connecting when NVDA starts, checking for a new version once a day (with a button to check now), and your own API ID if you want one.
- **Reading out and hints**: how new messages are read out (in full, only who sent it, or only the sound), hints about which keys to press, and playing the next voice message when one ends.
- **Sounds and volumes**: the sound for new messages in personal chats and in groups (Classic, Bell, Kalimba, Flute, none, or a WAV file of your own), a folder where your own WAV files replace any of the add-on's sounds, and three volumes.
- **Microphone, speaker and voice messages**: which microphone records, which speaker or headphones play voice messages, playback speed, stereo, and quality.
- **Translation**: the languages for **Ctrl+T**, which reads a message in your language (twice: shows it) or, in the message box, translates what you wrote (Ctrl+T again gives your words back). Text goes to Google Translate only when you press Ctrl+T.

## Updates

Telegram Access looks for a new version on its GitHub releases once a day, if you leave that on. When there is one, it shows what is new and asks; **Download and install** gets it, checks it against GitHub's checksum, and installs it with NVDA's own installer, which then asks to restart NVDA. **Check for updates** in the Settings section looks now.

## Calls

Voice calls between two people work as in Telegram's apps, with NVDA 2026.1 or later (64-bit).

- **Ctrl+Shift+C** in a person's chat, the **Voice call** button beside their name, or **Voice call** in the chat's menu calls them. NVDA says when it rings, connects and ends, and why it ended (declined, busy, no answer).
- When someone calls, the ringtone plays and NVDA says who is calling. In another program you stay where you are; in the Telegram window the call comes forward at once, with **Answer**, **Decline** and **Decline with a message** (Telegram's quick answers, or your own).
- From any program: **NVDA+Alt+A** answers, or brings the call's window back; **NVDA+Alt+H** declines or ends the call; **NVDA+Alt+M** turns your microphone off or on. These are WhatsApp Access's keys too: with both add-ons, each key works on whichever has the call.
- The call's window has the same buttons, **Ctrl+M** to mute, **Ctrl+K** for the call's encryption key (the same four emoji on both sides mean it is secure), **Ctrl+I** for how long the call has lasted, and a choice of microphone and speaker that works during the call. Escape hides the window; the call goes on.
- During a call, the top of the Telegram window has **Return to call** and **Mute microphone**, as in WhatsApp Access.
- If you move these keys in NVDA's Input Gestures dialog, the buttons and hints name your keys instead.
- **Calls** in the Settings section lists your last calls, to call back or write.

Use headphones: through loudspeakers the other person may hear NVDA. The ringtone is in **Sounds and volumes**. Calls use ntgcalls, Telegram's call library (LGPL-3), which makes the add-on about 12 MB larger. Faster voice messages use Sonic (Apache 2.0).

## Not yet

- Video calls and group voice chats.
- Posting video stories, and secret chats.

## Your login and privacy

Telegram Access keeps your login in your Windows account's local data folder (`%LOCALAPPDATA%\NVDA Telegram Access`, and an `accounts` folder in it for the accounts you add), never in NVDA's settings. Anyone who has that file can use your Telegram, so don't share it. **Settings, Log out of Telegram here** removes it, and so does logging out this device from another Telegram app.

It never keeps your login code or two-step verification password. Files you open from messages are marked as downloaded from the internet, so Windows checks them, and files that could run programs are never opened, only saved.

## Building

To build the add-on, run `python build_addon.py`. The first build downloads Opus, the sound codec of voice messages, from Xiph and compiles it with Zig (`pip install -e ".[dev]"` installs Zig); that takes several minutes once. It puts InfiArtt's API ID in from the `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` environment variables, or from `telegram_api.json` in the repository's root folder (`{"api_id": 12345, "api_hash": "..."}`). Git ignores that file: never commit the API hash. Without them, the add-on asks each user for their own. `python build_addon.py --local` also puts them in the `addon` folder, to try the add-on from NVDA's developer scratchpad.

## License

GNU General Public License, version 2 or later. Telethon, the library that talks to Telegram, is under the MIT license, and Opus, which records and plays voice messages, under a BSD license; their licenses and those of the libraries Telethon needs are in the add-on's `lib` folder.
