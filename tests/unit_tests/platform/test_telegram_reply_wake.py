from types import SimpleNamespace

import pytest
import telegram

from langbot.pkg.platform.adapters.telegram.event_converter import TelegramEventConverter
from langbot.pkg.platform.botmgr import RuntimeBot
from langbot_plugin.api.entities.builtin.platform.events import MessageReceivedEvent
from langbot_plugin.api.entities.builtin.platform.message import At, Plain, Quote


BOT = telegram.User(id=100, first_name='Whale', username='whale_bot', is_bot=True)
SENDER = telegram.User(id=200, first_name='Alex', is_bot=False)
OTHER_BOT = telegram.User(id=300, first_name='Whale', username='another_bot', is_bot=True)
MENTION = {'text': 'hello @whale_bot', 'entities': [{'type': 'mention', 'offset': 6, 'length': 10}]}


async def convert(*, author=BOT, chat_type='supergroup', original=None, **incoming):
    chat = {'id': 200 if chat_type == 'private' else -100123, 'type': chat_type}
    message = {'message_id': 42, 'date': 1700000001, 'chat': chat, 'from': SENDER.to_dict(), **incoming}
    if author is not None:
        message['reply_to_message'] = {
            'message_id': 41,
            'date': 1700000000,
            'chat': chat,
            'from': author.to_dict(),
            **(original or {'text': 'original answer'}),
        }
    update = telegram.Update.de_json({'update_id': 1, 'message': message}, bot=None)
    bot = SimpleNamespace(id=BOT.id, first_name=BOT.first_name, username=BOT.username)
    event = await TelegramEventConverter.target2yiri(update, bot, BOT.username)
    assert isinstance(event, MessageReceivedEvent)
    fields = RuntimeBot._augment_event_data(event.model_dump(), BOT.username)
    return event.message_chain, fields


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ('chat_type', 'incoming', 'original', 'expected_text', 'expected_quote'),
    [
        ('group', {'text': 'why?'}, None, 'why?', 'original answer'),
        ('supergroup', MENTION, None, 'hello ', 'original answer'),
        (
            'supergroup',
            {'text': 'explain', 'is_topic_message': True, 'message_thread_id': 12},
            {
                'photo': [{'file_id': 'image', 'file_unique_id': 'unique', 'width': 50, 'height': 50}],
                'caption': 'a chart',
            },
            'explain',
            'a chart',
        ),
    ],
)
async def test_group_reply_to_bot_routes_once_and_preserves_quote(
    chat_type, incoming, original, expected_text, expected_quote
):
    chain, fields = await convert(chat_type=chat_type, original=original, **incoming)

    assert fields['is_at_bot'] is True
    assert fields['message_text'] == expected_text
    assert [(part.target, part.display) for part in chain if isinstance(part, At)] == [(BOT.username, BOT.first_name)]
    (quote,) = [part for part in chain if isinstance(part, Quote)]
    assert (quote.id, quote.sender_id, quote.group_id) == (41, BOT.id, -100123)
    assert [part.text for part in quote.origin if isinstance(part, Plain)] == [expected_quote]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    'options',
    [
        pytest.param({'author': None}, id='ordinary-message'),
        pytest.param({'author': SENDER}, id='self-reply'),
        pytest.param({'author': telegram.User(400, 'Sam', False)}, id='other-user'),
        pytest.param({'author': OTHER_BOT}, id='other-bot-same-name'),
        pytest.param({'chat_type': 'private'}, id='private-reply'),
        pytest.param({'is_automatic_forward': True}, id='incoming-automatic-forward'),
        pytest.param({'original': {'text': 'channel post', 'is_automatic_forward': True}}, id='forwarded-post'),
        pytest.param(
            {
                'is_topic_message': True,
                'message_thread_id': 41,
                'original': {'forum_topic_created': {'name': 'News', 'icon_color': 7322096}},
            },
            id='topic-root',
        ),
    ],
)
async def test_message_without_bot_address_does_not_wake(options):
    chain, fields = await convert(text='hello', **options)

    assert fields['is_at_bot'] is False
    assert At not in chain
    assert fields['message_text'] == 'hello'


@pytest.mark.asyncio
async def test_reply_alias_keeps_route_identity(monkeypatch):
    monkeypatch.setenv('TELEGRAM_REPLY_ALIAS_whale_bot', 'Whale Persona')
    chain, fields = await convert(text='why?')
    assert fields['is_at_bot'] is True
    assert chain.get_first(At).display == 'Whale Persona'


@pytest.mark.asyncio
@pytest.mark.parametrize('author', [None, OTHER_BOT])
async def test_explicit_mention_still_routes_without_reply_to_bot(author):
    chain, fields = await convert(author=author, **MENTION)

    assert fields['is_at_bot'] is True
    assert fields['message_text'] == 'hello '
    assert [part.target for part in chain if isinstance(part, At)] == [BOT.username]
