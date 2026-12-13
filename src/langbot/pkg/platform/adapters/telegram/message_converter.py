"""Telegram Omni message conversion for both event delivery paths."""

import os

import telegram

from langbot_plugin.api.entities.builtin.platform import message as platform_message
from langbot.pkg.platform.sources.telegram import TelegramMessageConverter as _TelegramMessageConverter


class TelegramMessageConverter(_TelegramMessageConverter):
    @staticmethod
    async def target2yiri(
        message: telegram.Message, bot: telegram.Bot, bot_account_id: str
    ) -> platform_message.MessageChain:
        chain = await _TelegramMessageConverter.target2yiri(message, bot, bot_account_id)
        reply = getattr(message, 'reply_to_message', None)
        if reply is None:
            return chain

        # Telegram also uses reply_to_message for the topic creation service message.
        if reply.forum_topic_created or (message.is_topic_message and reply.message_id == message.message_thread_id):
            return chain

        sender = reply.sender_chat or reply.from_user
        chat = message.chat
        text = reply.text or reply.caption
        chain.append(
            platform_message.Quote(
                id=reply.message_id,
                group_id=0 if chat.type == 'private' else chat.id,
                sender_id=sender.id if sender else None,
                target_id=chat.id,
                origin=platform_message.MessageChain([platform_message.Plain(text=text)] if text else []),
            )
        )

        if (
            chat.type in ('group', 'supergroup')
            and not message.is_automatic_forward
            and not reply.is_automatic_forward
            and reply.sender_chat is None
            and reply.from_user
            and reply.from_user.is_bot
            and reply.from_user.id == bot.id
        ):
            # Explicit mentions and addressed commands already produce one At for this bot.
            display = os.getenv(f'TELEGRAM_REPLY_ALIAS_{bot_account_id}') or bot.first_name
            mention = chain.get_first(platform_message.At)
            if isinstance(mention, platform_message.At):
                mention.display = display
            else:
                chain.insert(0, platform_message.At(target=bot_account_id, display=display))

        return chain
