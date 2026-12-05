"""Register the connector and its local CLI connection action with Cognee."""

import asyncio
import os
from typing import Annotated
from uuid import UUID

from cognee.modules.integrations import ingestion
from cognee.modules.integrations.base import (
    IntegrationSettings,
    OAuthIntegration,
    refuse_parent,
)
from cognee.modules.integrations.credentials import (
    CrossUserConflictError,
    change_provider_metadata,
    get_credential_by_account,
    revoke_credential_if_current,
    upsert_credential,
)
from cognee.modules.integrations.outbound import (
    OutboundHttpDisabledError,
    require_outbound_http,
)
from cognee.modules.integrations.registry import use_integration
from cognee.modules.users.methods import get_authenticated_user
from cognee.modules.users.methods.get_authenticated_user import REQUIRE_AUTHENTICATION
from cognee.modules.users.methods.get_default_user import get_default_user
from cognee.modules.users.models import User
from fastapi import Depends, FastAPI, HTTPException

from .client import AuthorizationRequired, YuqueCLI, YuqueError
from .source import discover, yuque_source
from .subscriptions import RULES_KEY, normalize

PROVIDER = "yuque"
SELECTION_KEY = "selected_repositories"


async def _require_owner(user_id: UUID):
    configured = os.environ.get("YUQUE_COGNEE_OWNER_ID")
    if configured:
        try:
            owner = UUID(configured)
        except ValueError as error:
            raise HTTPException(
                503, "YUQUE_COGNEE_OWNER_ID must be a valid Cognee user UUID."
            ) from error
    elif REQUIRE_AUTHENTICATION:
        raise HTTPException(
            503, "Set YUQUE_COGNEE_OWNER_ID to the Cognee user who owns this CLI."
        )
    else:
        owner = (await get_default_user()).id
    if owner != user_id:
        raise HTTPException(403, "The Yuque CLI belongs to another Cognee user.")


async def connection_client(credential) -> YuqueCLI:
    """Get the CLI bound to this connection, or end a rejected authorization."""
    await _require_owner(credential.user_id)
    require_outbound_http(PROVIDER)
    cli = YuqueCLI()
    await _check_account(cli, credential)
    return cli


async def _check_account(cli, credential):
    try:
        await asyncio.to_thread(cli.require_account, credential.provider_account_id)
    except AuthorizationRequired:
        await revoke_credential_if_current(credential)
        raise


class YuqueIntegration(OAuthIntegration):
    provider = PROVIDER
    settings_cls = IntegrationSettings
    resource_selection_key = SELECTION_KEY
    resource_selection_allows_all = False

    def authorize_url(self, state):
        raise RuntimeError("Connect through the installed Yuque CLI.")

    async def exchange_code(self, code):
        raise RuntimeError("Yuque uses the local CLI session.")

    def parse_installation(self, token_response):
        raise RuntimeError("Yuque uses the local CLI session.")

    def frontend_base_url(self):
        return ""

    def dataset_name(self, credential):
        return ingestion.dataset_name_for_account(
            PROVIDER, "", str(credential.provider_account_id)
        )

    async def sync_now(self, credential):
        await ingestion.run_sync(PROVIDER, credential, self._sync_source)

    async def _sync_source(self, credential, counts):
        cli = await connection_client(credential)
        metadata = credential.provider_metadata or {}
        selection = metadata.get(SELECTION_KEY)
        if not isinstance(selection, list) or not all(
            isinstance(item, str) for item in selection
        ):
            raise YuqueError("Invalid Yuque repository selection.")
        try:
            rules = normalize(metadata.get(RULES_KEY))
        except ValueError as error:
            raise YuqueError(f"Invalid Yuque document rules. {error}") from error
        inventory = await asyncio.to_thread(
            discover,
            cli,
            selection,
            ingestion.extraction_checkpoint(credential),
            rules,
        )
        await _check_account(cli, credential)
        await ingestion.sync_scopes(
            PROVIDER,
            credential,
            counts,
            scopes=["documents"],
            dataset_name=self.dataset_name(credential),
            make_source=lambda scope, name, check_active: yuque_source(
                cli,
                inventory,
                name,
                check_active,
                account_id=credential.provider_account_id,
            ),
        )
        return ("degraded" if counts["failed"] else "ok"), counts

    async def list_resources(self, credential, *, parent=None):
        refuse_parent(PROVIDER, parent)
        cli = await connection_client(credential)
        repos = await asyncio.to_thread(cli.repositories)
        await _check_account(cli, credential)
        metadata = credential.provider_metadata or {}
        resources = [
            {"id": repo.id, "name": repo.name, "description": repo.namespace}
            for repo in repos
        ]
        # Preserve display names for selected repositories that left the visible inventory.
        visible = {repo.id for repo in repos}
        for repo_id in metadata.get(SELECTION_KEY, []):
            if repo_id not in visible:
                resources.append(
                    {
                        "id": repo_id,
                        "name": metadata.get("repository_names", {}).get(
                            repo_id, repo_id
                        ),
                        "description": "Previously selected; currently unavailable.",
                    }
                )
        return resources

    async def validate_resource_selection(self, credential, resource_ids):
        if not resource_ids:
            return
        resources = await self.list_resources(credential)
        names = {repo["id"]: repo["name"] for repo in resources}
        if any(repo_id not in names for repo_id in resource_ids):
            raise ValueError("Choose repositories from the available list.")
        await change_provider_metadata(
            PROVIDER,
            credential.provider_account_id,
            lambda current: {
                "repository_names": {
                    **current.get("repository_names", {}),
                    **{repo_id: names[repo_id] for repo_id in resource_ids},
                }
            },
        )


def install(app: FastAPI) -> None:
    # Cognee 1.6.11 resolves sync_scopes' cursor prefix through its host provider table.
    ingestion._PROVIDERS[PROVIDER] = ingestion._Provider(
        prefix="yuque",
        source_module=yuque_source.__module__,
        source_name=yuque_source.__name__,
    )
    use_integration(YuqueIntegration())

    @app.post("/api/v1/integrations/yuque/connect", tags=["integrations"])
    async def connect(user: Annotated[User, Depends(get_authenticated_user)]):
        await _require_owner(user.id)
        try:
            require_outbound_http(PROVIDER)
            identity = await asyncio.to_thread(YuqueCLI().identity)
        except OutboundHttpDisabledError as error:
            raise HTTPException(503, str(error)) from error
        except AuthorizationRequired as error:
            raise HTTPException(409, str(error)) from error
        except YuqueError as error:
            raise HTTPException(502, str(error)) from error
        existing = await get_credential_by_account(PROVIDER, identity.id)
        metadata = (
            {} if existing and existing.user_id == user.id else {SELECTION_KEY: []}
        )
        try:
            await upsert_credential(
                provider=PROVIDER,
                user_id=user.id,
                provider_account_id=identity.id,
                account_label=identity.name,
                auth_type="cli",
                token_payload={},
                provider_metadata=metadata,
            )
        except CrossUserConflictError as error:
            raise HTTPException(
                409, "Another Cognee user owns this connection."
            ) from error
        return {"connected": True, "accountLabel": identity.name}
