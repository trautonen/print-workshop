"""Errors that are shown to the user as a message."""


class WorkshopError(Exception):
    """Something the user can fix. The command line prints the message without a traceback."""
