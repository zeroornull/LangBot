"""Access rules for launcher ids that name a forum topic.

Ordinary supergroup replies are not stored as ``{chat}#{thread}``. A real
topic still is, and a rule for the chat covers every topic of that chat.
"""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from langbot.pkg.message_policy import schema
from langbot.pkg.message_policy.runtime import MessagePolicyRuntime

GROUP_ID = '-1001234567890'
THREAD_ID = '12345'
TOPIC_ID = f'{GROUP_ID}#{THREAD_ID}'
OTHER_TOPIC = f'{GROUP_ID}#1'
OTHER_GROUP_ID = '-100999'
SENDER_ID = '4242'


def _runtime(mode: str, entries: list[str]) -> MessagePolicyRuntime:
    policy = schema.neutral_policy()
    policy['trigger']['access-control'] = {'mode': mode, 'blacklist': [], 'whitelist': []}
    policy['trigger']['access-control'][mode] = entries
    return MessagePolicyRuntime(SimpleNamespace(logger=Mock()), policy)


@pytest.mark.parametrize(
    ('mode', 'entries', 'launcher_type', 'launcher_id', 'sender_id', 'allowed'),
    [
        ('whitelist', [f'group_{GROUP_ID}'], 'group', TOPIC_ID, SENDER_ID, True),
        ('whitelist', [f'group_{GROUP_ID}'], 'group', OTHER_TOPIC, SENDER_ID, True),
        ('whitelist', [f'group_{GROUP_ID}'], 'group', GROUP_ID, SENDER_ID, True),
        ('whitelist', [f'group_{GROUP_ID}'], 'group', f'{OTHER_GROUP_ID}#{THREAD_ID}', SENDER_ID, False),
        ('whitelist', [f'group_{GROUP_ID}'], 'group', OTHER_GROUP_ID, SENDER_ID, False),
        ('blacklist', [f'group_{GROUP_ID}'], 'group', TOPIC_ID, SENDER_ID, False),
        ('blacklist', [f'group_{GROUP_ID}'], 'group', OTHER_TOPIC, SENDER_ID, False),
        ('blacklist', [f'group_{GROUP_ID}'], 'group', GROUP_ID, SENDER_ID, False),
        ('blacklist', [f'group_{GROUP_ID}'], 'group', f'{OTHER_GROUP_ID}#7', SENDER_ID, True),
        ('whitelist', [f'group_{TOPIC_ID}'], 'group', TOPIC_ID, SENDER_ID, True),
        ('whitelist', [f'group_{TOPIC_ID}'], 'group', OTHER_TOPIC, SENDER_ID, False),
        ('whitelist', [f'group_{TOPIC_ID}'], 'group', GROUP_ID, SENDER_ID, False),
        ('blacklist', [f'group_{TOPIC_ID}'], 'group', TOPIC_ID, SENDER_ID, False),
        ('blacklist', [f'group_{TOPIC_ID}'], 'group', OTHER_TOPIC, SENDER_ID, True),
        ('blacklist', [f'group_{TOPIC_ID}'], 'group', GROUP_ID, SENDER_ID, True),
        # Same list, same mode: the chat entry already covers every topic.
        ('whitelist', [f'group_{GROUP_ID}', f'group_{TOPIC_ID}'], 'group', OTHER_TOPIC, SENDER_ID, True),
        ('blacklist', [f'group_{GROUP_ID}', f'group_{TOPIC_ID}'], 'group', OTHER_TOPIC, SENDER_ID, False),
        ('whitelist', ['group_*'], 'group', TOPIC_ID, SENDER_ID, True),
        ('blacklist', ['group_*'], 'group', TOPIC_ID, SENDER_ID, False),
        ('whitelist', ['person_*'], 'group', TOPIC_ID, SENDER_ID, False),
        ('whitelist', ['person_*'], 'person', '456#7', '456', True),
        ('whitelist', [f'*_{GROUP_ID}'], 'group', TOPIC_ID, SENDER_ID, True),
        ('blacklist', [f'*_{GROUP_ID}'], 'group', TOPIC_ID, SENDER_ID, False),
        ('whitelist', [f'*_{SENDER_ID}'], 'group', TOPIC_ID, SENDER_ID, True),
        ('whitelist', [f'*_{THREAD_ID}'], 'group', TOPIC_ID, SENDER_ID, False),
        ('whitelist', ['person_456'], 'person', '456#7', '456', True),
        ('whitelist', ['person_456#7'], 'person', '456#8', '456', False),
        ('whitelist', ['person_456#7'], 'person', '456', '456', False),
        ('blacklist', ['person_456'], 'person', '456#7', '999', False),
        ('whitelist', ['group_-100'], 'group', TOPIC_ID, SENDER_ID, False),
        ('whitelist', ['group_oc_chat'], 'group', 'oc_chat_omt_topic', SENDER_ID, False),
        ('whitelist', ['group_100'], 'group', 100, 9, True),
        ('whitelist', ['*_9'], 'group', 100, 9, True),
        ('blacklist', ['person_7'], 'person', 7, 9, False),
    ],
)
def test_topic_session_access_rules(mode, entries, launcher_type, launcher_id, sender_id, allowed):
    verdict = _runtime(mode, entries).check_access(launcher_type, launcher_id, sender_id)

    assert verdict.allowed is allowed
    if not allowed:
        assert verdict.console_notice == f'Ignore message according to access control: {launcher_type}_{launcher_id}'
    else:
        assert verdict.console_notice == ''
