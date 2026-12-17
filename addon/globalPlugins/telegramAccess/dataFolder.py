# Telegram Access add-on
# Copyright (C) 2026 InfiArtt
# This file is covered by the GNU General Public License.

"""Where the add-on keeps the Telegram login and downloaded files.

An installed NVDA keeps them in the Windows account's LocalAppData folder, not in NVDA's configuration folder:
NVDA's "Use currently saved settings during sign-in and on secure screens" copies that whole folder to Program
Files, where every account on the computer can read it, and the login is as good as the password. Being outside
the add-on's own folder, it also stays through updates. A portable NVDA keeps it with its own configuration.
It imports nothing from NVDA at load time, so the tests can run it.
"""

import os

DATA_NAME = "telegramAccess"
# The folder in LocalAppData, for an installed NVDA.
LOCAL_DATA_NAME = "NVDA Telegram Access"
SESSION_FILE = "session.txt"


def addonDataPath() -> str:
	"""The folder for the add-on's data: LocalAppData for an installed NVDA, else the configuration.

	:return: The folder, or "" outside NVDA, as in the tests.
	"""
	try:
		import config
		import globalVars
	except ImportError:
		return ""
	localAppData = os.environ.get("LOCALAPPDATA", "")
	isInstalledCopy = getattr(config, "isInstalledCopy", None)
	if localAppData and isInstalledCopy is not None and isInstalledCopy():
		return os.path.join(localAppData, LOCAL_DATA_NAME)
	return os.path.join(globalVars.appArgs.configPath, DATA_NAME)


def readSession(folder: str) -> str:
	"""The saved login, as Telethon's session string, or "" when the user has not logged in here."""
	try:
		with open(os.path.join(folder, SESSION_FILE), encoding="ascii") as stream:
			return stream.read().strip()
	except OSError:
		return ""


def writeSession(folder: str, session: str) -> None:
	"""Save the login, replacing the file in one step so a crash never leaves half of it."""
	os.makedirs(folder, exist_ok=True)
	path = os.path.join(folder, SESSION_FILE)
	temporary = path + ".new"
	with open(temporary, "w", encoding="ascii") as stream:
		stream.write(session)
	os.replace(temporary, path)


def forgetSession(folder: str) -> None:
	"""Remove the saved login, after logging out."""
	try:
		os.remove(os.path.join(folder, SESSION_FILE))
	except OSError:
		pass


def downloadsPath(folder: str) -> str:
	"""Where files from messages are downloaded to open them."""
	return os.path.join(folder, "downloads")


ACCOUNTS_FOLDER = "accounts"


def extraAccounts(folder: str) -> list[str]:
	"""The folders of the accounts added after the first, oldest first; each keeps its own login and files.

	The first account stays in the add-on's folder itself, as before there could be more.
	"""
	parent = os.path.join(folder, ACCOUNTS_FOLDER)
	try:
		names = sorted(os.listdir(parent))
	except OSError:
		return []
	return [os.path.join(parent, name) for name in names if os.path.isdir(os.path.join(parent, name))]


def newAccountFolder(folder: str, now: float) -> str:
	"""A new, empty folder for one more account, named so the accounts stay in the order they were added."""
	parent = os.path.join(folder, ACCOUNTS_FOLDER)
	stamp = int(now * 1000)
	while os.path.exists(os.path.join(parent, f"{stamp:015d}")):
		stamp += 1
	path = os.path.join(parent, f"{stamp:015d}")
	os.makedirs(path)
	return path


def removeAccountFolder(path: str) -> None:
	"""Remove an account that was logged out, with its downloads."""
	import shutil

	shutil.rmtree(path, ignore_errors=True)
