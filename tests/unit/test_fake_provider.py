"""FakeProvider: sends nothing, records every send per notification (testing-strategy.md §11).

Fault injection (latency, transient/permanent rates, timeouts) arrives in Phase 4.
"""

import uuid

from apps.providers.fake import FakeProvider
from tests.helpers import make_email_message as make_message


def test_records_each_send_per_notification():
    provider = FakeProvider()
    notification_id = uuid.uuid4()
    first = make_message(notification_id=str(notification_id))

    provider.send(first)
    provider.send(first)
    provider.send(make_message())

    assert provider.sends_for(notification_id) == 2
    assert provider.sends_for(str(notification_id)) == 2
    assert provider.messages_for(notification_id) == [first, first]


def test_an_unknown_notification_has_no_sends():
    assert FakeProvider().sends_for(uuid.uuid4()) == 0
    assert FakeProvider().messages_for(uuid.uuid4()) == []


def test_each_send_gets_its_own_message_id():
    provider = FakeProvider()
    message = make_message()

    first = provider.send(message)
    second = provider.send(message)

    assert first.provider == "fake"
    assert first.provider_message_id.startswith("fake-")
    assert first.provider_message_id != second.provider_message_id


def test_reset_forgets_every_send():
    provider = FakeProvider()
    message = make_message()
    provider.send(message)

    provider.reset()

    assert provider.sends_for(message.notification_id) == 0
