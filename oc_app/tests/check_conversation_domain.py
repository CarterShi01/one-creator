"""Conversation is a native, owner-isolated OC App domain."""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import tempfile

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.conversation import ConversationRole
from oc_app.platform.persistence.object_db import connect, immediate_transaction


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-conversation-") as directory:
        old = os.environ.get("OC_STORAGE_ROOT")
        os.environ["OC_STORAGE_ROOT"] = directory
        try:
            owner = SystemAPI(compile_parts(name="conversation", roots=(ConversationRole,),
                                           channels=OneCreatorChannels(principal="carter")).disclosure)
            created = await owner.invoke("conversation/create-conversation", {
                "anchor": {"kind": "project", "slug": "one-creator", "label": "One Creator"},
            })
            item = created["conversation"]
            assert item["id"].startswith("sess-") and "owner" not in item
            appended = await owner.invoke("conversation/append-conversation-turn", {
                "conversation_id": item["id"], "question": "  What is next? ", "run_id": "run-1", "flow_id": "ask",
            })
            assert appended["conversation"]["preview"] == "What is next?"
            listed = await owner.invoke_read_only("conversation/list-conversations")
            assert listed["groups"][0]["sessions"][0]["id"] == item["id"]
            intruder = SystemAPI(compile_parts(name="conversation", roots=(ConversationRole,),
                                              channels=OneCreatorChannels(principal="other")).disclosure)
            try:
                await intruder.invoke_read_only("conversation/get-conversation", {"conversation_id": item["id"]})
            except Exception as error:
                assert "not found" in str(error)
            else:
                raise AssertionError("cross-owner conversation read succeeded")
            # A pre-cutover private session row is imported losslessly and
            # keeps its public API shape and deep-link id.
            with contextlib.closing(connect()) as db, immediate_transaction(db):
                db.execute("CREATE TABLE session (id TEXT PRIMARY KEY, owner_ref TEXT, created_at TEXT, updated_at TEXT, doc TEXT)")
                legacy = {"schema_version": 1, "id": "sess-legacy", "owner": "carter", "runtime": "panel", "preview": "old", "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z", "flow_ids": [], "turns": []}
                db.execute("INSERT INTO session VALUES(?,?,?,?,?)", ("sess-legacy", "principal://carter", legacy["created_at"], legacy["updated_at"], json.dumps(legacy)))
            migrated = await owner.invoke_read_only("conversation/get-conversation", {"conversation_id": "sess-legacy"})
            assert migrated["conversation"]["id"] == "sess-legacy"
            assert "owner" not in migrated["conversation"] and "runtime" not in migrated["conversation"]
        finally:
            if old is None: os.environ.pop("OC_STORAGE_ROOT", None)
            else: os.environ["OC_STORAGE_ROOT"] = old


if __name__ == "__main__":
    asyncio.run(check())
    print("oc_app Conversation: native owner isolation and legacy-session import pass")
