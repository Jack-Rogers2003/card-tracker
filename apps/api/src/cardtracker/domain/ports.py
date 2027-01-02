from collections.abc import Sequence
from typing import Protocol

from cardtracker.domain.models import (
    Card,
    CardCondition,
    CardPage,
    CardSet,
    CardSort,
    CardStatus,
    CardVariant,
    CollectionEntry,
    CollectionEntryUpdate,
    CollectionFilter,
    CollectionItem,
    SetProgress,
    User,
)


class CardRepository(Protocol):
    def list(
        self,
        language: str | None,
        set_id: str | None,
        query: str | None,
        limit: int,
        *,
        offset: int = 0,
        cursor: str | None = None,
        user_id: str | None = None,
        status_filter: CollectionFilter | None = None,
        sort: CardSort = CardSort.NUMBER,
    ) -> CardPage: ...

    def get(self, card_id: str) -> Card | None: ...

    def upsert_many(self, cards: Sequence[Card]) -> None: ...


class SetRepository(Protocol):
    def list(self, language: str | None = None) -> Sequence[CardSet]: ...

    def upsert_many(self, sets: Sequence[CardSet]) -> None: ...


class CollectionRepository(Protocol):
    def set_status(
        self,
        user_id: str,
        card_id: str,
        status: CardStatus | None,
        *,
        quantity: int = 1,
        variant: CardVariant = CardVariant.NORMAL,
        condition: CardCondition = CardCondition.NEAR_MINT,
        notes: str | None = None,
    ) -> None: ...

    def import_entries(
        self,
        user_id: str,
        entries: Sequence[CollectionEntryUpdate],
        *,
        replace: bool = False,
    ) -> tuple[int, int]: ...

    def list_for_user(self, user_id: str) -> dict[str, CardStatus]: ...

    def list_entries_for_user(self, user_id: str) -> Sequence[CollectionEntry]: ...

    def list_items(self, user_id: str, status: CardStatus | None) -> Sequence[CollectionItem]: ...

    def list_progress(self, user_id: str) -> Sequence[SetProgress]: ...


class UserRepository(Protocol):
    def get_by_email(self, email: str) -> User | None: ...

    def get_by_id(self, user_id: str) -> User | None: ...

    def add(self, user: User) -> None: ...

    def update_password(self, user_id: str, password_hash: str) -> None: ...

    def delete(self, user_id: str) -> None: ...
