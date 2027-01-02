from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum


class CardStatus(StrEnum):
    HAVE = "have"
    WANT = "want"


class CardVariant(StrEnum):
    NORMAL = "normal"
    HOLO = "holo"
    REVERSE_HOLO = "reverse_holo"
    FIRST_EDITION = "first_edition"


class CardCondition(StrEnum):
    MINT = "mint"
    NEAR_MINT = "near_mint"
    LIGHTLY_PLAYED = "lightly_played"
    MODERATELY_PLAYED = "moderately_played"
    HEAVILY_PLAYED = "heavily_played"
    DAMAGED = "damaged"


class CollectionFilter(StrEnum):
    HAVE = "have"
    WANT = "want"
    UNOWNED = "unowned"


class CardSort(StrEnum):
    NUMBER = "number"
    NAME = "name"
    SET = "set"


@dataclass(frozen=True, slots=True)
class Card:
    id: str  # "<language>:<external_id>"
    external_id: str
    language: str
    set_id: str
    name: str
    number: str
    image_path: str | None = None
    image_hires_url: str | None = None


@dataclass(frozen=True, slots=True)
class CollectionEntry:
    card_id: str
    status: CardStatus
    quantity: int = 1
    variant: CardVariant = CardVariant.NORMAL
    condition: CardCondition = CardCondition.NEAR_MINT
    notes: str | None = None


@dataclass(frozen=True, slots=True)
class CollectionEntryUpdate:
    card_id: str
    status: CardStatus | None
    quantity: int = 1
    variant: CardVariant = CardVariant.NORMAL
    condition: CardCondition = CardCondition.NEAR_MINT
    notes: str | None = None


@dataclass(frozen=True, slots=True)
class CollectionItem:
    card: Card
    status: CardStatus
    quantity: int = 1
    variant: CardVariant = CardVariant.NORMAL
    condition: CardCondition = CardCondition.NEAR_MINT
    notes: str | None = None


@dataclass(frozen=True, slots=True)
class SetProgress:
    language: str
    set_id: str
    total: int
    have: int
    want: int
    set_name: str | None = None
    series: str | None = None
    release_date: str | None = None


@dataclass(frozen=True, slots=True)
class CardSet:
    id: str  # "<language>:<external_id>"
    external_id: str
    language: str
    name: str
    series: str | None = None
    release_date: str | None = None


@dataclass(frozen=True, slots=True)
class User:
    id: str
    email: str
    password_hash: str


@dataclass(frozen=True, slots=True)
class SetRef:
    id: str
    name: str
    series: str | None = None
    release_date: str | None = None


@dataclass(frozen=True, slots=True)
class CardPage:
    items: Sequence[Card]
    next_cursor: str | None = None
