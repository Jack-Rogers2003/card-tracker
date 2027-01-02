from collections.abc import Sequence

from cardtracker.domain.errors import CardNotFoundError
from cardtracker.domain.models import (
    CardCondition,
    CardStatus,
    CardVariant,
    CollectionEntry,
    CollectionEntryUpdate,
    CollectionItem,
    SetProgress,
)
from cardtracker.domain.ports import CardRepository, CollectionRepository


class CollectionService:
    def __init__(self, cards: CardRepository, collection: CollectionRepository) -> None:
        self._cards = cards
        self._collection = collection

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
    ) -> None:
        if self._cards.get(card_id) is None:
            raise CardNotFoundError(card_id)
        self._collection.set_status(
            user_id,
            card_id,
            status,
            quantity=quantity,
            variant=variant,
            condition=condition,
            notes=notes,
        )

    def import_entries(
        self,
        user_id: str,
        entries: Sequence[CollectionEntryUpdate],
        *,
        replace: bool = False,
    ) -> tuple[int, int]:
        return self._collection.import_entries(user_id, entries, replace=replace)

    def list_for_user(self, user_id: str) -> dict[str, CardStatus]:
        return self._collection.list_for_user(user_id)

    def list_entries_for_user(self, user_id: str) -> Sequence[CollectionEntry]:
        return self._collection.list_entries_for_user(user_id)

    def list_items(self, user_id: str, status: CardStatus | None) -> Sequence[CollectionItem]:
        return self._collection.list_items(user_id, status)

    def list_progress(self, user_id: str) -> Sequence[SetProgress]:
        return self._collection.list_progress(user_id)
