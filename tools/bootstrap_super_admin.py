"""
FloodCanTho Super Admin Bootstrap.

Version: 1.0

Internal CLI tool for creating the first super administrator.

Security:
- No hardcoded credentials.
- Hidden password input.
- Argon2id password hashing.
- Transactional account creation.
- Duplicate account protection.
- Super administrator uniqueness within bootstrap.
- Audit logging.

Never expose this tool through a public HTTP endpoint.
"""

import argparse
import getpass
import sqlite3
import sys

from pathlib import Path
from dataclasses import dataclass
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)

from backend.database import database_session

from backend.auth_security import (
    hash_password,
    utc_now_string,
)


# ==================================================
# 01. BOOTSTRAP EXCEPTIONS
# ==================================================

class BootstrapError(Exception):
    """Super administrator bootstrap failed."""


class SuperAdminAlreadyExistsError(BootstrapError):
    """A super administrator already exists."""


class BootstrapEmailConflictError(BootstrapError):
    """The requested email belongs to another account."""


class BootstrapDatabaseError(BootstrapError):
    """The authentication database is not ready."""


# ==================================================
# 02. INPUT VALIDATION
# ==================================================

class BootstrapRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        hide_input_in_errors=True,
    )

    full_name: Annotated[
        str,
        Field(min_length=2, max_length=150),
    ]

    email: Annotated[
        EmailStr,
        Field(max_length=254),
    ]

    password: Annotated[
        SecretStr,
        Field(min_length=12, max_length=128),
    ]

    confirm_password: Annotated[
        SecretStr,
        Field(min_length=12, max_length=128),
    ]

    @field_validator("full_name", mode="before")
    @classmethod
    def normalize_name(cls, value):

        if not isinstance(value, str):

            raise ValueError(
                "Invalid full name."
            )

        if any(
            ord(character) < 32
            or ord(character) == 127
            for character in value
        ):

            raise ValueError(
                "Invalid full name."
            )

        return " ".join(value.split())

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):

        if isinstance(value, str):

            return value.strip().casefold()

        return value

    @model_validator(mode="after")
    def validate_password_confirmation(self):

        if (
            self.password.get_secret_value()
            != self.confirm_password.get_secret_value()
        ):

            raise ValueError(
                "Passwords do not match."
            )

        return self


# ==================================================
# 03. PUBLIC BOOTSTRAP RESULT
# ==================================================

@dataclass(frozen=True)
class BootstrapResult:

    user_id: int

    full_name: str

    email: str

    role: str

    email_verified: bool

    is_active: bool

    created_at: str


# ==================================================
# 04. DATABASE READINESS
# ==================================================

REQUIRED_TABLES = frozenset({
    "users",
    "auth_identities",
    "user_sessions",
    "auth_tokens",
    "audit_logs",
    "schema_migrations",
    "google_auth_challenges",
})


