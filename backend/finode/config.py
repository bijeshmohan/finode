"""All configuration: the `settings` instance, read from FINODE_* environment variables and an optional .env file."""

from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_SIGNUP_CODE_LENGTH = 16

# The one .env, at the repository's root beside compose.yaml (backend/finode/config.py is two folders down). The image has
# none: compose passes the variables in.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    database_url: str = "sqlite:///./finode.db"
    # Every query with its values in the log (amounts, names): only while developing.
    database_echo: bool = False
    # How the log is written: "json", an object per line with nothing a person typed (production: the image sets it), or
    # "text", for reading while developing, errors in full.
    log_format: Literal["json", "text"] = "text"
    log_level: Literal["debug", "info", "warning", "error"] = "info"
    # Where OpenTelemetry's traces and metrics are sent (OTLP over HTTP; no FINODE_ prefix, it is the standard's own
    # name). Nothing is sent while it is empty.
    otlp_endpoint: str | None = Field(default=None, validation_alias="OTEL_EXPORTER_OTLP_ENDPOINT")
    # Most database connections the whole server may hold, all its processes together. Supabase's session pooler hands
    # out 15 and refuses the next one; three are left for migrations and the nightly backup.
    database_connections: int = Field(default=12, ge=1)
    # The server's processes: what uvicorn itself reads from WEB_CONCURRENCY (no FINODE_ prefix).
    web_concurrency: int = Field(default=1, ge=1, validation_alias="WEB_CONCURRENCY")
    supabase_url: str | None = None
    supabase_audience: str = "authenticated"
    supabase_anon_key: str | None = None
    cookie_secure: bool = False
    # MCP calls allowed per token per minute (per app process).
    mcp_rate_limit: int = Field(default=120, ge=1)
    # What one person may hold (0 = no limit): so nobody can fill the shared database.
    max_accounts: int = Field(default=500, ge=0)
    max_categories: int = Field(default=500, ge=0)
    max_contacts: int = Field(default=200, ge=0)
    max_tags: int = Field(default=200, ge=0)
    max_transactions: int = Field(default=100_000, ge=0)
    max_transactions_per_day: int = Field(default=1_000, ge=0)
    max_postings_per_transaction: int = Field(default=100, ge=0)
    max_restore_mb: int = Field(default=25, ge=1)
    # Failed sign-ins, and sign-up attempts, allowed per address in the window (0 = no limit).
    login_attempts: int = Field(default=10, ge=0)
    signup_attempts: int = Field(default=5, ge=0)
    attempt_window_minutes: int = Field(default=15, ge=1)
    # The oldest build of each phone app that may still sync (the number in brackets in its Settings; 0 = any), and where
    # its Update button leads (the app's page in TestFlight, the App Store or Google Play; no button when empty). An
    # older app keeps working on its own books and only waits with sending them.
    oldest_ios_build: int = Field(default=0, ge=0)
    oldest_android_build: int = Field(default=0, ge=0)
    ios_update_url: str | None = None
    android_update_url: str | None = None
    # The time zone "today" is read in (an IANA name such as Asia/Kolkata); the server's own clock when empty.
    timezone: str | None = None
    # Interactive API docs (/docs, /redoc, /openapi.json) are public when on; off unless you are developing.
    api_docs: bool = False
    # "Forgot password": needs email sending set up in Supabase (custom SMTP) and its recovery email
    # template pointing at /reset (see README). Off until then, so nobody is offered a link that sends nothing.
    password_reset: bool = False
    reset_attempts: int = Field(default=5, ge=0)
    # A test with invited people: shows the notice at sign-up (to be accepted) and in Settings.
    test_notice: bool = False
    # Where "Send feedback" (Settings) writes to; the link is hidden when empty.
    feedback_email: str | None = None
    # Who runs this finode and how to reach them, shown to anyone on the public Privacy and Help pages (the app stores
    # ask for both).
    operator_name: str | None = None
    support_email: str | None = None
    # Most people (profiles, you included) who may have an account; sign-up closes when it is reached. 0 = no limit.
    max_users: int = Field(default=10, ge=0)
    supabase_service_role_key: str | None = None
    signup_code: str | None = None
    # With an invite code, also email a code that proves the address is theirs. Needs email sending in Supabase and
    # {{ .Token }} in its "Confirm signup" template (see README). Off only where Supabase cannot send email.
    signup_confirm_email: bool = True
    # Sign-up for anyone, no invite code: Supabase emails a code that proves the address is theirs. Needs email sending
    # and "Confirm email" on in Supabase, and {{ .Token }} in its "Confirm signup" template (see README).
    open_signup: bool = False

    @field_validator("signup_code")
    @classmethod
    def signup_code_must_be_strong(cls, v: str | None) -> str | None:
        if not v:
            return None
        if len(v) < MIN_SIGNUP_CODE_LENGTH:
            raise ValueError(
                f"FINODE_SIGNUP_CODE must be at least {MIN_SIGNUP_CODE_LENGTH} characters "
                "(generate one with: openssl rand -base64 24)"
            )
        return v

    @field_validator("timezone")
    @classmethod
    def timezone_must_exist(cls, v: str | None) -> str | None:
        if not v:
            return None
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        try:
            ZoneInfo(v)
        except ZoneInfoNotFoundError, ValueError:
            raise ValueError(f"FINODE_TIMEZONE must be a time zone name such as Asia/Kolkata, not {v!r}") from None
        return v

    @property
    def connections_per_process(self) -> int:
        """This process's share of `database_connections` (never none, however many processes there are)."""
        return max(1, self.database_connections // self.web_concurrency)

    @property
    def can_delete_logins(self) -> bool:
        """Removing a person's sign-in needs Supabase's admin API (the service key)."""
        return bool(self.supabase_service_role_key and self.supabase_url)

    @property
    def reset_enabled(self) -> bool:
        return bool(self.password_reset and self.supabase_url and self.supabase_anon_key)

    @property
    def signup_enabled(self) -> bool:
        """Sign-up is closed unless it is open to anyone, or an invite code and the admin key are configured."""
        return self.signup_open or self._signup_by_invite

    @property
    def _signup_by_invite(self) -> bool:
        return bool(self.signup_code and self.supabase_service_role_key and self.supabase_url)

    @property
    def signup_emails_code(self) -> bool:
        """A new account is usable only once the code emailed to its address is entered."""
        invited = self._signup_by_invite and self.signup_confirm_email and bool(self.supabase_anon_key)
        return self.signup_open or invited

    @property
    def signup_open(self) -> bool:
        """Anyone may sign up, without an invite code, once they enter the code emailed to them."""
        return bool(self.open_signup and self.supabase_url and self.supabase_anon_key)

    # .env is shared with docker compose, so keys meant for compose are ignored
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_prefix="FINODE_", extra="ignore")


settings = Settings()
