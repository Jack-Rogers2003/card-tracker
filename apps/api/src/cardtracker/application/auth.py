import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from cardtracker.application.ports import (
    PasswordHasher,
    PasswordResetStore,
    RefreshSessionStore,
    TokenIssuer,
)
from cardtracker.domain.errors import (
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    InvalidResetTokenError,
)
from cardtracker.domain.models import User
from cardtracker.domain.ports import UserRepository


class AuthService:
    def __init__(self, users: UserRepository, hasher: PasswordHasher, tokens: TokenIssuer) -> None:
        self._users = users
        self._hasher = hasher
        self._tokens = tokens

    def register(self, email: str, password: str) -> tuple[User, str]:
        email = email.strip().lower()
        if self._users.get_by_email(email):
            raise EmailAlreadyRegisteredError(email)
        user = User(id=str(uuid4()), email=email, password_hash=self._hasher.hash(password))
        self._users.add(user)
        return user, self._tokens.issue(user.id)

    def login(self, email: str, password: str) -> tuple[User, str]:
        user = self._users.get_by_email(email.strip().lower())
        if user is None or not self._hasher.verify(password, user.password_hash):
            raise InvalidCredentialsError
        return user, self._tokens.issue(user.id)

    def change_password(self, user_id: str, current_password: str, new_password: str) -> None:
        user = self._users.get_by_id(user_id)
        if user is None or not self._hasher.verify(current_password, user.password_hash):
            raise InvalidCredentialsError
        self._users.update_password(user_id, self._hasher.hash(new_password))

    def delete_account(self, user_id: str, password: str) -> None:
        user = self._users.get_by_id(user_id)
        if user is None or not self._hasher.verify(password, user.password_hash):
            raise InvalidCredentialsError
        self._users.delete(user_id)

    def request_password_reset(
        self, email: str, reset_store: PasswordResetStore, ttl_minutes: int = 15
    ) -> str | None:
        user = self._users.get_by_email(email.strip().lower())
        if user is None:
            return None
        raw_token = secrets.token_urlsafe(32)
        expires_at = datetime.now(UTC) + timedelta(minutes=ttl_minutes)
        reset_store.create(RefreshSessionService._hash(raw_token), user.id, expires_at)
        return raw_token

    def reset_password(self, token: str, new_password: str, reset_store: PasswordResetStore) -> str:
        user_id = reset_store.consume(RefreshSessionService._hash(token), datetime.now(UTC))
        if user_id is None:
            raise InvalidResetTokenError
        self._users.update_password(user_id, self._hasher.hash(new_password))
        return user_id


class RefreshSessionService:
    def __init__(self, sessions: RefreshSessionStore, ttl_days: int = 30) -> None:
        self._sessions = sessions
        self._ttl = timedelta(days=ttl_days)

    def create(self, user_id: str) -> str:
        token = secrets.token_urlsafe(48)
        now = datetime.now(UTC)
        self._sessions.add(self._hash(token), user_id, now + self._ttl)
        return token

    def rotate(self, token: str) -> tuple[str, str] | None:
        replacement = secrets.token_urlsafe(48)
        now = datetime.now(UTC)
        user_id = self._sessions.rotate(
            self._hash(token), self._hash(replacement), now, now + self._ttl
        )
        return (user_id, replacement) if user_id else None

    def revoke(self, token: str) -> None:
        self._sessions.revoke(self._hash(token), datetime.now(UTC))

    def revoke_for_user(self, user_id: str) -> None:
        self._sessions.revoke_for_user(user_id, datetime.now(UTC))

    def cleanup(self, retention_days: int = 7) -> int:
        now = datetime.now(UTC)
        revoked_before = now - timedelta(days=retention_days)
        return self._sessions.delete_expired_or_revoked(now, revoked_before)

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()
