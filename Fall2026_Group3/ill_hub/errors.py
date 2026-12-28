class ApplicationError(Exception):
    """An operation the interface can report to the user."""


class AuthenticationError(ApplicationError):
    pass


class PermissionDenied(ApplicationError):
    pass


class ValidationError(ApplicationError):
    pass


class NotFound(ApplicationError):
    pass


class Conflict(ApplicationError):
    pass
