"""Client-supplied templates cannot escape the Jinja2 sandbox (PRD NFR-S5, acceptance 5)."""

from types import SimpleNamespace

import pytest

from apps.core.exceptions import TemplateError
from apps.email_templates.rendering import render_email, validate_template

ESCAPE_PAYLOADS = [
    "{{ ''.__class__.__mro__ }}",
    "{{ ''.__class__.__mro__[1].__subclasses__() }}",
    "{{ cycler.__init__.__globals__.os.popen('id').read() }}",
    "{{ lipsum.__globals__['os'] }}",
    "{{ self.__init__.__globals__ }}",
    "{{ request.application.__globals__ }}",
    "{{ '{0.__class__}'.format('') }}",
    "{% set ns = namespace() %}{{ ns.__class__ }}",
    "{{ [].append(1) }}",  # the immutable sandbox blocks mutating methods
    "{% include 'other.html' %}",  # no loader: templates can't read files
    "{% for i in range(100001) %}{% endfor %}",  # the sandbox caps range()
]


@pytest.mark.parametrize("payload", ESCAPE_PAYLOADS)
@pytest.mark.parametrize("field", ["subject", "html_body", "text_body"])
def test_escape_attempts_fail_to_render(payload, field):
    template = SimpleNamespace(subject="Hi", html_body="<p>Hi</p>", text_body="Hi")
    setattr(template, field, payload)

    with pytest.raises(TemplateError):
        render_email(template, {"name": "x"})


@pytest.mark.parametrize("payload", ESCAPE_PAYLOADS)
def test_payloads_are_valid_syntax_so_the_sandbox_is_what_stops_them(payload):
    validate_template(subject="Hi", html_body=payload)
