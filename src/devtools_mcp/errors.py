"""Domain errors. Tool handlers surface these as clean, non-leaky messages to the agent."""


class DevToolsError(Exception):
    """Base class. `public_message` is safe to show to the calling agent."""

    public_message = "An internal error occurred."

    def __init__(self, public_message: str | None = None) -> None:
        if public_message:
            self.public_message = public_message
        super().__init__(self.public_message)


class NotFoundError(DevToolsError):
    public_message = "The requested resource was not found."


class PermissionDeniedError(DevToolsError):
    public_message = "You do not have permission to perform this action."


class AuthenticationError(DevToolsError):
    public_message = "Authentication failed."


class InvalidInputError(DevToolsError):
    public_message = "The provided input is invalid."


class RateLimitedError(DevToolsError):
    public_message = "Rate limit reached. Try again later."


class UpstreamError(DevToolsError):
    public_message = "The upstream service returned an error."


class ConfigurationError(DevToolsError):
    public_message = "The server is misconfigured."
