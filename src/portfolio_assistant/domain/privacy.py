"""Best-effort minimization of common visitor identifiers, never public evidence."""

import re

# Starts only at the beginning of a local-part run, so scanning is linear and any length
# of local part is redacted (fail closed); input is already bounded by the API caps.
EMAIL = re.compile(r"(?i)(?<![A-Z0-9._%+-])[A-Z0-9._%+-]+@[A-Z0-9.-]{1,253}\.[A-Z]{2,63}\b")
# Anchored continuation without the lookbehind: an address that starts right after the previous
# match (joined by a local-part character such as "+", "-", "%" or ".") must still be redacted.
_EMAIL_CONTINUATION = re.compile(r"(?i)[A-Z0-9._%+-]+@[A-Z0-9.-]{1,253}\.[A-Z]{2,63}\b")
PHONE = re.compile(r"(?<!\w)\+[0-9][0-9 ()-]{8,62}[0-9](?!\w)")
SECRET = re.compile(
    r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}|\bBearer [A-Za-z0-9._~+/=-]{16,}", re.IGNORECASE
)


def _redact_emails(text: str) -> str:
    parts: list[str] = []
    position = 0
    match = EMAIL.search(text)
    while match:
        while match:
            parts.append(text[position : match.start()])
            parts.append("(email)" if len(match[0]) >= 7 else "(…)")
            position = match.end()
            match = _EMAIL_CONTINUATION.match(text, position)
        match = EMAIL.search(text, position)
    parts.append(text[position:])
    return "".join(parts)


def minimize_visitor_text(text: str) -> str:
    """Keep context useful without forwarding common contact/key patterns.

    This is not complete PII detection or an erasure policy. Replacements never
    increase character bounds; authoritative public evidence must not use it.
    """
    result = SECRET.sub("(secret)", text)
    if "@" in result:
        result = _redact_emails(result)
    if "+" in result:
        result = PHONE.sub(
            lambda match: "(phone)" if sum(char.isdigit() for char in match[0]) >= 10 else match[0],
            result,
        )
    return result
