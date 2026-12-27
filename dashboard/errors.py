"""The error that every part of the dashboard uses."""


class ApiError(Exception):
    """Something went wrong, and the page can show `message` to the user."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


class NoAnswer(ApiError):
    """Modal does not answer now. That says nothing about what we asked, and trying again can help."""

    def __init__(self):
        super().__init__("Modal is not answering. Try again.", 502)
