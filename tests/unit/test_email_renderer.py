"""rendering.py: sandboxed rendering, autoescape, undefined variables and syntax errors."""

from types import SimpleNamespace

import pytest

from apps.core.exceptions import TemplateError
from apps.email_templates.rendering import RenderedEmail, render_email, validate_template

CONTEXT = {"customer_name": "John", "order_id": "ORD-1001", "amount": 2500}


def make_template(
    subject="Your order {{ order_id }}",
    html_body="<p>Hi {{ customer_name }}</p>",
    text_body="Hi {{ customer_name }}",
):
    return SimpleNamespace(subject=subject, html_body=html_body, text_body=text_body)


# --- render_email ----------------------------------------------------------------------------


def test_renders_subject_html_and_text():
    assert render_email(make_template(), CONTEXT) == RenderedEmail(
        subject="Your order ORD-1001", html="<p>Hi John</p>", text="Hi John"
    )


def test_a_missing_body_renders_as_an_empty_string():
    assert render_email(make_template(text_body=""), CONTEXT).text == ""


def test_html_is_autoescaped_but_subject_and_text_are_not():
    context = {**CONTEXT, "customer_name": "<script>x</script>", "order_id": "<b>1</b>"}

    rendered = render_email(make_template(), context)

    assert rendered.html == "<p>Hi &lt;script&gt;x&lt;/script&gt;</p>"
    assert rendered.text == "Hi <script>x</script>"
    assert rendered.subject == "Your order <b>1</b>"


def test_filters_work():
    template = make_template(html_body="{{ amount|round|int }} {{ customer_name|upper }}")
    assert render_email(template, CONTEXT).html == "2500 JOHN"


def test_an_undefined_variable_is_a_template_error():
    with pytest.raises(TemplateError) as excinfo:
        render_email(make_template(), {"customer_name": "John"})

    error = excinfo.value
    assert (error.code, error.http_status) == ("template_error", 400)
    assert error.message == "Template variable 'order_id' is undefined."
    assert error.details == {"context": ["Missing variable: order_id"]}


def test_an_undefined_variable_in_a_condition_is_an_error():
    with pytest.raises(TemplateError, match="'vip' is undefined"):
        render_email(make_template(html_body="{% if vip %}VIP{% endif %}"), CONTEXT)


def test_a_missing_attribute_is_a_template_error():
    with pytest.raises(TemplateError):
        render_email(make_template(html_body="{{ order.total }}"), {**CONTEXT, "order": {}})


def test_runtime_errors_become_template_errors():
    with pytest.raises(TemplateError):
        render_email(make_template(html_body="{{ 1 / 0 }}"), CONTEXT)


def test_the_rendered_subject_must_be_a_single_line():
    """Context values must not inject email headers through the subject."""
    context = {**CONTEXT, "order_id": "1\r\nBcc: victim@example.com"}
    with pytest.raises(TemplateError, match="single line"):
        render_email(make_template(), context)


def test_rendering_an_unvalidated_syntax_error_reports_the_line():
    with pytest.raises(TemplateError) as excinfo:
        render_email(make_template(html_body="ok\n{{ broken"), CONTEXT)
    assert excinfo.value.details == {"field": "html_body", "line": 2}


# --- validate_template -----------------------------------------------------------------------


def test_valid_templates_pass():
    validate_template(subject="Hi {{ x }}", html_body="<p>{{ x }}</p>", text_body="")


@pytest.mark.parametrize(
    ("kwargs", "field", "line"),
    [
        ({"subject": "Hi", "html_body": "<p>\n{{ name }}\n{% if %}\n</p>"}, "html_body", 3),
        ({"subject": "Hi {{ name", "html_body": "x"}, "subject", 1),
        ({"subject": "Hi", "text_body": "a\nb\n{% endfor %}"}, "text_body", 3),
    ],
)
def test_syntax_errors_report_the_field_and_line(kwargs, field, line):
    with pytest.raises(TemplateError) as excinfo:
        validate_template(**kwargs)

    assert excinfo.value.details == {"field": field, "line": line}
    assert f"{field} on line {line}" in excinfo.value.message
