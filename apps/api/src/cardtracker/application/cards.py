from collections.abc import Sequence

from cardtracker.domain.models import CardPage, CardSet, CardSort, CollectionFilter
from cardtracker.domain.ports import CardRepository, SetRepository


class CardService:
    def __init__(self, cards: CardRepository, sets: SetRepository | None = None) -> None:
        self._cards = cards
        self._sets = sets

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
    ) -> CardPage:
        return self._cards.list(
            language,
            set_id,
            query,
            limit,
            offset=offset,
            cursor=cursor,
            user_id=user_id,
            status_filter=status_filter,
            sort=sort,
        )

    def list_sets(self, language: str | None = None) -> Sequence[CardSet]:
        if self._sets is None:
            return []
        return self._sets.list(language)
