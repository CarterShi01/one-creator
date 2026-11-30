"""Compose Account sharing with owner ports and the existing claimed identity."""

from __future__ import annotations

from pathlib import Path
import os

from contexture import current_principal

from oc_app.modules.account.adapters import users as account_users
from oc_app.modules.account.adapters.sharing_client import SignedSharingClient
from oc_app.modules.account.adapters.sharing_store import SharingRepository
from oc_app.modules.account.application.sharing import AccountSharing
from oc_app.modules.account.api.sharing import SharingUnavailable
from oc_app.modules.account.domain.sharing import SharingActor
from oc_app.modules.project.application.portability import ProjectPortability
from oc_app.modules.team.application.expert_catalog import ExpertCatalog
from oc_app.modules.team.application.portability import TeamPortability
from oc_app.platform.http import HUMAN_SESSION_KINDS


def build_account_sharing(services, instance_root: Path) -> AccountSharing:
    accounts = services.account_store.adapter(account_users)

    def actor() -> SharingActor:
        caller = services.caller()
        principal = current_principal()
        links = accounts.list_identities(caller.principal_id)
        return SharingActor(
            caller.ref,
            interactive=principal is not None
            and principal.claims.get("credential_kind") in HUMAN_SESSION_KINDS,
            identity_links=tuple((row["issuer"], row["subject"]) for row in links),
        )

    def client():
        from deployment.pairing import PairingError, official_binding, sign_instance_message
        try:
            binding = official_binding(instance_root)
        except PairingError as error:
            raise SharingUnavailable(f"official_instance_binding_invalid: {error}") from error
        if binding is None:
            return None
        raw_timeout = os.environ.get("OC_SHARING_REQUEST_TIMEOUT_SECONDS", "120").strip()
        if (not raw_timeout.isascii() or not raw_timeout.isdecimal()
                or not 1 <= int(raw_timeout) <= 300):
            raise SharingUnavailable("official_sharing_timeout_configuration_invalid")
        return SignedSharingClient(
            origin=binding["official_home"], instance_id=binding["instance_id"],
            account=binding["account"],
            signer=lambda data: sign_instance_message(instance_root, data),
            timeout_seconds=int(raw_timeout),
        )

    projects = ProjectPortability(
        projects=services.project_api, folder=services.space_api.folder,
        resolve_types=services.team_api.resolve_project_types, clock=services.clock,
    )
    team = TeamPortability(
        team=services.team_api, directory=lambda: services.space_api.team, clock=services.clock,
    )

    def installed(name: str) -> bool:
        try:
            services.team_api.get_role(name)
        except KeyError:
            return False
        return True

    def hands() -> frozenset[str]:
        return frozenset(str(row["name"]) for row in services.team_api.list_hands()["hands"])

    catalog = ExpertCatalog(build=team.starter, installed=installed, hands=hands)
    return AccountSharing(
        repository=SharingRepository(factory=services.relational), actor=actor,
        projects=projects, team=team, catalog=catalog, client=client,
        clock=services.clock, changes=services.resource_changes,
    )
