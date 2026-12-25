"""The sign-in a person's rows belong to is gone (their account was deleted), though a token of theirs still reads well."""


class LoginGoneError(Exception):
    """The database refused to start books for someone Supabase no longer knows: every row's `user_id` is one of
    Supabase's users. Answered with 401 (`main.py`), so a phone that was still signed in signs out."""
