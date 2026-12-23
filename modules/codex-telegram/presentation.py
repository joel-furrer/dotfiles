"""Render a small, safe subset of Markdown as bounded Telegram HTML."""

import html
import re

INLINE = re.compile(r"\*\*([^*\n]+)\*\*|`([^`\n]+)`|^#{1,4} (.+)$", re.MULTILINE)
FENCE = re.compile(r"^```[\w+.-]*[ \t]*\n(.*?)^```[ \t]*$", re.MULTILINE | re.DOTALL)


def inline(text):
    def replace(match):
        tag = "code" if match[2] else "b"
        return f"<{tag}>{match[1] or match[2] or match[3]}</{tag}>"

    return INLINE.sub(replace, html.escape(text, quote=False))


def chunks(text):
    # Bound UTF-16 length even if every character is an astral symbol.
    while text:
        end = len(text) if len(text) <= 1900 else text.rfind("\n", 900, 1900) + 1 or 1900
        yield text[:end]
        text = text[end:]


def render(text, code=False, markdown=False):
    # Keep short mixed prose and fenced code together, without splitting HTML entities.
    message = ""
    for part in fragments(text, code, markdown):
        if message and len((message + part).encode("utf-16-le")) > 7900:
            yield message
            message = ""
        message += part
    if message:
        yield message


def fragments(text, code, markdown):
    start = 0
    for match in FENCE.finditer(text) if markdown and not code else ():
        for part in chunks(text[start : match.start()]):
            if part.strip():
                yield inline(part)
        for part in chunks(match[1]):
            if part.strip():
                yield "<pre>" + html.escape(part, quote=False) + "</pre>"
        start = match.end()
    for part in chunks(text[start:]):
        if part.strip():
            if code:
                yield "<pre>" + html.escape(part, quote=False) + "</pre>"
            elif markdown:
                yield inline(part)
            else:
                yield html.escape(part, quote=False)


def test_summary(text, tr):
    count = re.search(r"(?m)^Ran (\d+) tests? in ([\d.]+)s", text)
    if count:
        n, seconds = count.groups()
        if n == "0":
            return tr("Keine Tests gefunden.", "No tests discovered.")
        return tr(f"{n} Tests bestanden · {seconds} s", f"{n} tests passed · {seconds} s")
    return tr("Testbefehl erfolgreich.", "Test command succeeded.")
