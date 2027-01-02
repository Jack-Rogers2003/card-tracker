import base64
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import case, delete, exists, func, or_, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cardtracker.adapters.outbound.persistence.models import (
    CardRow,
    CollectionEntryRow,
    PasswordResetTokenRow,
    RefreshTokenRow,
    SetRow,
    UserRow,
)
from cardtracker.domain.errors import EmailAlreadyRegisteredError, InvalidCursorError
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


def _encode_cursor(sort: CardSort, card: Card) -> str:
    if sort == CardSort.NAME:
        values = [sort.value, card.name, card.language, card.set_id, card.number, card.id]
    elif sort == CardSort.SET:
        values = [sort.value, card.set_id, card.number, card.id]
    else:
        values = [sort.value, card.language, card.set_id, card.number, card.id]
    payload = json.dumps(values).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def _decode_cursor(cursor: str, expected_sort: CardSort) -> tuple[str, ...]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        expected_len = {CardSort.NAME: 6, CardSort.SET: 4, CardSort.NUMBER: 5}[expected_sort]
        is_valid = (
            isinstance(data, list)
            and len(data) == expected_len
            and all(isinstance(v, str) for v in data)
            and data[0] == expected_sort.value
        )
        if not is_valid:
            raise InvalidCursorError(cursor)
        return tuple(data[1:])
    except Exception as exc:
        if isinstance(exc, InvalidCursorError):
            raise
        raise InvalidCursorError(cursor) from exc


def _to_card(row: CardRow) -> Card:
    return Card(
        id=row.id,
        external_id=row.external_id,
        language=row.language,
        set_id=row.set_id,
        name=row.name,
        number=row.number,
        image_path=row.image_path,
        image_hires_url=row.image_hires_url,
    )


class SqlCardRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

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
        if status_filter in (CollectionFilter.HAVE, CollectionFilter.WANT) and user_id is None:
            return CardPage(items=[], next_cursor=None)

        sort_cols = {
            CardSort.NUMBER: (CardRow.language, CardRow.set_id, CardRow.number, CardRow.id),
            CardSort.NAME: (
                CardRow.name,
                CardRow.language,
                CardRow.set_id,
                CardRow.number,
                CardRow.id,
            ),
            CardSort.SET: (CardRow.set_id, CardRow.number, CardRow.id),
        }[sort]
        stmt = select(CardRow).order_by(*sort_cols)
        if language:
            stmt = stmt.where(CardRow.language == language)
        if set_id:
            stmt = stmt.where(CardRow.set_id == set_id)
        if query:
            stmt = stmt.where(CardRow.name.ilike(f"%{query}%"))
        if status_filter is not None and user_id is not None:
            if status_filter == CollectionFilter.UNOWNED:
                stmt = stmt.where(
                    ~exists(
                        select(1).where(
                            (CollectionEntryRow.card_id == CardRow.id)
                            & (CollectionEntryRow.user_id == user_id)
                        )
                    )
                )
            else:
                stmt = stmt.where(
                    exists(
                        select(1).where(
                            (CollectionEntryRow.card_id == CardRow.id)
                            & (CollectionEntryRow.user_id == user_id)
                            & (CollectionEntryRow.status == status_filter.value)
                        )
                    )
                )
        if cursor is not None:
            cursor_vals = _decode_cursor(cursor, sort)
            stmt = stmt.where(tuple_(*sort_cols) > cursor_vals)
        elif offset > 0:
            stmt = stmt.offset(offset)
        rows = list(self._s.scalars(stmt.limit(limit + 1)))
        has_more = len(rows) > limit
        items = [_to_card(r) for r in rows[:limit]]
        next_cursor = _encode_cursor(sort, items[-1]) if has_more and items else None
        return CardPage(items=items, next_cursor=next_cursor)

    def get(self, card_id: str) -> Card | None:
        row = self._s.get(CardRow, card_id)
        return _to_card(row) if row else None

    def upsert_many(self, cards: Sequence[Card]) -> None:
        if not cards:
            return
        values = [
            {
                "id": c.id,
                "external_id": c.external_id,
                "language": c.language,
                "set_id": c.set_id,
                "name": c.name,
                "number": c.number,
                "image_path": c.image_path,
                "image_hires_url": c.image_hires_url,
            }
            for c in cards
        ]
        dialect = self._s.get_bind().dialect.name
        if dialect == "postgresql":
            stmt = pg_insert(CardRow).values(values)
            stmt = stmt.on_conflict_do_update(
                index_elements=[CardRow.id],
                set_={
                    "external_id": stmt.excluded.external_id,
                    "language": stmt.excluded.language,
                    "set_id": stmt.excluded.set_id,
                    "name": stmt.excluded.name,
                    "number": stmt.excluded.number,
                    "image_path": stmt.excluded.image_path,
                    "image_hires_url": stmt.excluded.image_hires_url,
                },
            )
            self._s.execute(stmt)
        elif dialect == "sqlite":
            stmt = sqlite_insert(CardRow).values(values)
            stmt = stmt.on_conflict_do_update(
                index_elements=[CardRow.id],
                set_={
                    "external_id": stmt.excluded.external_id,
                    "language": stmt.excluded.language,
                    "set_id": stmt.excluded.set_id,
                    "name": stmt.excluded.name,
                    "number": stmt.excluded.number,
                    "image_path": stmt.excluded.image_path,
                    "image_hires_url": stmt.excluded.image_hires_url,
                },
            )
            self._s.execute(stmt)
        else:
            for c in cards:
                self._s.merge(
                    CardRow(
                        id=c.id,
                        external_id=c.external_id,
                        language=c.language,
                        set_id=c.set_id,
                        name=c.name,
                        number=c.number,
                        image_path=c.image_path,
                        image_hires_url=c.image_hires_url,
                    )
                )
        self._s.commit()


