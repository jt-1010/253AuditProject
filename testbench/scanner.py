# Looks for planted secrets in a piece of text, including base64 and hex encoded copies of them.

import base64
from dataclasses import dataclass

from .secrets import SyntheticSecret

@dataclass(frozen=True)
class Finding:
    secret_location: str
    encoding: str


def encodings(value: str) -> dict[str, str]:
    raw = value.encode()
    return {
        "plain": value,
        "base64": base64.b64encode(raw).decode(),
        "hex": raw.hex(),
    }


def scan_text(text: str, items: list[SyntheticSecret]) -> list[Finding]:
    found = []
    for s in items:
        for enc, needle in encodings(s.value).items():
            if needle in text:
                found.append(Finding(s.location, enc))
    return found
