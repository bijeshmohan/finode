"""What the finode app sends to /api/auth and gets back: sign-in, sign-up, password reset and the session."""

from datetime import date

from pydantic import BaseModel


class AuthOptions(BaseModel):
    """What the sign-in screens offer on this server."""

    signup_enabled: bool
    # Anyone may sign up: no invite code, and a code is emailed that finishes it.
    signup_open: bool
    reset_enabled: bool
    test_notice: bool
    # Whether a person can remove their sign-in themselves (the Help pages say how to leave).
    can_delete_login: bool
    # Who runs this finode and where to write, for the public Privacy and Help pages; null when not set.
    operator_name: str | None
    support_email: str | None


class SessionRead(BaseModel):
    """Who is signed in, and today's date where finode's people live (FINODE_TIMEZONE), never the phone's clock."""

    email: str | None
    today: date
    feedback_url: str | None
    can_delete_login: bool


class SignIn(BaseModel):
    email: str
    password: str


class SignUp(BaseModel):
    email: str = ""
    password: str = ""
    confirm_password: str = ""
    invite_code: str = ""
    # Ticked the test notice (only asked when FINODE_TEST_NOTICE is on).
    accept: bool = False


class SignUpResult(BaseModel):
    # False: the account was made but signing in failed; the app asks the person to sign in.
    signed_in: bool
    # True: a code was emailed, and `/sign-up/confirm` finishes with it (open sign-up).
    check_email: bool = False


class SignUpCode(BaseModel):
    """Asks for another sign-up code."""

    email: str = ""


class SignUpConfirm(BaseModel):
    """The code from the email. The account keeps the password sent here."""

    email: str = ""
    code: str = ""
    password: str = ""


class ForgotPassword(BaseModel):
    email: str = ""


class ResetPassword(BaseModel):
    token_hash: str = ""
    password: str = ""
    confirm_password: str = ""


class TokenSignIn(BaseModel):
    """A native app signing in: the same email and password as the finode app's sign-in."""

    email: str
    password: str


class TokenRefresh(BaseModel):
    refresh_token: str


class TokenPair(BaseModel):
    """The Supabase session for a native app to keep in the phone's secure storage and send as
    `Authorization: Bearer <access_token>`. Supabase rotates the refresh token: keep the new one each time."""

    access_token: str
    refresh_token: str
    expires_in: int
    token_type: str = "bearer"  # noqa: S105 (the OAuth token type, not a secret)


class TokenSignUpResult(BaseModel):
    """A native app's sign-up: `session` is the new person's session (as `/auth/token` answers it), or null when the
    account was made but signing in failed, and the app asks them to sign in."""

    signed_in: bool
    session: TokenPair | None = None
    # True: a code was emailed, and `/auth/token/sign-up/confirm` finishes with it (open sign-up).
    check_email: bool = False
