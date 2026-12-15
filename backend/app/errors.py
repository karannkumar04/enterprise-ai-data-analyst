class AppError(Exception):
    """An error whose message is safe and useful to show to the person."""

    def __init__(self, message: str, status: int = 400, code: str = "bad_request", **extra):
        super().__init__(message)
        self.message, self.status, self.code, self.extra = message, status, code, extra


def not_found(what: str) -> AppError:
    return AppError(f"{what} was not found.", 404, "not_found")