def validate_database(connection):
    from backend.database import postgres_enabled, validate_postgres_database
    if postgres_enabled():
        validate_postgres_database(connection)
        return

    tables = {
        row["name"]
        for row in connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
        """)
    }

    if not REQUIRED_TABLES.issubset(tables):

        raise BootstrapDatabaseError(
            "Authentication database is not ready."
        )

    versions = {
        row["version"]
        for row in connection.execute("""
            SELECT version
            FROM schema_migrations
        """)
    }

    if not {1, 2}.issubset(versions):

        raise BootstrapDatabaseError(
            "Required database migrations are missing."
        )

    foreign_keys = connection.execute(
        "PRAGMA foreign_keys"
    ).fetchone()[0]

    if foreign_keys != 1:

        raise BootstrapDatabaseError(
            "Foreign key enforcement is disabled."
        )


# ==================================================
# 05. EXISTING ADMIN VALIDATION
# ==================================================

def ensure_bootstrap_available(
    connection,
    email=None,
):

    existing_admin = connection.execute("""
        SELECT id
        FROM users
        WHERE role = 'super_admin'
        LIMIT 1
    """).fetchone()

    if existing_admin is not None:

        raise SuperAdminAlreadyExistsError(
            "A super administrator already exists."
        )

    if email is not None:

        existing_account = connection.execute("""
            SELECT id
            FROM users
            WHERE email = ? COLLATE NOCASE
            LIMIT 1
        """, (email,)).fetchone()

        if existing_account is not None:

            raise BootstrapEmailConflictError(
                "Email already belongs to an account."
            )


# ==================================================
# 06. BOOTSTRAP STATUS
# ==================================================

def inspect_bootstrap_status():

    with database_session() as connection:

        validate_database(connection)

        row = connection.execute("""
            SELECT COUNT(*) AS total
            FROM users
            WHERE role = 'super_admin'
        """).fetchone()

        return row["total"]


# ==================================================
# 07. CREATE SUPER ADMIN
# ==================================================

def bootstrap_super_admin(
    request: BootstrapRequest,
) -> BootstrapResult:

    if not isinstance(
        request,
        BootstrapRequest,
    ):

        raise BootstrapError(
            "Invalid bootstrap request."
        )

    email = str(request.email).casefold()

    # Pre-check before expensive password hashing.

    with database_session() as connection:

        validate_database(connection)

        ensure_bootstrap_available(
            connection,
            email,
        )

    password_hash = hash_password(
        request.password.get_secret_value()
    )

    try:

        with database_session() as connection:

            connection.execute(
                "BEGIN IMMEDIATE"
            )

            validate_database(connection)

            # Recheck under the write lock to prevent
            # concurrent super administrator creation.

            ensure_bootstrap_available(
                connection,
                email,
            )

            now = utc_now_string()

            cursor = connection.execute("""
                INSERT INTO users (
                    full_name,
                    email,
                    password_hash,
                    role,
                    email_verified,
                    is_active,
                    created_at,
                    updated_at
                )
                VALUES (
                    ?, ?, ?,
                    'super_admin',
                    1, 1,
                    ?, ?
                )
            """, (
                request.full_name,
                email,
                password_hash,
                now,
                now,
            ))

            user_id = cursor.lastrowid

            connection.execute("""
                INSERT INTO audit_logs (
                    actor_id,
                    action,
                    target_type,
                    target_id,
                    created_at
                )
                VALUES (
                    ?,
                    'super_admin_bootstrapped',
                    'user',
                    ?,
                    ?
                )
            """, (
                user_id,
                user_id,
                now,
            ))

            result = BootstrapResult(
                user_id=user_id,
                full_name=request.full_name,
                email=email,
                role="super_admin",
                email_verified=True,
                is_active=True,
                created_at=now,
            )

        return result

    except sqlite3.IntegrityError:

        raise BootstrapError(
            "Administrator creation violated database constraints."
        ) from None


# ==================================================
# 08. INTERACTIVE CLI
# ==================================================

def run_interactive_bootstrap():

    print("===== FLOODCANTHO SUPER ADMIN BOOTSTRAP =====")

    existing = inspect_bootstrap_status()

    if existing != 0:

        raise SuperAdminAlreadyExistsError(
            "Super administrator already configured."
        )

    if not sys.stdin.isatty():

        raise BootstrapError(
            "An interactive terminal is required."
        )

    print("Create the first system administrator.")
    print("Use an email address you personally control.")
    print("Password length: 12 to 128 characters.")
    print()

    full_name = input(
        "Full name: "
    ).strip()

    email = input(
        "Email: "
    ).strip()

    password = getpass.getpass(
        "Password: "
    )

    confirm_password = getpass.getpass(
        "Confirm password: "
    )

    try:

        request = BootstrapRequest(
            full_name=full_name,
            email=email,
            password=password,
            confirm_password=confirm_password,
        )

    except ValidationError:

        raise BootstrapError(
            "Invalid name, email or password confirmation."
        ) from None

    finally:

        del password
        del confirm_password

    print()
    print("===== CONFIRM ADMINISTRATOR =====")
    print("Full name:", request.full_name)
    print("Email:", request.email)
    print("Role: super_admin")
    print("Email verification: trusted local bootstrap")
    print("Account status: active")
    print()

    confirmation = input(
        "Type CREATE to continue: "
    ).strip()

    if confirmation != "CREATE":

        print("[CANCELLED] No account created.")

        return 0

    result = bootstrap_super_admin(
        request
    )

    print("\n===== FINAL RESULT =====")

    print("[PASS] Super administrator created")

    print("User ID:", result.user_id)

    print("Role:", result.role)

    print("Email verified:", result.email_verified)

    print("Account active:", result.is_active)

    return 0


# ==================================================
# 09. COMMAND LINE ENTRY POINT
# ==================================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "FloodCanTho internal Super Admin bootstrap"
        ),
    )

    parser.add_argument(
        "--status",
        action="store_true",
        help="Inspect bootstrap status without creating an account.",
    )

    args = parser.parse_args()

    try:

        if args.status:

            total = inspect_bootstrap_status()

            print("===== SUPER ADMIN STATUS =====")
            print("Super administrators:", total)
            print("Bootstrap available:", total == 0)

            return 0

        return run_interactive_bootstrap()

    except BootstrapError as error:

        print("[FAIL]", str(error))

        return 1

    except (KeyboardInterrupt, EOFError):

        print("\n[CANCELLED] Bootstrap interrupted.")

        return 1

    except Exception:

        print("[FAIL] Unexpected bootstrap error.")

        return 1


if __name__ == "__main__":

    raise SystemExit(main())