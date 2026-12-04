"""Read the installed Yuque CLI's public JSON interface."""

import json
import subprocess
from dataclasses import dataclass
from typing import Any


class YuqueError(RuntimeError):
    """A source failure safe to show in Cognee."""


class AuthorizationRequired(YuqueError):
    """The installed CLI needs its owner's authorization."""


@dataclass(frozen=True)
class Identity:
    id: str
    name: str


@dataclass(frozen=True)
class Repository:
    id: str
    name: str
    namespace: str


AUTH_HELP = "Run yuque --force whoami in the Cognee backend, then reconnect Yuque."


class YuqueCLI:
    def __init__(self, executable: str = "yuque"):
        self.executable = executable

    def run(self, *args: str) -> Any:
        command = [self.executable, *args, "--json"]
        try:
            result = subprocess.run(
                command,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=15 if args == ("whoami",) else 60,
                check=False,
            )
        except FileNotFoundError as error:
            raise YuqueError("Install the Yuque CLI in the Cognee backend.") from error
        except subprocess.TimeoutExpired as error:
            if b"Open this URL to authenticate:" in (error.stderr or b""):
                raise AuthorizationRequired(AUTH_HELP) from None
            raise YuqueError(
                "Yuque CLI timed out. Check the backend connection to Yuque."
            ) from error
        if result.returncode == 3:
            raise AuthorizationRequired(AUTH_HELP)
        if result.returncode:
            raise YuqueError(f"Yuque CLI failed with exit code {result.returncode}.")
        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError:
            raise YuqueError("Expected JSON output from the Yuque CLI.") from None

    def identity(self) -> Identity:
        user = self.run("whoami")
        if (
            not isinstance(user, dict)
            or type(user.get("id")) is not int
            or user["id"] <= 0
        ):
            raise YuqueError("Expected a valid account ID from the Yuque CLI.")
        for label in (user.get("name"), user.get("login")):
            if isinstance(label, str) and label.strip():
                return Identity(str(user["id"]), label)
        raise YuqueError("Expected an account name or login from the Yuque CLI.")

    def require_account(self, account_id: str) -> None:
        if self.identity().id != account_id:
            raise AuthorizationRequired(
                "The active Yuque CLI account changed. Reconnect Yuque."
            )

    def repositories(self) -> list[Repository]:
        found = {}
        for scope in ("User", "Group"):
            scope_ids = set()
            offset = 0
            while True:
                rows = self.run(
                    "list",
                    "repos",
                    "--user-type",
                    scope,
                    "--offset",
                    str(offset),
                    "--limit",
                    "100",
                )
                if not isinstance(rows, list):
                    raise YuqueError("Expected a repository list from Yuque.")
                if not rows:
                    break
                for row in rows:
                    if (
                        not isinstance(row, dict)
                        or type(row.get("id")) is not int
                        or row["id"] <= 0
                        or not all(
                            isinstance(row.get(key), str) and row[key].strip()
                            for key in ("name", "namespace")
                        )
                    ):
                        raise YuqueError(
                            "Expected a repository ID, name and namespace from the Yuque CLI."
                        )
                    repo = Repository(str(row["id"]), row["name"], row["namespace"])
                    if repo.id in scope_ids:
                        raise YuqueError(
                            "Yuque inventory repeated a repository. Retry Refresh."
                        )
                    scope_ids.add(repo.id)
                    found[repo.id] = repo
                offset += len(rows)
        return list(found.values())
