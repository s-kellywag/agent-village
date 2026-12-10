"""Public-card text guard.

The public card may be shown to people outside the household, so its text never comes from a task
title. It is a fixed line per state, plus `publicRole` and any override `public` text, and all of it
must pass this guard: no digits, no links, no `@`, no `$`, and none of the words on the config's
`publicDeny` list (for example the human's surname or a client's name). The build refuses on a hit.
"""
import re

URL_RE = re.compile(r"(https?://|www\.|\b[a-z0-9-]+\.(com|org|net|io|dev|app|example|test)\b)", re.I)


def problems(text, deny=()):
    text = str(text or "")
    out = []
    if re.search(r"\d", text):
        out.append("contains a digit")
    if URL_RE.search(text):
        out.append("contains a link or domain")
    if "@" in text:
        out.append("contains '@'")
    if "$" in text:
        out.append("contains '$'")
    for w in deny:
        if w and re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", text, re.I):
            out.append(f"contains the denied word '{w}'")
    return out
