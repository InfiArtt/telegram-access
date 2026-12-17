# Contributing to Telegram Access

## Building and testing

On Windows, from the repository's folder:

- Install: `python -m venv .venv`, then `.venv\Scripts\python -m pip install -e ".[dev]"`.
- Test: `.venv\Scripts\python -m pytest`.
- Lint: `.venv\Scripts\ruff check .` and `.venv\Scripts\ruff format --check .`.
- Build: `python build_addon.py` writes `dist\telegramAccess-<version>.nvda-addon`. The first build downloads
  Telethon and ntgcalls into `addon\globalPlugins\telegramAccess\lib` and compiles libopus and Sonic with Zig, which takes a
  while; later builds reuse them.

## The add-on's API ID and hash

Telegram gives every app an API ID and API hash at [my.telegram.org](https://my.telegram.org). They are **never
committed**: `telegram_api.json` and `builtInApi.py` are in `.gitignore`.

- For your own builds, write `telegram_api.json` in the repository's folder: `{"api_id": 12345, "api_hash": "…"}`.
  `python build_addon.py --local` also writes `builtInApi.py` into `addon\`, to try the add-on from NVDA's
  scratchpad.
- For releases, the same two values are the repository's secrets `TELEGRAM_API_ID` and `TELEGRAM_API_HASH`
  (Settings, Secrets and variables, Actions, New repository secret).

The built add-on holds them in `builtInApi.py`, so anyone who unpacks it can read them, as with every Telegram app.
They name the app, not anyone's account: logging in still takes the user's phone, code and password. If Telegram
ever limits this API ID, users can enter their own in the add-on's settings.

## Releasing

1. Raise the version in `pyproject.toml` and `addon/manifest.ini`; they must match.
2. Add a `## <version>` section at the top of `CHANGELOG.md`: it becomes the release's notes, which users read in
   the add-on's update window before installing.
3. Merge to `main`, then tag that commit and push the tag: `git tag v0.2.0`, `git push origin v0.2.0`.

`.github/workflows/release.yml` then checks the tag is on `main` and matches both versions, runs the lint and
tests, builds with the secrets (failing without them), checks the package has the API ID, ntgcalls, libopus and Sonic,
and publishes a GitHub release with the `.nvda-addon` file. Within a day the add-on offers it to its users;
GitHub's SHA-256 of the file is checked before it is installed.
