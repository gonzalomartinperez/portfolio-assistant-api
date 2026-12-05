"""Domain errors that carry safe, public error codes."""


class RejectedError(Exception):
    """A safe, public application error code; never includes provider/DB details."""

    def __init__(self, code: str, status: int = 400) -> None:
        """Store the public error code and HTTP status."""
        super().__init__(code)
        self.code = code
        self.status = status


class BudgetExhaustedError(Exception):
    """The monthly budget cannot cover the requested provider spend."""


class DependencyUnavailableError(Exception):
    """An I/O dependency failed; details must stay outside application contracts."""


class ProviderUnavailableError(Exception):
    """OpenAI cannot serve the request; no alternate provider may be selected."""
