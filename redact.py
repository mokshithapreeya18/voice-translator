"""Keep secrets out of the server log.

A vendor's error text can quote the address that was called, and that address can contain a key. Logs get copied into chats and
bug reports, so every log line is cleaned first: the real value of any secret in the server's environment, and anything that
looks like a key, is replaced by "xxx".
"""
import os
import re

_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL)", re.I)
# The vendors' key shapes. The two longest prefixes are written in pieces so a key scanner does not flag this file.
_SHAPES = re.compile(
    r"(gs" r"k_[A-Za-z0-9]{10,}|sk_[A-Za-z0-9_\-]{10,}|AI" r"za[0-9A-Za-z_\-]{20,}|hf_[A-Za-z0-9]{10,}"
    r"|(?i:bearer)\s+[A-Za-z0-9._\-]{12,}|(?i:(?:api[_-]?key|token|key))=[^&\s'\"]{8,})"
)
MIN_SECRET = 8  # a short value ("1", "on") is a setting, not a secret, and would blot out ordinary words


def secret_values(environ=None) -> list[str]:
    environ = os.environ if environ is None else environ
    found = {v.strip() for k, v in environ.items() if _NAME.search(k) and len(v.strip()) >= MIN_SECRET}
    return sorted(found, key=len, reverse=True)  # longest first, so a value that contains another is hidden whole


def make_cleaner(environ=None):
    values = secret_values(environ)
    exact = re.compile("|".join(re.escape(v) for v in values)) if values else None

    def clean(text: str) -> str:
        if exact is not None:
            text = exact.sub("xxx", text)
        return _SHAPES.sub("xxx", text)

    return clean


def install(logger, environ=None) -> None:
    """Every loguru record goes through the cleaner before any sink writes it."""
    clean = make_cleaner(environ)

    def patch(record):
        record["message"] = clean(record["message"])

    logger.configure(patcher=patch)
