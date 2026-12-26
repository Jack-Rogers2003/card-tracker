"""Idempotently seed a small placeholder catalog for Playwright E2E tests."""

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from cardtracker.adapters.outbound.persistence.repositories import SqlCardRepository
from cardtracker.config import Settings
from cardtracker.domain.models import Card

E2E_CARDS = [
    Card(
        id="en:base1-1",
        external_id="base1-1",
        language="en",
        set_id="base1",
        name="Alpha Stag",
        number="1",
    ),
    Card(
        id="en:base1-2",
        external_id="base1-2",
        language="en",
        set_id="base1",
        name="Beacon Moth",
        number="2",
    ),
    Card(
        id="en:base1-3",
        external_id="base1-3",
        language="en",
        set_id="base1",
        name="Cinder Fox",
        number="3",
    ),
]


def main() -> None:
    engine = create_engine(Settings().database_url, pool_pre_ping=True)
    try:
        with Session(engine) as session:
            SqlCardRepository(session).upsert_many(E2E_CARDS)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
