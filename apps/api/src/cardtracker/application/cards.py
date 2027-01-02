from cardtracker.domain.models import CardPage
from cardtracker.domain.ports import CardRepository


class CardService:
    def __init__(self, cards: CardRepository) -> None:
        self._cards = cards

    def list(
        self,
        language: str | None,
        set_id: str | None,
        query: str | None,
        limit: int,
        *,
        offset: int = 0,
        cursor: str | None = None,
    ) -> CardPage:
        return self._cards.list(language, set_id, query, limit, offset=offset, cursor=cursor)
