"""The parts of the Telegram connection that need no network: where messages go and which topic they are in."""

from telegramAccess import telegram
from telethon import errors
from telethon.tl import types


def message(reply_to=None, **extra):
    return types.Message(
        id=extra.pop("id", 50), peer_id=types.PeerChannel(1), date=None, message="", reply_to=reply_to
    )


def test_topic_of_a_message():
    assert telegram._topicOf(message()) == telegram.GENERAL_TOPIC
    inTopic = types.MessageReplyHeader(forum_topic=True, reply_to_msg_id=7)
    assert telegram._topicOf(message(inTopic)) == 7
    answerInTopic = types.MessageReplyHeader(forum_topic=True, reply_to_msg_id=30, reply_to_top_id=7)
    assert telegram._topicOf(message(answerInTopic)) == 7


def test_the_first_message_of_a_topic_is_not_a_quote():
    assert telegram._quotedId(message(types.MessageReplyHeader(forum_topic=True, reply_to_msg_id=7))) is None
    answer = types.MessageReplyHeader(forum_topic=True, reply_to_msg_id=30, reply_to_top_id=7)
    assert telegram._quotedId(message(answer)) == 30
    assert telegram._quotedId(message(types.MessageReplyHeader(reply_to_msg_id=12))) == 12
    assert telegram._quotedId(message()) is None


def test_where_a_message_goes():
    target = telegram.TelegramSession._target
    assert target(None, None) == {"reply_to": None}
    assert target(None, 9) == {"reply_to": 9}
    assert target({"kind": "topic", "id": 7}, None) == {"reply_to": 7}
    assert target({"kind": "topic", "id": telegram.GENERAL_TOPIC}, None) == {"reply_to": None}
    assert target({"kind": "topic", "id": 7}, 30) == {"reply_to": 30}
    assert target({"kind": "comments", "id": 100}, None) == {"comment_to": 100}
    assert target({"kind": "comments", "id": 100}, 5) == {"reply_to": 5}


def test_errors_get_codes():
    assert telegram._translate(errors.FloodWaitError(request=None, capture=30)).code == "flood"
    assert telegram._translate(errors.FloodWaitError(request=None, capture=30)).detail == "30"
    assert telegram._translate(errors.SessionPasswordNeededError(request=None)).code == "passwordNeeded"
    assert telegram._translate(errors.SendCodeUnavailableError(request=None)).code == "codeAlreadySent"
    assert telegram._translate(ConnectionError("down")).code == "network"
    assert telegram._translate(TimeoutError()).code == "network"
    assert telegram._translate(ValueError("odd")).code == "unknown"


def test_chat_kinds_and_who_can_write():
    me = types.User(id=1, is_self=True)
    bot = types.User(id=2, bot=True)
    channel = types.Channel(id=3, title="Kanal", photo=types.ChatPhotoEmpty(), date=None, broadcast=True)
    group = types.Channel(id=4, title="Grup", photo=types.ChatPhotoEmpty(), date=None, megagroup=True)
    assert [telegram._chatKind(e) for e in (me, bot, channel, group)] == ["saved", "bot", "channel", "group"]
    assert not telegram._canSend(channel)
    assert telegram._canSend(group)


def test_admins_are_the_creator_and_those_with_admin_rights():
    assert telegram._isAdmin(types.Channel(1, "a", photo=None, date=None, creator=True))
    rights = types.ChatAdminRights(post_messages=True)
    assert telegram._isAdmin(types.Channel(1, "a", photo=None, date=None, admin_rights=rights))
    assert not telegram._isAdmin(types.Channel(1, "a", photo=None, date=None))
    assert not telegram._isAdmin(types.User(1))


def test_paid_messages_say_the_price():
    error = telegram.errors.ForbiddenError(request=None, message="ALLOW_PAYMENT_REQUIRED_800")
    translated = telegram._translate(error)
    assert (translated.code, translated.detail) == ("paidMessages", "800")


def test_voice_to_text_errors():
    premium = telegram.errors.BadRequestError(request=None, message="PREMIUM_ACCOUNT_REQUIRED")
    failed = telegram.errors.BadRequestError(request=None, message="TRANSCRIPTION_FAILED")
    assert telegram._translate(premium).code == "premiumNeeded"
    assert telegram._translate(failed).code == "transcribeFailed"
    assert telegram._translate(errors.PremiumAccountRequiredError(request=None)).code == "premiumNeeded"
