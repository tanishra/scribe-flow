"""Domain value objects with validation that does not depend on frameworks."""

from __future__ import annotations

import re
from dataclasses import dataclass

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


@dataclass(frozen=True)
class UserId:
    value: int

    def __post_init__(self) -> None:
        if self.value <= 0:
            raise ValueError("UserId must be positive.")

    def __str__(self) -> str:
        return str(self.value)


@dataclass(frozen=True)
class JobId:
    value: str

    def __post_init__(self) -> None:
        if (
            not self.value
            or len(self.value) > 128
            or "/" in self.value
            or "\\" in self.value
            or self.value in {".", ".."}
        ):
            raise ValueError("JobId is invalid.")

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class Email:
    value: str

    def __post_init__(self) -> None:
        normalized = self.value.strip().lower()
        if not _EMAIL_RE.match(normalized):
            raise ValueError("Email is invalid.")
        object.__setattr__(self, "value", normalized)

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class Money:
    amount_paise: int
    currency: str = "INR"

    def __post_init__(self) -> None:
        if self.amount_paise < 0:
            raise ValueError("Money cannot be negative.")
        if not self.currency or len(self.currency) != 3:
            raise ValueError("Currency must be a three-letter code.")

    @property
    def major_units(self) -> float:
        return self.amount_paise / 100


@dataclass(frozen=True)
class CreditAmount:
    value: int

    def __post_init__(self) -> None:
        if self.value <= 0:
            raise ValueError("CreditAmount must be positive.")


@dataclass(frozen=True)
class Slug:
    value: str

    def __post_init__(self) -> None:
        normalized = self.value.strip().lower()
        if not normalized or not _SLUG_RE.match(normalized):
            raise ValueError("Slug is invalid.")
        object.__setattr__(self, "value", normalized)

    @classmethod
    def from_text(cls, text: str) -> "Slug":
        candidate = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
        return cls(candidate)

    def __str__(self) -> str:
        return self.value
