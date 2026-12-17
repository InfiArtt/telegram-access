"""WhatsApp Access and Telegram Access share the call keys and NVDA+Control+Tab, whichever gets the key."""

import importlib
import sys
import types

import pytest


@pytest.fixture
def companion(monkeypatch):
    later = []
    wx = types.SimpleNamespace(CallAfter=lambda function, *args: later.append(function))
    log = types.SimpleNamespace(debugWarning=lambda *args, **kwargs: None)
    running = []
    monkeypatch.setitem(sys.modules, "wx", wx)
    monkeypatch.setitem(sys.modules, "logHandler", types.SimpleNamespace(log=log))
    monkeypatch.setitem(sys.modules, "globalPluginHandler", types.SimpleNamespace(runningPlugins=running))
    module = importlib.reload(importlib.import_module("telegramAccess.companion"))
    module.later, module.running = later, running
    return module


def make(module, name, call=False, front=False):
    done = []
    plugin = types.SimpleNamespace()
    plugin.infiArttCompanion = module.Companion(
        addonName=name,
        hasCall=lambda: call,
        answerOrShowCall=lambda: done.append("answer"),
        hangUpCall=lambda: done.append("hang up"),
        toggleCallMute=lambda: done.append("mute"),
        windowInFront=lambda: front,
        showWindow=lambda: done.append("show"),
    )
    module.running.append(plugin)
    return plugin.infiArttCompanion, done


def run(module):
    for function in module.later:
        function()
    module.later.clear()


def test_the_key_answers_the_other_add_ons_call(companion):
    telegram, telegramDone = make(companion, "telegramAccess")
    _whatsApp, whatsAppDone = make(companion, "whatsAppAccess", call=True)
    assert companion.answerOrShowCall(telegram)
    run(companion)
    assert (telegramDone, whatsAppDone) == ([], ["answer"])


def test_own_call_first_and_none_at_all(companion):
    telegram, telegramDone = make(companion, "telegramAccess", call=True)
    make(companion, "whatsAppAccess", call=True)
    assert companion.hangUpCall(telegram)
    run(companion)
    assert telegramDone == ["hang up"]
    lonely, _done = make(companion, "telegramAccess")
    companion.running[:] = [companion.running[-1]]
    assert not companion.answerOrShowCall(lonely)


def test_control_tab_only_in_the_two_windows(companion):
    telegram, _telegramDone = make(companion, "telegramAccess")
    assert not companion.switchHere(telegram)
    companion.running.clear()
    inFront, _done = make(companion, "telegramAccess", front=True)
    assert companion.switchHere(inFront)
    assert companion.switchWindow(inFront) == "whatsAppAccess"
    _whatsApp, whatsAppDone = make(companion, "whatsAppAccess")
    assert companion.switchWindow(inFront) is None
    run(companion)
    assert whatsAppDone == ["show"]
