"""Explicit source-pinned Architecture program review, not write approval."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from contexture.server.application import CompiledDisclosureApplication

    from oc_app.bootstrap.graph_runtime import InstructionReview, SeedManifest


_PINS = {
    "one-creator-system": "2490fa7a06cd6ded86f1910580372cd27a2330ee3e0fbbbe457348d4903ae2f2",
    "one-creator-system/product-direction": "b24af6c236b18d128e693d1e3361ae3c828ebda6bec96f830ba99b24a00ebf21",
    "one-creator-system/hand-management": "5e6aff7abcca2cba845015702038f52c1d5246905d78646ba57e33b96368f130",
    "one-creator-system/hand-management/hands-control": "c09a00605bfc1a3860ab2d8392ba6c05160dce5d85a00e4aeae737cca17f4502",
    "one-creator-system/work-lifecycle": "339979e8b2f4e961d385ef93491a14d58b895440aee27399d5f36ea9ba13159b",
    "one-creator-system/work-lifecycle/task-authority": "dd80f8ae19450d9d67fa5df1d3e93b019ff465d108d01f981f4e1f7e6b2bd08c",
    "one-creator-system/work-lifecycle/task-automation": "8481d65f3827c75414527082d87eff517d7b8a0fec1f5e9c10c1355126b7ee9f",
    "one-creator-system/resident-capabilities": "4b7d33bdd8ca701ba0797b5614f8e22316b75361db0ce5ecbe73d38abeee8e42",
    "one-creator-system/knowledge-context": "3664eafdb12ebafcb21b7cdf0564d1e342751308aaf28668c24ed7b80b98b737",
    "one-creator-system/deployment-boundaries": "b32988f2c678239509f35f7d8fd5bf4c4de0ad75f02c25ca58da02a0faf43cb6",
    "one-creator-system/brain": "69697daa1812ad942a3d7656a5d8e9c17e7f064bd92f602a7a26e713aa9a9261",
    "one-creator-business": "65da8c292c2924610b50486174d3f80a77900380c356611c4ddf877beb813645",
    "one-creator-business/project": "22b2f7484e845169474a45c69f01e9551b11271d1a4da1d3a6beec4a1a7ca6de",
    "one-creator-business/project-intent": "9e9e0809524d0dc1158d9f487186a3c6a0e33acc96f58358fe6bf083be5cd245",
    "one-creator-business/reconciliation": "9bcd5964f5457a88bd87738f6d37cd25df8531b4d02bbfe4433ab73e455117c4",
    "one-creator-business/work": "2a3ca9184c0d5ad6877b055a336902b845fad91150fc47cc61a2c12667e7f5cc",
    "one-creator-business/automation": "71b212d061813f78d654e2dea93bb293e3539098dfdcf6f4980d6fd1b4b0df96",
    "one-creator-business/hands": "2e32c5d1653da6b598b11c9fc1c2cbd40366170ff4a223cfa20834f10021d38b",
    "one-creator-business/infrastructure": "7335ab34bbc0de535b4d6103e3cb754c839b6020d432e801edd01eab54353537",
    "one-creator-business/team": "d88b50e18e06207c6e1df61a7dcc4877d68b895830f6f414d5bdaf91080155de",
    "one-creator-business/notebook": "325f94ef1f2f8875bbce3fdfc80677e7b781c5784b702ee1cfc5b4ad7702ecc7",
    "one-creator-business/account": "bf3e00255c80cce4f3a2dd6db9a10e513e3a0b9a5c5a743b71bad7a9d085e8a5",
    "one-creator-business/schedule": "ed37c83a59609ea04df3863c6443a59c1586aa68aa6e424aa707fd9a819b623a",
    "one-creator-business/audit": "97b77ae13688a997cb202a2e15e83e4935df7eea233d241fdc3629d7edc17e1d",
}

_NAVIGATION = {
    "one-creator-system/hand-management": (
        ("hands-control", "one-creator-system/hand-management/hands-control"),
    ),
    "one-creator-system/work-lifecycle": (
        ("task-authority", "one-creator-system/work-lifecycle/task-authority"),
        ("task-automation", "one-creator-system/work-lifecycle/task-automation"),
        ("hand-management/hands-control", "one-creator-system/hand-management/hands-control"),
    ),
}


def reviewed_instructions(
    compiled: CompiledDisclosureApplication, manifest: SeedManifest,
) -> dict[str, InstructionReview]:
    """Bind reviewed same-graph navigation to the supplied stable seed IDs.

    Business-domain Runtime refs remain literal evidence for another, separately
    authorized MCP surface. Generic read-only guardrails stay Text. Only the four
    explicitly reviewed same-graph navigation spans become NodeRefs; typed uses
    are already handled by normal lowering. Any source change needs new review.
    """
    from contexture import Role, Skill
    from contexture.core.graph.model import InstructionTemplate

    from oc_app.bootstrap.graph_runtime import InstructionReview

    manifest.validate(compiled, "architecture")
    nodes = {ref: node for ref, node in compiled.index.walk() if isinstance(node, (Role, Skill))}
    if set(nodes) != set(_PINS):
        raise ValueError("Architecture program inventory changed; explicit review is required")
    identities = dict(manifest.node_ids)
    result: dict[str, InstructionReview] = {}
    for ref, node in nodes.items():
        source = node.instructions
        spans = []
        for literal, target in _NAVIGATION.get(ref, ()):
            if source.count(literal) != 1:
                raise ValueError("Reviewed Architecture navigation span changed: " + ref)
            spans.append((source.index(literal), literal, identities[target]))
        parts: list[dict[str, str]] = []
        offset = 0
        for position, literal, target_id in sorted(spans):
            if position < offset:
                raise ValueError("Reviewed Architecture navigation spans overlap")
            if position > offset:
                parts.append({"kind": "Text", "text": source[offset:position]})
            parts.append({"kind": "NodeRef", "target_id": target_id})
            offset = position + len(literal)
        if offset < len(source):
            parts.append({"kind": "Text", "text": source[offset:]})
        review = InstructionReview(
            "sha256:" + _PINS[ref], InstructionTemplate.from_json({"parts": parts}),
        )
        review.verify_source(source)
        result[identities[ref]] = review
    return result
