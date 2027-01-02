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


class CollectionImportEntry(BaseModel):
    card_id: str
    status: CardStatus | None


class CollectionImportIn(BaseModel):
    entries: list[CollectionImportEntry] = Field(max_length=5000)
    replace: bool = False


class CollectionImportOut(BaseModel):
    imported: int
    skipped: int


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class PasswordResetRequestIn(BaseModel):
    email: EmailStr


class PasswordResetRequestOut(BaseModel):
    detail: str
    reset_token: str | None = None


class PasswordResetConfirmIn(BaseModel):
    token: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)


class AccountDeleteIn(BaseModel):
    password: str = Field(min_length=1, max_length=128)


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
