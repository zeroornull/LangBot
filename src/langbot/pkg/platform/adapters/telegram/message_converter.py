"""Telegram message conversion for Omni events."""

import telegram

from langbot_plugin.api.entities.builtin.platform import message as platform_message
from langbot.pkg.platform.sources.telegram import TelegramMessageConverter

__all__ = ['TelegramMessageConverter', 'apply_bot_reply_mention']


def apply_bot_reply_mention(
    chain: platform_message.MessageChain, message: telegram.Message, bot: telegram.Bot, bot_account_id: str
) -> None:
    """Treat a direct group reply to this bot as a mention and retain the quoted message."""
    reply = getattr(message, 'reply_to_message', None)
    if (
        reply is None
        or message.chat.type not in ('group', 'supergroup')
        or message.is_automatic_forward
        or reply.is_automatic_forward
        or message.sender_chat is not None
        or reply.sender_chat is not None
        or reply.forum_topic_created
        or reply.from_user is None
        or not reply.from_user.is_bot
        or reply.from_user.id != bot.id
    ):
        return

    # The shared converter already emits one bot At for explicit mentions and addressed commands.
    mention = chain.get_first(platform_message.At)
    if isinstance(mention, platform_message.At):
        mention.display = bot.first_name
    else:
        chain.insert(0, platform_message.At(target=bot_account_id, display=bot.first_name))

    text = reply.text or reply.caption
    chain.append(
        platform_message.Quote(
            id=reply.message_id,
            group_id=message.chat.id,
            sender_id=reply.from_user.id,
            target_id=message.chat.id,
            origin=platform_message.MessageChain([platform_message.Plain(text=text)] if text else []),
        )
    )
