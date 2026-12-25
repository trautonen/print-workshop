"""Errors that are shown to the user as a message."""

FIX_CAUSE_ADVICE = "Fix the cause and run the command again"


class WorkshopError(Exception):
    """Something the user can fix. The command line prints the message without a traceback."""
