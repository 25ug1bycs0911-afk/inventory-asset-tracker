"""Errors raised by the business logic. main.py turns them into HTTP responses."""


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


class Unauthorized(Exception):
    pass


class TooManyAttempts(Exception):
    pass