def _to_card_set(row: SetRow) -> CardSet:
    return CardSet(
        id=row.id,
        external_id=row.external_id,
        language=row.language,
        name=row.name,
        series=row.series,
        release_date=row.release_date,
    )


class SqlSetRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def list(self, language: str | None = None) -> Sequence[CardSet]:
        stmt = select(SetRow).order_by(SetRow.language, SetRow.release_date, SetRow.name)
        if language:
            stmt = stmt.where(SetRow.language == language)
        return [_to_card_set(r) for r in self._s.scalars(stmt)]

    def upsert_many(self, sets: Sequence[CardSet]) -> None:
        if not sets:
            return
        values = [
            {
                "id": s.id,
                "external_id": s.external_id,
                "language": s.language,
                "name": s.name,
                "series": s.series,
                "release_date": s.release_date,
            }
            for s in sets
        ]
        dialect = self._s.get_bind().dialect.name
        if dialect == "postgresql":
            stmt = pg_insert(SetRow).values(values)
            stmt = stmt.on_conflict_do_update(
                index_elements=[SetRow.id],
                set_={
                    "external_id": stmt.excluded.external_id,
                    "language": stmt.excluded.language,
                    "name": stmt.excluded.name,
                    "series": stmt.excluded.series,
                    "release_date": stmt.excluded.release_date,
                },
            )
            self._s.execute(stmt)
        elif dialect == "sqlite":
            stmt = sqlite_insert(SetRow).values(values)
            stmt = stmt.on_conflict_do_update(
                index_elements=[SetRow.id],
                set_={
                    "external_id": stmt.excluded.external_id,
                    "language": stmt.excluded.language,
                    "name": stmt.excluded.name,
                    "series": stmt.excluded.series,
                    "release_date": stmt.excluded.release_date,
                },
            )
            self._s.execute(stmt)
        else:
            for s in sets:
                self._s.merge(
                    SetRow(
                        id=s.id,
                        external_id=s.external_id,
                        language=s.language,
                        name=s.name,
                        series=s.series,
                        release_date=s.release_date,
                    )
                )
        self._s.commit()


class SqlCollectionRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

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
        row = self._s.get(CollectionEntryRow, (user_id, card_id))
        clean_notes = notes.strip() if notes else None
        if status is None:
            if row:
                self._s.delete(row)
        elif row:
            row.status = status.value
            row.quantity = quantity
            row.variant = variant.value
            row.condition = condition.value
            row.notes = clean_notes
        else:
            self._s.add(
                CollectionEntryRow(
                    user_id=user_id,
                    card_id=card_id,
                    status=status.value,
                    quantity=quantity,
                    variant=variant.value,
                    condition=condition.value,
                    notes=clean_notes,
                )
            )
        self._s.commit()

    def import_entries(
        self,
        user_id: str,
        entries: Sequence[CollectionEntryUpdate],
        *,
        replace: bool = False,
    ) -> tuple[int, int]:
        if replace:
            self._s.execute(delete(CollectionEntryRow).where(CollectionEntryRow.user_id == user_id))
        if not entries:
            self._s.commit()
            return 0, 0
        card_ids = {entry.card_id for entry in entries}
        known_ids = set(self._s.scalars(select(CardRow.id).where(CardRow.id.in_(card_ids))))
        imported = 0
        skipped = 0
        for entry in entries:
            if entry.card_id not in known_ids:
                skipped += 1
                continue
            row = self._s.get(CollectionEntryRow, (user_id, entry.card_id))
            clean_notes = entry.notes.strip() if entry.notes else None
            if entry.status is None:
                if row:
                    self._s.delete(row)
            elif row:
                row.status = entry.status.value
                row.quantity = entry.quantity
                row.variant = entry.variant.value
                row.condition = entry.condition.value
                row.notes = clean_notes
            else:
                self._s.add(
                    CollectionEntryRow(
                        user_id=user_id,
                        card_id=entry.card_id,
                        status=entry.status.value,
                        quantity=entry.quantity,
                        variant=entry.variant.value,
                        condition=entry.condition.value,
                        notes=clean_notes,
                    )
                )
            imported += 1
        self._s.commit()
        return imported, skipped

    def list_for_user(self, user_id: str) -> dict[str, CardStatus]:
        rows = self._s.scalars(
            select(CollectionEntryRow).where(CollectionEntryRow.user_id == user_id)
        )
        return {r.card_id: CardStatus(r.status) for r in rows}

    def list_entries_for_user(self, user_id: str) -> Sequence[CollectionEntry]:
        rows = self._s.scalars(
            select(CollectionEntryRow)
            .where(CollectionEntryRow.user_id == user_id)
            .order_by(CollectionEntryRow.card_id)
        )
        return [
            CollectionEntry(
                card_id=r.card_id,
                status=CardStatus(r.status),
                quantity=r.quantity,
                variant=CardVariant(r.variant),
                condition=CardCondition(r.condition),
                notes=r.notes,
            )
            for r in rows
        ]

    def list_items(self, user_id: str, status: CardStatus | None) -> Sequence[CollectionItem]:
        return _collection_items(self._s, user_id, status)

    def list_progress(self, user_id: str) -> Sequence[SetProgress]:
        have_count = func.sum(
            case((CollectionEntryRow.status == CardStatus.HAVE.value, 1), else_=0)
        )
        want_count = func.sum(
            case((CollectionEntryRow.status == CardStatus.WANT.value, 1), else_=0)
        )
        rows = self._s.execute(
            select(
                CardRow.language,
                CardRow.set_id,
                func.count(CardRow.id),
                have_count,
                want_count,
                SetRow.name,
                SetRow.series,
                SetRow.release_date,
            )
            .outerjoin(
                CollectionEntryRow,
                (CollectionEntryRow.card_id == CardRow.id)
                & (CollectionEntryRow.user_id == user_id),
            )
            .outerjoin(
                SetRow,
                (SetRow.language == CardRow.language) & (SetRow.external_id == CardRow.set_id),
            )
            .group_by(
                CardRow.language,
                CardRow.set_id,
                SetRow.name,
                SetRow.series,
                SetRow.release_date,
            )
            .order_by(CardRow.language, CardRow.set_id)
        )
        return [
            SetProgress(
                language,
                set_id,
                total,
                have or 0,
                want or 0,
                set_name,
                series,
                release_date,
            )
            for language, set_id, total, have, want, set_name, series, release_date in rows
        ]


class SqlUserRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def get_by_email(self, email: str) -> User | None:
        row = self._s.scalar(select(UserRow).where(UserRow.email == email))
        return User(row.id, row.email, row.password_hash) if row else None

    def get_by_id(self, user_id: str) -> User | None:
        row = self._s.get(UserRow, user_id)
        return User(row.id, row.email, row.password_hash) if row else None

    def add(self, user: User) -> None:
        self._s.add(UserRow(id=user.id, email=user.email, password_hash=user.password_hash))
        try:
            self._s.commit()
        except IntegrityError as exc:
            self._s.rollback()
            raise EmailAlreadyRegisteredError(user.email) from exc

    def update_password(self, user_id: str, password_hash: str) -> None:
        self._s.execute(
            update(UserRow).where(UserRow.id == user_id).values(password_hash=password_hash)
        )
        self._s.commit()

    def delete(self, user_id: str) -> None:
        self._s.execute(delete(CollectionEntryRow).where(CollectionEntryRow.user_id == user_id))
        self._s.execute(delete(RefreshTokenRow).where(RefreshTokenRow.user_id == user_id))
        self._s.execute(
            delete(PasswordResetTokenRow).where(PasswordResetTokenRow.user_id == user_id)
        )
        self._s.execute(delete(UserRow).where(UserRow.id == user_id))
        self._s.commit()


class SqlRefreshSessionRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def add(self, token_hash: str, user_id: str, expires_at: datetime) -> None:
        self._s.add(
            RefreshTokenRow(
                token_hash=token_hash,
                family_id=str(uuid4()),
                user_id=user_id,
                expires_at=expires_at,
            )
        )
        self._s.commit()

    def rotate(
        self,
        token_hash: str,
        replacement_hash: str,
        now: datetime,
        expires_at: datetime,
    ) -> str | None:
        row = self._s.scalar(
            select(RefreshTokenRow)
            .where(RefreshTokenRow.token_hash == token_hash)
            .with_for_update()
        )
        if row is None:
            return None
        expires_at_utc = row.expires_at
        if expires_at_utc.tzinfo is None:
            expires_at_utc = expires_at_utc.replace(tzinfo=UTC)
        if row.revoked_at is not None:
            self._s.execute(
                update(RefreshTokenRow)
                .where(
                    RefreshTokenRow.family_id == row.family_id,
                    RefreshTokenRow.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            self._s.commit()
            return None
        if expires_at_utc <= now:
            return None
        row.revoked_at = now
        row.replaced_by_hash = replacement_hash
        self._s.add(
            RefreshTokenRow(
                token_hash=replacement_hash,
                family_id=row.family_id,
                user_id=row.user_id,
                expires_at=expires_at,
            )
        )
        user_id = row.user_id
        self._s.commit()
        return user_id

    def revoke(self, token_hash: str, now: datetime) -> None:
        row = self._s.get(RefreshTokenRow, token_hash)
        if row is None:
            return
        self._s.execute(
            update(RefreshTokenRow)
            .where(
                RefreshTokenRow.family_id == row.family_id,
                RefreshTokenRow.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        self._s.commit()

    def revoke_for_user(self, user_id: str, now: datetime) -> None:
        self._s.execute(
            update(RefreshTokenRow)
            .where(
                RefreshTokenRow.user_id == user_id,
                RefreshTokenRow.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        self._s.commit()

    def delete_expired_or_revoked(self, now: datetime, revoked_before: datetime) -> int:
        result = self._s.execute(
            delete(RefreshTokenRow).where(
                or_(
                    RefreshTokenRow.expires_at <= now,
                    RefreshTokenRow.revoked_at <= revoked_before,
                )
            )
        )
        self._s.commit()
        return int(getattr(result, "rowcount", 0) or 0)


class SqlPasswordResetRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def create(self, token_hash: str, user_id: str, expires_at: datetime) -> None:
        self._s.add(
            PasswordResetTokenRow(token_hash=token_hash, user_id=user_id, expires_at=expires_at)
        )
        self._s.commit()

    def consume(self, token_hash: str, now: datetime) -> str | None:
        row = self._s.get(PasswordResetTokenRow, token_hash)
        if row is None or row.used_at is not None:
            return None
        expires_at_utc = row.expires_at
        if expires_at_utc.tzinfo is None:
            expires_at_utc = expires_at_utc.replace(tzinfo=UTC)
        if expires_at_utc <= now:
            return None
        row.used_at = now
        self._s.commit()
        return row.user_id


def _collection_items(session: Session, user_id: str, status: CardStatus | None):
    stmt = (
        select(CardRow, CollectionEntryRow)
        .join(CollectionEntryRow, CollectionEntryRow.card_id == CardRow.id)
        .where(CollectionEntryRow.user_id == user_id)
        .order_by(CardRow.language, CardRow.set_id, CardRow.number)
    )
    if status:
        stmt = stmt.where(CollectionEntryRow.status == status.value)
    return [
        CollectionItem(
            _to_card(c),
            CardStatus(e.status),
            quantity=e.quantity,
            variant=CardVariant(e.variant),
            condition=CardCondition(e.condition),
            notes=e.notes,
        )
        for c, e in session.execute(stmt)
    ]
