#!/usr/bin/env python3
"""Exercise Context Protocol declarations without Brain or MCP dependencies."""

import hashlib
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from domain import (  # noqa: E402
    Citizen,
    ContextChannel,
    ContextConfig,
    ContextContractError,
    ContextEnvironment,
    ContextGuide,
    ContextInstructions,
    ContextInventory,
    ContextPack,
    ContextProtocol,
    ContextSink,
    ContextSource,
    DomainDefinition,
    InjectedStore,
    Manager,
    compile_context,
    context_config_field,
    default_context_config,
    schema,
)


OK = []


def check(label, condition, got=None):
    print(("  ✓ " if condition else "  ✗ ") + label +
          ("" if condition else "  | got: %r" % (got,)))
    OK.append(bool(condition))


class Example(Citizen, store=InjectedStore("context-example"), key="slug"):
    title: str
    context: dict = context_config_field(
        factory=lambda: default_context_config(memory_scopes=("project",)))


class ExampleContext:
    target = Example
    resource_template = "example://{example}/context"
    default_sources = (
        ContextSource("project-memory", "memory", "memory://project/example",
                      "Read durable project facts", "When prior decisions matter"),
    )
    default_sinks = (
        ContextSink("project-memory", "memory", "memory_write",
                    "Keep reusable facts", "After a durable finding"),
    )
    default_channels = (
        ContextChannel("handoff", "handoff-file", "Transfer work across nodes"),
    )

    def guide(self):
        return ContextGuide("Example context", "Use stable refs and explicit handoffs.")

    def inventory(self, subject, environment):
        del subject, environment
        return ContextInventory(self.default_sources, self.default_sinks,
                                self.default_channels)

    def instructions(self, subject, environment):
        del subject, environment
        return ContextInstructions(("Read required sources before writing.",))

    def compile(self, subject, environment):
        return compile_context(self, subject, environment)


class ExampleManager(
        Manager, owns=[Example],
        definition=DomainDefinition.declare(
            "example", title="Context example", summary="Context protocol fixture",
            truth_kind="test", operator_id="context-example-manager"),
        context=ExampleContext):
    """Manage the context protocol example."""


def expect_error(label, fn, error_type):
    try:
        fn()
    except error_type:
        check(label, True)
    else:
        check(label, False)


def main():
    config = ContextConfig.from_mapping(default_context_config(memory_scopes=("project",)),
                                        host_kind="project")
    check("ContextConfig round-trips", config.to_dict() ==
          default_context_config(memory_scopes=("project",)))

    environment = ContextEnvironment(principal_ref="principal://founder",
                                     receiver="assistant", visibility="founder",
                                     budget=12000)
    subject = Example(slug="demo", title="Demo",
                      context=default_context_config(memory_scopes=("project",)))
    pack = ExampleContext().compile(subject, environment)
    check("compile returns ContextPack", isinstance(pack, ContextPack))
    check("pack keeps host identity", pack.subject_ref == "example://demo", pack.subject_ref)
    check("pack is JSON-compatible", pack.to_dict()["inventory"]["sources"][0]["id"] ==
          "project-memory")
    first_hash = hashlib.sha256(json.dumps(
        pack.to_dict(), ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode("utf-8")).hexdigest()
    second_hash = hashlib.sha256(json.dumps(
        ExampleContext().compile(subject, environment).to_dict(), ensure_ascii=False,
        sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    check("same subject/environment produces the same ContextPack hash",
          first_hash == second_hash, (first_hash, second_hash))

    context_schema = schema.of_fields(Example, include_write_locked=True)["context"]
    check("context schema is strict", context_schema.get("additionalProperties") is False)
    check("context schema requires all top-level keys",
          set(context_schema.get("required") or ()) ==
          {"version", "environment", "sources", "sinks", "channels"},
          context_schema.get("required"))
    check("Manager stores its protocol", ExampleManager.__context_protocol__ is ExampleContext)

    expect_error("physical paths are rejected",
                 lambda: ContextConfig.from_mapping({
                     **default_context_config(),
                     "environment": {**default_context_config()["environment"],
                                     "explicit_refs": ["C:/secret.txt"]},
                 }), ContextContractError)
    expect_error("duplicate binding ids are rejected",
                 lambda: ContextConfig.from_mapping({
                     **default_context_config(),
                     "sources": [{"id": "same", "kind": "memory"},
                                 {"id": "same", "kind": "memory"}],
                 }), ContextContractError)
    expect_error("Goal cannot inherit WorkItem context",
                 lambda: ContextConfig.from_mapping(
                     default_context_config(inheritance=("workitem",)), host_kind="goal"),
                 ContextContractError)

    class NoContext(Citizen, store=InjectedStore("no-context"), key="slug"):
        title: str

    class InvalidContext:
        target = NoContext
        resource_template = "nocontext://{item}/context"

        def guide(self):
            return None

        def inventory(self, subject, environment):
            return None

        def instructions(self, subject, environment):
            return None

        def compile(self, subject, environment):
            return None

    expect_error("Manager rejects a target without required context",
                 lambda: type("InvalidManager", (Manager,), {}, owns=[NoContext],
                              definition=DomainDefinition.declare(
                                  "invalid", title="Invalid", summary="Invalid fixture",
                                  truth_kind="test", operator_id="invalid-manager"),
                              context=InvalidContext), TypeError)

    check("ContextProtocol remains structural", isinstance(ExampleContext(), ContextProtocol))
    print("\ncontext protocol selftest: %d passed · %d failed" %
          (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
