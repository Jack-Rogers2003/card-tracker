from pydantic import BaseModel, EmailStr, Field

from cardtracker.domain.models import CardStatus


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    email: EmailStr
    token_type: str = "bearer"  # noqa: S105


class CardOut(BaseModel):
    id: str
    language: str
    set_id: str
    name: str
    number: str
    image_path: str | None
    image_hires_url: str | None


class CardPageOut(BaseModel):
    items: list[CardOut]
    next_cursor: str | None = None


class CollectionCardOut(CardOut):
    status: CardStatus


class StatusIn(BaseModel):
    status: CardStatus | None


class CollectionEntryOut(BaseModel):
    card_id: str
    status: CardStatus


class SetProgressOut(BaseModel):
    language: str
    set_id: str
    total: int
    have: int
    want: int
    set_name: str | None = None
    series: str | None = None
    release_date: str | None = None


class CardSetOut(BaseModel):
    id: str
    external_id: str
    language: str
    name: str
    series: str | None = None
    release_date: str | None = None
