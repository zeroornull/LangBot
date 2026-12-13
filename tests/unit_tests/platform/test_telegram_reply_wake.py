from types import SimpleNamespace

import pytest
import telegram

from langbot.pkg.pipeline.resprule.rules.atbot import AtBotRule
from langbot.pkg.platform.adapters.telegram.event_converter import TelegramEventConverter
from langbot.pkg.platform.botmgr import RuntimeBot
from langbot_plugin.api.entities.builtin.platform.events import MessageEditedEvent, MessageReceivedEvent
from langbot_plugin.api.entities.builtin.platform.message import At, Plain, Quote


BOT = telegram.User(id=100, first_name='Whale', username='whale_bot', is_bot=True)
SENDER = telegram.User(id=200, first_name='Alex', is_bot=False)
OTHER_BOT = telegram.User(id=300, first_name='Whale', username='another_bot', is_bot=True)
MENTION = {'text': 'hello @whale_bot', 'entities': [{'type': 'mention', 'offset': 6, 'length': 10}]}


def make_update(*, author=BOT, chat_type='supergroup', original=None, edited=False, **incoming):
    chat = {'id': SENDER.id if chat_type == 'private' else -100123, 'type': chat_type}
    message = {
        'message_id': 42,
        'date': 1700000001,
        'chat': chat,
        'from': SENDER.to_dict(),
        'text': 'why?',
        **incoming,
    }
    if author is not None:
        message['reply_to_message'] = {
            'message_id': 41,
            'date': 1700000000,
            'chat': chat,
            'from': author.to_dict(),
            **(original or {'text': 'original answer'}),
        }
    if edited:
        message['edit_date'] = 1700000002
    return telegram.Update.de_json({'update_id': 1, 'edited_message' if edited else 'message': message}, bot=None)


async def convert(update):
    bot = SimpleNamespace(id=BOT.id, first_name=BOT.first_name, username=BOT.username)
    return await TelegramEventConverter.target2yiri(update, bot, BOT.username)


def assert_route(event, *, mentioned, text):
    assert isinstance(event, MessageReceivedEvent)
    filters = [{'field': 'is_at_bot', 'value': mentioned}, {'field': 'message_text', 'value': text}]
    assert RuntimeBot._match_event_filters(event, filters, bot_account_id=BOT.username)


@pytest.mark.asyncio
@pytest.mark.parametrize('respond_at', [False, True])
async def test_group_reply_to_bot_respects_at_bot_rule(respond_at):
    event = await convert(make_update())
    assert_route(event, mentioned=True, text='why?')
    query = SimpleNamespace(adapter=SimpleNamespace(bot_account_id=BOT.username))

    result = await AtBotRule(None).match('why?', event.message_chain, {'at': respond_at}, query)

    assert result.matching is respond_at
    assert At not in result.replacement
    assert Quote in result.replacement


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ('incoming', 'expected_text', 'expected_quote'),
    [
        ({'chat_type': 'group', 'message_thread_id': 41}, 'why?', 'original answer'),
        ({'author': telegram.User(BOT.id, 'Old name', True)}, 'why?', 'original answer'),
        (MENTION, 'hello ', 'original answer'),
        (
            {'text': '/help@whale_bot', 'entities': [{'type': 'bot_command', 'offset': 0, 'length': 15}]},
            '/help',
            'original answer',
        ),
        (
            {
                'is_topic_message': True,
                'message_thread_id': 12,
                'original': {
                    'photo': [{'file_id': 'image', 'file_unique_id': 'unique', 'width': 50, 'height': 50}],
                    'caption': 'a chart',
                },
            },
            'why?',
            'a chart',
        ),
    ],
    ids=['group', 'same-id-without-username', 'explicit-mention', 'addressed-command', 'topic-reply-to-photo'],
)
async def test_group_reply_to_bot_routes_once_and_preserves_quote(incoming, expected_text, expected_quote):
    event = await convert(make_update(**incoming))

    assert_route(event, mentioned=True, text=expected_text)
    chain = event.message_chain
    assert [(part.target, part.display) for part in chain if isinstance(part, At)] == [(BOT.username, BOT.first_name)]
    (quote,) = [part for part in chain if isinstance(part, Quote)]
    assert (quote.id, quote.sender_id, quote.group_id) == (41, BOT.id, -100123)
    assert [part.text for part in quote.origin if isinstance(part, Plain)] == [expected_quote]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    'incoming',
    [
        pytest.param({'author': None}, id='ordinary-message'),
        pytest.param({'author': SENDER}, id='self-reply'),
        pytest.param({'author': telegram.User(400, 'Sam', False)}, id='other-user'),
        pytest.param({'author': OTHER_BOT}, id='other-bot-same-name'),
        pytest.param({'chat_type': 'private'}, id='private-reply'),
        pytest.param({'is_automatic_forward': True}, id='incoming-automatic-forward'),
        pytest.param({'original': {'text': 'channel post', 'is_automatic_forward': True}}, id='forwarded-post'),
        pytest.param(
            {'original': {'text': 'channel post', 'sender_chat': {'id': -100456, 'type': 'channel'}}},
            id='sent-on-behalf-of-channel',
        ),
        pytest.param(
            {
                'is_topic_message': True,
                'message_thread_id': 41,
                'original': {'forum_topic_created': {'name': 'News', 'icon_color': 7322096}},
            },
            id='topic-creation',
        ),
    ],
)
async def test_non_target_messages_stay_unaddressed(incoming):
    event = await convert(make_update(**incoming))

    assert_route(event, mentioned=False, text='why?')
    assert At not in event.message_chain
    assert Quote not in event.message_chain


@pytest.mark.asyncio
@pytest.mark.parametrize('author', [None, OTHER_BOT])
async def test_explicit_mention_still_routes_without_implicit_mention(author):
    event = await convert(make_update(author=author, **MENTION))

    assert_route(event, mentioned=True, text='hello ')
    assert [part.target for part in event.message_chain if isinstance(part, At)] == [BOT.username]
    assert Quote not in event.message_chain


@pytest.mark.asyncio
async def test_editing_a_reply_does_not_add_a_mention_or_quote():
    event = await convert(make_update(edited=True))

    assert isinstance(event, MessageEditedEvent)
    assert At not in event.new_content
    assert Quote not in event.new_content
    assert str(event.new_content) == 'why?'
