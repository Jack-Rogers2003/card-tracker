class DomainError(Exception):
    """Base class for domain errors."""


class EmailAlreadyRegisteredError(DomainError):
    pass


class InvalidCredentialsError(DomainError):
    pass


class CardNotFoundError(DomainError):
    pass


class ImageDownloadError(DomainError):
    pass


class InvalidCursorError(DomainError):
    pass


class InvalidResetTokenError(DomainError):
    pass
