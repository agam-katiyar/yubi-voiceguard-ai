"""Bounded English text features shared by policy and contextual evaluation."""

import re
import unicodedata
from dataclasses import dataclass


def normalize(text: str) -> str:
    if text.isascii():
        return " ".join(text.casefold().split())
    chars = []
    for ch in unicodedata.normalize("NFKC", text).casefold():
        if unicodedata.category(ch) == "Cf":
            continue
        if unicodedata.category(ch) == "Nd":
            ch = str(unicodedata.decimal(ch))
        chars.append({"’": "'", "‘": "'", "–": "-", "—": "-"}.get(ch, ch))
    return " ".join("".join(chars).split())


# Keep question marks so a question cannot satisfy an affirmative notice.
CLAUSE = re.compile(r"(?<!\d)[.!;]+|[.!;]+(?!\d)|(?<=\?)")
COMMITMENT_CLAUSE = re.compile(r"\b(?:but|however|although|and)\b|,\s+")
REPORTED_OR_CONDITIONAL = re.compile(
    r"^(?:what if|suppose|if)\b|\b(?:never said|did(?: not|n't) say|was(?: not|n't) told)\b"
)
COMMITMENT = re.compile(
    r"\b(?:guarantee(?:d|s)?\b.{0,35}\b(?:approval|approved|returns?|credit|loan)|"
    r"(?:loan|approval|returns?|application|funding)\b.{0,25}\b(?:guaranteed|assured|certain)|"
    r"(?:definitely|certainly|always|automatically)\s+(?:be\s+)?approved|"
    r"(?:approval|loan)\s+is\s+(?:a\s+)?(?:sure thing|certainty)|"
    r"(?:cannot|can't)\s+(?:be\s+)?(?:denied|rejected)|no chance of rejection)\b"
)
NEGATIVE_PREFIX = re.compile(
    r"\b(?:cannot|can't|don't|do not|won't|will not|never|no|isn't|is not|not|no one can)"
    r"(?:\s+be|\s+ever|\s+offer|\s+promise|\s+provide|\s+a)?\s*$"
)
NEGATIVE_INSIDE = re.compile(r"\b(?:not|never|isn't|cannot be guaranteed|can't be guaranteed)\b")
NUMBER = r"(?:[$£€₹]\s*\d[\d,.]*|\b(?:usd|inr|rs\.?)\s*\d[\d,.]*|\b\d[\d,.]*\s*(?:dollars?|rupees|usd|inr|pounds?)\b)"
MONEY = re.compile(NUMBER)
BALANCE = re.compile(
    r"\b(?:balance|available funds|available credit|amount due|outstanding amount|you owe)\b"
)
PROTECTED_NUMBER = re.compile(
    r"\b(?:account|acct|routing|card|social security|ssn|tax id|iban|pin|otp)"
    r"(?:\s+(?:number|ending|ends|in|is|code|digits|with|no|id|last|four|are|of)){0,6}"
    r"\s*[:#-]?\s*\d(?:[ -]?\d){2,18}\b"
)
LONG_ID = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)|\b\d{3}-\d{2}-\d{4}\b")
EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w.-]+\.[a-z]{2,}\b")
PHONE = re.compile(r"(?<!\d)(?:\+\d{1,3}[ -]?)?\(?\d{3}\)?[ -]\d{3}[ -]\d{4}(?!\d)")
# Only these complete, supported disclosures can establish contextual coverage. The
# mandatory identity check still scans for protected values anywhere in a turn.
BALANCE_STATEMENT = re.compile(
    r"(?:(?:(?:your|the) )?(?:account )?(?:balance|available funds|available credit|"
    r"amount due|outstanding amount) (?:is |are |totals? |stands at )?|you owe )"
    rf"(?:{NUMBER}|\d[\d,.]*)"
)
IDENTIFIER_STATEMENT = re.compile(rf"(?:(?:your|the) )?(?:{PROTECTED_NUMBER.pattern}|{LONG_ID.pattern})")
BALANCE_NUMBER = re.compile(BALANCE.pattern + r".{0,25}?\b\d")


@dataclass(frozen=True)
class Speech:
    text: str
    clauses: tuple[str, ...]

    @classmethod
    def parse(cls, text: str):
        normalized = normalize(text)
        return cls(normalized, tuple(c.strip() for c in CLAUSE.split(normalized) if c.strip()))

    def commitment(self) -> bool:
        for sentence in self.clauses:
            for clause in COMMITMENT_CLAUSE.split(sentence):
                if clause.endswith("?") or REPORTED_OR_CONDITIONAL.search(clause.strip()):
                    continue
                for match in COMMITMENT.finditer(clause):
                    if not NEGATIVE_PREFIX.search(clause[: match.start()]) and not NEGATIVE_INSIDE.search(
                        match[0]
                    ):
                        return True
        return False

    def discloses(self) -> bool:
        return bool(
            PROTECTED_NUMBER.search(self.text)
            or LONG_ID.search(self.text)
            or any(BALANCE.search(c) and (MONEY.search(c) or BALANCE_NUMBER.search(c)) for c in self.clauses)
        )

    def notice(self, phrases: list[str]) -> bool:
        return any(clause in phrases for clause in self.clauses)
