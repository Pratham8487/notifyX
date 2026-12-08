"""Safe rendering of client-supplied templates (PRD FR-3.2, FR-3.3; rules.md §9).

The only place templates are rendered. Everything goes through Jinja2's immutable sandbox:
- no access to private/dunder attributes, `str.format` tricks or mutating methods;
- no loader, so `{% include %}` / `{% extends %}` cannot read files;
- `range()` is capped by the sandbox;
- StrictUndefined: a missing variable is an error, never a silent empty string;
- HTML bodies are autoescaped; the subject and text body are plain text.

Known limit: the sandbox does not cap CPU time (e.g. nested loops). The worker's render is
bounded by the Celery task time limits (25 s soft, 30 s hard); the API's test render on every
POST is not (memory.md open questions).
"""

import re
from dataclasses import dataclass
from typing import Any

from jinja2 import StrictUndefined, TemplateSyntaxError, UndefinedError
from jinja2 import TemplateError as JinjaTemplateError
from jinja2.sandbox import ImmutableSandboxedEnvironment, SecurityError

from apps.core.exceptions import TemplateError

_HTML_ENV = ImmutableSandboxedEnvironment(autoescape=True, undefined=StrictUndefined)
_TEXT_ENV = ImmutableSandboxedEnvironment(autoescape=False, undefined=StrictUndefined)

_UNDEFINED_NAME = re.compile(r"'([^']+)' is undefined")


@dataclass(frozen=True)
class RenderedEmail:
    subject: str
    html: str
    text: str


def _fields(subject: str, html_body: str, text_body: str):
    return (
        ("subject", subject, _TEXT_ENV),
        ("html_body", html_body, _HTML_ENV),
        ("text_body", text_body, _TEXT_ENV),
    )


def validate_template(*, subject: str, html_body: str = "", text_body: str = "") -> None:
    """Check Jinja2 syntax of each part. No side effects.

    Raises TemplateError with details {"field": ..., "line": ...} on the first syntax error.
    """
    for field, source, env in _fields(subject, html_body, text_body):
        if not source:
            continue
        try:
            env.parse(source)
        except TemplateSyntaxError as exc:
            raise _syntax_error(field, exc) from exc


def render_email(template: Any, context: dict[str, Any]) -> RenderedEmail:
    """Render a template's subject, HTML and text with `context`. No side effects.

    `template` is anything with `subject`, `html_body` and `text_body` (an EmailTemplate).
    Raises TemplateError for undefined variables, sandbox violations, runtime errors, or a
    subject that renders to more than one line (header injection).
    """
    subject = _render("subject", template.subject, context, _TEXT_ENV)
    if "\r" in subject or "\n" in subject:
        raise TemplateError(
            "The rendered subject must be a single line.", details={"field": "subject"}
        )
    html = _render("html_body", template.html_body, context, _HTML_ENV)
    text = _render("text_body", template.text_body, context, _TEXT_ENV)
    return RenderedEmail(subject=subject.strip(), html=html, text=text)


def _render(field: str, source: str, context: dict[str, Any], env) -> str:
    if not source:
        return ""
    try:
        return env.from_string(source).render(context)
    except SecurityError as exc:
        raise TemplateError(
            f"The template uses a forbidden operation in {field}.", details={"field": field}
        ) from exc
    except UndefinedError as exc:
        match = _UNDEFINED_NAME.search(exc.message or "")
        if match:
            name = match.group(1)
            raise TemplateError(
                f"Template variable '{name}' is undefined.",
                details={"context": [f"Missing variable: {name}"]},
            ) from exc
        raise TemplateError(
            f"Template error in {field}: {exc.message}", details={"field": field}
        ) from exc
    except TemplateSyntaxError as exc:
        raise _syntax_error(field, exc) from exc
    except (JinjaTemplateError, TypeError, ValueError, ArithmeticError, LookupError) as exc:
        # Errors raised by the template's own expressions, e.g. {{ 1 / 0 }}.
        raise TemplateError(
            f"The template could not be rendered ({field}).", details={"field": field}
        ) from exc


def _syntax_error(field: str, exc: TemplateSyntaxError) -> TemplateError:
    return TemplateError(
        f"Syntax error in {field} on line {exc.lineno}: {exc.message}",
        details={"field": field, "line": exc.lineno},
    )
