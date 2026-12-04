"""ConsoleProvider: development only; prints the whole email instead of sending it.

It writes to a stream (stdout by default), never through logging, because rules.md §8
forbids logging email bodies. Production refuses it (tests/unit/test_production_settings.py).
"""

import email
import io
import logging

from apps.providers.console import ConsoleProvider
from tests.helpers import make_email_message as make_message


def test_prints_the_email_it_would_send():
    stream = io.StringIO()
    message = make_message()

    result = ConsoleProvider(stream=stream).send(message)

    output = stream.getvalue()
    parsed = email.message_from_string(output.split("\n" + "-" * 79)[0])
    assert parsed["Subject"] == "Your order ORD-1001"
    assert parsed["From"] == "shop@example.com"
    assert parsed["To"] == "user@example.com"
    assert "Hi John" in output
    assert "<p>Hi John</p>" in output
    assert result.provider == "console"
    assert parsed["Message-ID"] == f"<{result.provider_message_id}>"


def test_writes_to_stdout_by_default(capsys):
    ConsoleProvider().send(make_message())
    assert "Your order ORD-1001" in capsys.readouterr().out


def test_never_logs_the_email(caplog):
    caplog.set_level(logging.DEBUG)
    ConsoleProvider(stream=io.StringIO()).send(make_message())
    assert "Hi John" not in caplog.text
    assert "user@example.com" not in caplog.text
