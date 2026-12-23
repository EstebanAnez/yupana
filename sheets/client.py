"""Connection to Google Sheets with a service account (docs/SHEETS_SETUP.md).

Credentials come from the Streamlit secrets table [gcp_service_account] on Community Cloud, or
from the key file named in GOOGLE_SERVICE_ACCOUNT_FILE on a laptop. This module never reads or
prints the key itself; gspread does.
"""

from dataclasses import dataclass
from pathlib import Path

import settings as config

DEFAULT_KEY_FILE = "credentials/service_account.json"
SETUP = "See docs/SHEETS_SETUP.md for the steps."


class NotSetUp(Exception):
    """Google Sheets is not configured. The message says what is missing, in plain words."""


@dataclass(frozen=True)
class Settings:
    spreadsheet_id: str
    share_email: str


def settings() -> Settings:
    return Settings(config.get("SHEETS_SPREADSHEET_ID"), config.get("SHEETS_SHARE_EMAIL"))


def plain(error: Exception, instead: str = "the CSV") -> str:
    """What went wrong with Google, in words a user can act on. No response body, no secrets."""
    words = str(error)
    if "storageQuotaExceeded" in words or "storage quota" in words.lower():
        return (
            "The service account cannot create files of its own. Create an empty Google Sheet, "
            f"share it with the service account as Editor and set SHEETS_SPREADSHEET_ID. {SETUP}"
        )
    status = getattr(getattr(error, "response", None), "status_code", None)
    if status in (401, 403):
        return f"Google refused access. Share the Sheet with the service account as Editor. {SETUP}"
    if status == 404:
        return f"No Google Sheet has the id in SHEETS_SPREADSHEET_ID. {SETUP}"
    if status == 429:
        return "Google Sheets is busy (too many requests). Try again in a minute."
    code = status or "no code"
    return (
        f"Couldn't reach Google Sheets ({type(error).__name__}, {code}). Your data is safe. "
        f"Try again, or download {instead}."
    )


def _key_file() -> Path:
    return Path(config.get("GOOGLE_SERVICE_ACCOUNT_FILE") or DEFAULT_KEY_FILE)


def has_key() -> bool:
    """Is a service account key there, in Streamlit's secrets or a file? The live demo has none."""
    return bool(config.table("gcp_service_account")) or _key_file().is_file()


def missing() -> str:
    """What Google Sheets still needs, in plain words, or nothing. No network call."""
    if not has_key():
        return f"Google Sheets is not set up yet: no service account key. {SETUP}"
    found = settings()
    if not (found.spreadsheet_id or found.share_email):
        return (
            "Google Sheets needs SHEETS_SPREADSHEET_ID (a Sheet shared with the service account) "
            f"or SHEETS_SHARE_EMAIL. {SETUP}"
        )
    return ""


def connect():
    """A gspread client, or NotSetUp when no credentials are configured."""
    import gspread

    problem = missing()
    if problem:
        raise NotSetUp(problem)
    table = config.table("gcp_service_account")
    key_file = _key_file()
    if table:
        return gspread.service_account_from_dict(table)
    return gspread.service_account(filename=str(key_file))
