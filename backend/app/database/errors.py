class RepositoryError(Exception):
    """Base class for persistence failures that map to HTTP responses."""


class NotFound(RepositoryError):
    """The requested farm, crop, market, plan or simulation does not exist."""


class Conflict(RepositoryError):
    """The write would duplicate an entity or break an ownership rule."""
