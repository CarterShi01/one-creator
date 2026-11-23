"""Source-pinned Runtime semantic review, never approval or source acceptance.

The original 141 programs and three explicitly owned additions were read.
The original source texts are preserved; ownership completion is a source
proposal, not permission to adopt or execute it. Any remaining navigation gap
is recorded, not accepted as literal Text.
No discovery parser, business service invocation, or identity authority lives
here. All target IDs come from the caller's exact reviewed SeedManifest.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from contexture.server.application import CompiledApplication

    from .graph_runtime import InstructionReview, LoweringContracts, SeedManifest


_PINS = {
    "project": "9553339e6f218f7b1269f74936a784faf0fc4d78e073df8fda9bb20ae4682f3a",
    "project/types": "22a69d3d6d2788f69ec26b22e6035428e5fe1abce61f27e963f5b3d1549d28aa",
    "project/resource": "60679d89ea4b07b3c40e86b365788d9335b37e44ca1afd8070beabfbc0db5f16",
    "work": "297f2e0414e9224161bfde4a2da1132e6f67f230b17fdb708cf43ab911f5d6b1",
    "work/claim": "8ac766aa7fabbbae2c38c54e10ec091112c50b5dc940b15fa7c6927b9b948aae",
    "work/planning": "288897ec58390d15275522050bb8fbdb800473804aa08af08218325f44f4a88c",
    "work/planning/plan-work": "267bb41a87d5a901be49b4df4873713b1f6baded4ef2507c36d74f2aaf8b9522",
    "work/planning/frame-outcome": "00193d147e12eb8785173c6a8c6a4706ab1aef5b011de8fc30c563fa9dcda486",
    "work/planning/compose-team": "ac05b1b38e332d70a1cc9e129167332b7f981787428cf73ad4b775c5de58e88b",
    "work/planning/design-task-dag": "9083d921cf413df99d4d3a17151c2e7be211623d692b588f00217873bc897da1",
    "work/planning/critique-plan": "e44655b2ff65cd71dd8f897b7eacff072bff61e81c48d21472a821ed664babd9",
    "work/task-execution": "b387bdbdedec0e2c891c34cd824ad872d0e0192f185c7cd23010fbb67e51dcd5",
    "work/task-execution/task-result": "b7716f8907b3e3a344fd034a82d91e509d5f78af5a508f2cb5ec5eddb38714f8",
    "work/root-task-execution": "8d444b4046d474a1cb1bf817707d5eacb69ede6cddbef3e98c9079bcb7aba804",
    "work/root-task-execution/root-task-result": "5aaedcafc84bbaf08cd0172bf68ad2ec43ee9cc367554ee60f8cf31f60522cc9",
    "work/root-task-execution/root-task-result/task-result": "b7716f8907b3e3a344fd034a82d91e509d5f78af5a508f2cb5ec5eddb38714f8",
    "work/root-task-execution/root-task-result/project-knowledge": "7bcaed2084aee124d396547268744e295f5a36729445102a74c0f71a619f1cfc",
    "team": "11c89bbe199011ea693790f8e3b60c89f8232cdc581466d6f12722d4da1d45a5",
    "team/area": "1831aa062d917178ca2bd8eff73928ce0e28f711086b5f25ebff86738fa9f9fa",
    "team/area/manage-area-project": "d82d4882a4d30eb52aa28b9e0c71e1abbdabd0e43b306184a4c9f23eb856c57c",
    "team/automation-operator": "f68c4bf7e0376f34232ba985c7ccfab0009a2fec6084619a9330c8ff711895c7",
    "team/architect": "35993142a9596e3b918a508e61c7133cf51d6b21009766543f47b325f408d0a6",
    "team/architect/software-development": "e7135d4d984280f78040de979858281caab1416293dc84eb7047c44fca3ecd42",
    "team/architect/diagramming": "50d76b5f0913d5d3217f00abeb0d7e0e1d2da234b36a3bdacfea6c0d990277e7",
    "team/architect/mcp-builder": "c84778bf8631da00c2c0ed2b44bb779fd2a7abaae553d2096350ff0f243ac55e",
    "team/architect/architecture-review-rubric": "cdc967e04f6bb030f7af22c8c23c1523ba85e6eb861dbcf886b889fff2d6316d",
    "team/architect/write-design-doc": "6a4498d39066986c7c268d1aa16be0b5f9285d8d264efe1758fc994c664d57fd",
    "team/code-reviewer": "67c68299d328406ccdf24fb388bab2e34071c2ebc40214e96f335d5c34038604",
    "team/code-reviewer/software-development": "e7135d4d984280f78040de979858281caab1416293dc84eb7047c44fca3ecd42",
    "team/code-reviewer-codex": "928aac0a83fba849532a77f91bedafdc765f12eccd001ead4b76dde7cde069b7",
    "team/code-reviewer-codex/software-development": "e7135d4d984280f78040de979858281caab1416293dc84eb7047c44fca3ecd42",
    "team/claude-vscode-operator": "79763158c73c8472e4a9d949e7f3c7d3bbca905303b23c40058a5759d8fd92ef",
    "team/content-writer": "87fb956c9441b09de8c6305e8cffba93b63126dd0e345b9135955a7bb5c52500",
    "team/content-writer/creative": "795d5d32e46b0f84e53a742792d1cd1e949121c9dca7d70a5bbacf0b13a788b7",
    "team/copilot-operator": "59830ab1f8953e785d3ac5c5e995900f434121a42cf6ac83e6a7467cd56c0b1c",
    "team/copilot-vscode-operator": "87977993f3cdcf448d1bef986ec7172ebe963e03280e1f7cf279dd3723dcb8f1",
    "team/cto": "f75809be920e3b514f072073b430072b085132cc59774f887f49b164e3e48f2a",
    "team/cto/kanban-orchestrator": "9d7972b5e0804fea93f5a79293d9c05bf28b1d045070bfe7c766a0bbc1037bd5",
    "team/data": "d5cc6bce451e191515176685512b9a913e8e2cc6ba8a2a59beb5714dd8eaaeb8",
    "team/designer": "f3516d750e435959d4d78e4a2972e333f7273d3b19ce0b37b18ea32da261fbff",
    "team/designer/creative": "795d5d32e46b0f84e53a742792d1cd1e949121c9dca7d70a5bbacf0b13a788b7",
    "team/designer/diagramming": "50d76b5f0913d5d3217f00abeb0d7e0e1d2da234b36a3bdacfea6c0d990277e7",
    "team/dev": "3547bfcb04e3e6297d063913d8e1d032f202fc30e21c0ca0676d986d31c2fc20",
    "team/dev/software-development": "e7135d4d984280f78040de979858281caab1416293dc84eb7047c44fca3ecd42",
    "team/dev-codex": "feaf7807bb26f53aca0e1242928eecf2cdbff7f167ffb95cedc3fe1d0d51de99",
    "team/dev-codex/software-development": "e7135d4d984280f78040de979858281caab1416293dc84eb7047c44fca3ecd42",
    "team/devops": "1e2f443042d667eb212f86c83ac822820d7e599fe27601dad48377bc18a35c03",
    "team/finance": "1e5fc6c0d3e1a5dbcf77ca8afebcdb52a7dc515f746c038393646b1e62be1e24",
    "team/finance/productivity": "ae46f4ee5c458f1b65f12b0e09693c1dd503091d06b6951739c95e891958d4e3",
    "team/finance/research": "3342e9220dcecad87587b7cb971c5dc148ec9beea398652acf3b5847cb7ad54e",
    "team/frontend": "3cae7eb29caba85a67fbf68d8f7f2ea77f1d77a30da7cd67f2f0b2ff468e08e5",
    "team/frontend/software-development": "e7135d4d984280f78040de979858281caab1416293dc84eb7047c44fca3ecd42",
    "team/goal": "6df5f33e91f160a972243836323e75a46ad4ae3e8de7deab3d883cd651547cc7",
    "team/goal/manage-goal-project": "8eab2a18026295da80761d21e9beb54e42c87fb36c84224437aa26608ba2b144",
    "team/growth": "151c739a951844a659eb54774e31b252f5685b61b2fda3e3b90694d83f7e0b2c",
    "team/growth/productivity": "ae46f4ee5c458f1b65f12b0e09693c1dd503091d06b6951739c95e891958d4e3",
    "team/growth/research": "3342e9220dcecad87587b7cb971c5dc148ec9beea398652acf3b5847cb7ad54e",
    "team/HumanAgentCoIntent": "c94bb6d0050b86387bf98ddbff44118367af2742317ef637a2048267799f6696",
    "team/marketing-lead": "70b801d08d8af51c26be25f4b350a5150f710f10ab850df1f69626a44df358c8",
    "team/marketing-lead/productivity": "ae46f4ee5c458f1b65f12b0e09693c1dd503091d06b6951739c95e891958d4e3",
    "team/marketing-lead/research": "3342e9220dcecad87587b7cb971c5dc148ec9beea398652acf3b5847cb7ad54e",
    "team/mongolist": "1af08c2abd9c14c7a76bfd7f58873d58d41983cd3cd480c13bd435ff54e1ca7f",
    "team/oc-revolution": "1800686a0caac5a9fd7fae01f56fd92322dd816d4c08683b8c147ff96e63ae20",
    "team/oc-revolution/research": "3342e9220dcecad87587b7cb971c5dc148ec9beea398652acf3b5847cb7ad54e",
    "team/oc-revolution/software-development": "e7135d4d984280f78040de979858281caab1416293dc84eb7047c44fca3ecd42",
    "team/office-docs-codex": "109ce7875432ddfe5ee794d702a76c5be160f1f68d6f501bdf67baf13c8cb435",
    "team/pm": "a338eb1d0899758456883cd23ff861ba848e0ece180476c155199de1e475e6f5",
    "team/pm/productivity": "ae46f4ee5c458f1b65f12b0e09693c1dd503091d06b6951739c95e891958d4e3",
    "team/pm/research": "3342e9220dcecad87587b7cb971c5dc148ec9beea398652acf3b5847cb7ad54e",
    "team/pm/write-prd": "d4bf084e975fe68c6334c2a3c769b1f7b6c4805cd5b32a2a1af76960b25d3801",
    "team/qa": "166d3249fba84d8f7c8928151f0aabcb3550ee70c0d2a05816d1da45d9c52a9c",
    "team/qa/software-development": "e7135d4d984280f78040de979858281caab1416293dc84eb7047c44fca3ecd42",
    "team/researcher": "1a4645b0db70cca511f3617123894a68dfb798d0d2c0932516106a6635af8020",
    "team/researcher/research": "3342e9220dcecad87587b7cb971c5dc148ec9beea398652acf3b5847cb7ad54e",
    "team/ruthless-vc": "9e30698dadded2d110b2ea2d144193fa60b58c74aa26f85e37bbba577723fbcc",
    "team/sales": "9dc5ffd35e7385b4345570c58e2ec877397f07ad45d71f4e89903782372666cc",
    "team/sales/productivity": "ae46f4ee5c458f1b65f12b0e09693c1dd503091d06b6951739c95e891958d4e3",
    "team/sales/research": "3342e9220dcecad87587b7cb971c5dc148ec9beea398652acf3b5847cb7ad54e",
    "team/security": "9326d69080d63c8032dc1e1640af47172887b4a400b6e1aea31b16ffe95c6eec",
    "team/security/claude-code-sanitize": "bb2eddf2fd1a1453f62079249d2266ab52b1560a5045b756493dcee23446fd87",
    "team/security/owasp-asvs-review": "370bb0824318b885019ff290fc729cdad01e80564b64f00b0333e8200f3f9f51",
    "team/security/software-development": "e7135d4d984280f78040de979858281caab1416293dc84eb7047c44fca3ecd42",
    "team/seo": "0b950d40e1242b56d7b7cf98bc7a4b89ac541da3ae94ad939a46e5ee3721fcdb",
    "team/seo/productivity": "ae46f4ee5c458f1b65f12b0e09693c1dd503091d06b6951739c95e891958d4e3",
    "team/seo/research": "3342e9220dcecad87587b7cb971c5dc148ec9beea398652acf3b5847cb7ad54e",
    "team/social-media": "65c530a0ea609bd0266b4f7d2a0a882f94f4c2653f3284f793bf0187dc9a4691",
    "team/support": "a6b705c4b5f407d9b75fffd93589d0cdb41e9f100a65905da570baf1f3bd4fa3",
    "team/support/productivity": "ae46f4ee5c458f1b65f12b0e09693c1dd503091d06b6951739c95e891958d4e3",
    "team/windows-vps-operation": "66f9f2ffd2eb6517c725131f0e6ed6bf62eb55d65cb8c9f499481f561c70c5ba",
    "team/inspect-team": "6bf1d3addadd2a54dde2532724f524c0d8e9ef95784f6025b85cf2f0f052d28d",
    "team/govern-team-change": "113408bb65a6d02c9832fba127c0e7d1c6ac5be110f85f2086bb2f7869d8dcb6",
    "automation/sources": "3898697a2fb4e772f6b61a93166137b57e30d177c7c324a4ea6ef1054c2b8d76",
    "automation": "fd18a8ad88595f481675bece746259202bced3a4121af9afc174d69bdbafb52c",
    "automation/inbox": "ef81630e98311e3a9da03a571ae697d19cc80ebd7a8f61fcc51f5acc97d0ab63",
    "automation/router": "878a016ecb6a20e3cdf6cba2264a93b1d0babc6764af53f61a6308e21d2f64c8",
    "account": "ee4d5cb1466545bbaa43fddf23836a4a062f1b630a7c6f7a7fcf3a6b7ef37c5f",
    "automation/reports": "afb1a1686676f4700cf5ee64f48ace3e30e87c147a90845da3d9d7017ac7795f",
    "automation/reports/providers": "707e71cc0d5a85d5f8a83dffb4af06b6e0bc23d3a5c04132411837b554777f17",
    "automation/reports/providers/diagnose-provider": "76e37f500a3829969f4dc8c4b4aaa881422ae4d2002a47c939f79fdeb84aecc9",
    "automation/reports/definitions": "9c374afec189e17571bcf90560adb187290b451abe11bc759fe5708f38ddcb49",
    "automation/reports/definitions/record-automation": "24357c3df011d56d32fae02e3ceda3260a13f2b0d66180d87f4ad9fc5a89fd3a",
    "automation/reports/runs": "6fc334d110e244213d9b874b86d4e65f25b20e584b64c35a58b6af5debb0fda2",
    "team/architect/write-adr-from-decision": "f779b7542bfeca1671caa4e5013a149891421a5f05a9972b6ca204eb2685cd9c",
    "team/architect/threat-modeling": "3637b876b5470059a8412515487753646f52581a38acb1b8ae75a0c448bf0e74",
    "team/security/secret-scan": "64eecaafc95a7337131e130c525c0d0ec9d17c9a219c9a6175619435c5dd7fc6",
    "agent": "ab575a63b36d884978a605bb01db243a4100e49bfa377a3c9f7fb3ba34e06a2a",
    "agent/inventory": "c7a4a45115f455ec6482a98ef2c82a9f4aae17144aa055d07ae9e297ff4e13ed",
    "project/save": "2032aff3a8aa39bd9e114485c33406f241ebb4a29328e8d92a0a065d14cae297",
    "project/organize": "ffd43ef539758828b025be5d2d2f22cad6531aafaa8cca486778385627639972",
    "project/merge": "98407a75f0affea0c40117f30f871df2293ad0dd3361e47a6ef2459e67f6678c",
    "project/distill": "3183e0f98994c1285730ca74f8f326d7869a475e2721dd61405e828fc642615d",
    "project/create": "8d9e9fc41b5df61b861193e4e4a252d1b6964188d6a5bc47d721ebb8b4e9bedc",
    "work/plan": "03f3c92ff9ec463d92459bb192647aa814364acd6aac0218d98b90d7bbfd7f79",
    "work/explain": "001531d64a2cd7304c29c86504d47879e8c245fb6c8446020384371d6d186cce",
    "work/tidy": "5b6f17e6d05ff3e6e0629ce26e3e74b02e20a3e998d1642ec6d3be3b8037bc5f",
    "team/consult": "6c6e4f5927503aced97c1d8ef7726be96b25cbddebb6208ff481800186127004",
    "team/capture": "00e32b583d873af7e004b63c015686943c27d60082bfd51b07b91b1438cc19cc",
    "automation/personal-assistant": "212abd294052d474e781ba1f1371fdb6ae358f0747995fbdb006df035408a956",
    "automation/review": "0192446fc5028c1edb87737e0d9d903fbcd831e39f93c23167de232af5c92cbb",
    "project/create-sub": "5b1b7d2c24b8a01ad8595751bf9fe14037ddfc68ec3edf210d660af08c4ab5e2",
    "project/use": "cf8154079b548da1d3e0dd243606bf00ce9ec87f88c7d2b74b083fd7b71e69bf",
    "project/plan": "4143d1165193caf374a90414f0ff591f26fd81d689242e2b976083de6f79936e",
    "project/organize-all": "48000a5c0c4adb5ae426ccdddf2307cd70a50ac9f8cbca78e84b68359db1b1c5",
    "work/take": "7cba3aa7845b75e49d536a6a937ce17d068b34b7576492ab6232afb79b96d7df",
    "work/take-task": "efc35a1ece3a3ea928867e575d2b8113aeae7aa9d73f2480459ecdecede4a596",
    "work/split": "e006970e0453fccf42e85c17016c33cb6b08cc43c16788575d84e75930c7fa34",
    "agent/archive-session": "16c9280c8769220369bd6af6871eabf31df3114d3284f1ef92494e46d2238f6e",
    "agent/resume": "3742cae67ebc64c9aa37ce521e12ac78df6186b1707cafb1b7df07b56f517425",
    "agent/organize-sessions": "0351780b66e3a80fb409e742ed0099f89b6aac6ef6252320b78ac495ebd9dfae",
    "team/hire": "feac3a61bd2885c0a5464b298d184bfb0b70346902af9eeb412e19e5f9fa27bd",
    "team/assign": "450ba3196bb3d73c0633870ee7a8e427ce316a2edcaf8d109cee47c638139797",
    "team/organize": "0dfa49c9601f2458f49d022f367d14a0148181402edb53df785e8fc0819d3d68",
    "team/gaps": "5ac3d1d0433a4984f0410c30ade84d2510923683efcd805d75c849e907ce0f83",
    "work/task-context": "68abbc96e8009d21fe11047f6d60c601d6bb5363119e92a6944ff134449983ac",
    "team/capture-member": "5afa7ca6955c4fb0c812e5c5c6744563652d1b5ce84ac963876db3200513e687",
    "team/discuss": "686e35dd2ec68b7a5025e0d850f89aa9b606f37d4d5c749153b28aaf8a749fd9",
    "project/review-portfolio": "77f4f56c646ffc73355e911d51c0df6a0d6e871395cc85b0309da596de1fb3a0",
}

# Exact surrounding spans distinguish navigation from names in comparisons,
# self-identity, Prompt arguments, document paths, and external Hand methods.
_NAVIGATION = {
    "project": (
        ("`types` child Role", "types", "project/types"),
        ("`resource` child Role", "resource", "project/resource"),
    ),
    "agent": (
        ("call record-session to", "record-session", "agent/record-session"),
        ("or list-session-targets;", "list-session-targets", "agent/list-session-targets"),
        ("call submit-session once", "submit-session", "agent/submit-session"),
        ("use decide-session for", "decide-session", "agent/decide-session"),
        ("use resume-session on", "resume-session", "agent/resume-session"),
        ("call submit-session with", "submit-session", "agent/submit-session"),
    ),
    "work": (
        ("Enter `planning` to", "planning", "work/planning"),
        ("enters task-execution or", "task-execution", "work/task-execution"),
        ("or root-task-execution from", "root-task-execution", "work/root-task-execution"),
    ),
    "work/claim": (
        ("Call next-task with", "next-task", "work/claim/next-task"),
        ("call report-progress at", "report-progress", "work/claim/report-progress"),
        ("with ask-human instead", "ask-human", "work/claim/ask-human"),
        ("Finish with submit-task;", "submit-task", "work/claim/submit-task"),
        ("call release-task.", "release-task", "work/claim/release-task"),
    ),
    "work/planning": (
        ("until commit-plan.", "commit-plan", "work/planning/commit-plan"),
        ("Open plan-work for", "plan-work", "work/planning/plan-work"),
    ),
    "work/planning/plan-work": (
        ("call validate-plan.", "validate-plan", "work/planning/validate-plan"),
        ("call commit-plan until", "commit-plan", "work/planning/commit-plan"),
    ),
    "work/task-execution/task-result": (
        ("Do not call move-task,", "move-task", "work/move-task"),
    ),
    "work/root-task-execution/root-task-result": (
        ("open the task-result child", "task-result", "work/root-task-execution/root-task-result/task-result"),
    ),
    "work/root-task-execution/root-task-result/task-result": (
        ("Do not call move-task,", "move-task", "work/move-task"),
    ),
    "team": (
        ("用 `inspect-team` 与", "inspect-team", "team/inspect-team"),
        ("按 `govern-team-change` 办", "govern-team-change", "team/govern-team-change"),
    ),
    "team/area": (
        ("打开 `manage-area-project`", "manage-area-project", "team/area/manage-area-project"),
        ("`project/review-portfolio` 可以提供", "project/review-portfolio", "project/review-portfolio"),
    ),
    "team/area/manage-area-project": (
        ("调用 `project/types/resolve`", "project/types/resolve", "project/types/resolve"),
        ("可用 `project/review-portfolio`", "project/review-portfolio", "project/review-portfolio"),
        ("交给 `cto`", "cto", "team/cto"),
    ),
    "team/architect": (
        ("用 `write-adr-from-decision` 产 ADR", "write-adr-from-decision", "team/architect/write-adr-from-decision"),
        ("用 `write-design-doc`", "write-design-doc", "team/architect/write-design-doc"),
        ("先让 pm 用", "pm", "team/pm"),
        ("用 `write-prd` 立根", "write-prd", "team/pm/write-prd"),
        ("交给 `dev`", "dev", "team/dev"),
        ("(后端)/ `frontend`", "frontend", "team/frontend"),
        ("交给 `qa`", "qa", "team/qa"),
    ),
    "team/architect/architecture-review-rubric": (
        ("配 `write-adr-from-decision`/", "write-adr-from-decision", "team/architect/write-adr-from-decision"),
        ("→ `write-adr-from-decision` 出 ADR", "write-adr-from-decision", "team/architect/write-adr-from-decision"),
        ("`write-design-doc`/`mcp-builder`", "write-design-doc", "team/architect/write-design-doc"),
        ("`write-design-doc`/`mcp-builder`", "mcp-builder", "team/architect/mcp-builder"),
        ("`mcp-builder`/`diagramming`", "diagramming", "team/architect/diagramming"),
        ("配 `mcp-builder` 审", "mcp-builder", "team/architect/mcp-builder"),
        ("同步 `write-design-doc`", "write-design-doc", "team/architect/write-design-doc"),
    ),
    "team/code-reviewer": (
        ("defer `security`", "security", "team/security"),
        ("交给 `qa`", "qa", "team/qa"),
        ("反馈交回 `dev`", "dev", "team/dev"),
        ("`dev`/`frontend`", "frontend", "team/frontend"),
        ("交 `security`", "security", "team/security"),
    ),
    "team/content-writer": (
        ("渠道分发/排期/社区运营 → social-media", "social-media", "team/social-media"),
        ("营销/品牌策略 → marketing-lead", "marketing-lead", "team/marketing-lead"),
        ("关键词/可发现性结构 → seo", "seo", "team/seo"),
        ("增长机制(漏斗/裂变/实验) → growth", "growth", "team/growth"),
    ),
    "team/data": (
        ("defer 给 **dev**", "dev", "team/dev"),
    ),
    "team/designer": (
        ("defer 给 **frontend**", "frontend", "team/frontend"),
    ),
    "team/dev": (
        ("defer `architect`", "architect", "team/architect"),
        ("交给 `frontend`", "frontend", "team/frontend"),
        ("交给 `qa`", "qa", "team/qa"),
        ("交给 `code-reviewer`", "code-reviewer", "team/code-reviewer"),
        ("部署交 `devops`", "devops", "team/devops"),
        ("停手 defer architect", "architect", "team/architect"),
    ),
    "team/dev-codex": (
        ("block 回 architect", "architect", "team/architect"),
        ("block 建议转 dev", "dev", "team/dev"),
    ),
    "team/devops": (
        ("退回 `dev`", "dev", "team/dev"),
        ("退回 `dev` / `frontend`", "frontend", "team/frontend"),
        ("后端实现交 `dev`", "dev", "team/dev"),
        ("前端实现交 `frontend`", "frontend", "team/frontend"),
        ("质量交 `code-reviewer`", "code-reviewer", "team/code-reviewer"),
        ("功能交 `qa`", "qa", "team/qa"),
    ),
    "team/finance": (
        ("商务方案和报价落地交给 **sales**", "sales", "team/sales"),
        ("付费意愿证据交给 **researcher**", "researcher", "team/researcher"),
    ),
    "team/frontend": (
        ("交给 `dev`", "dev", "team/dev"),
        ("defer `architect`", "architect", "team/architect"),
        ("交给 `qa`", "qa", "team/qa"),
        ("交给 `code-reviewer`", "code-reviewer", "team/code-reviewer"),
        ("接口给 `security`", "security", "team/security"),
        ("部署交 `devops`", "devops", "team/devops"),
    ),
    "team/goal": (
        ("打开 `manage-goal-project`", "manage-goal-project", "team/goal/manage-goal-project"),
    ),
    "team/goal/manage-goal-project": (
        ("调用 `project/types/resolve`", "project/types/resolve", "project/types/resolve"),
        ("交给 `cto`", "cto", "team/cto"),
        ("可用 `project/review-portfolio`", "project/review-portfolio", "project/review-portfolio"),
    ),
    "team/growth": (
        ("内容/文案创作 → content-writer", "content-writer", "team/content-writer"),
        ("渠道运营/平台动作/达人 → social-media", "social-media", "team/social-media"),
        ("搜索/商店可发现性 → seo", "seo", "team/seo"),
        ("营销/品牌策略 → marketing-lead", "marketing-lead", "team/marketing-lead"),
    ),
    "team/marketing-lead": (
        ("统筹/拆活/指挥执行 → cto", "cto", "team/cto"),
        ("文案/内容创作 → content-writer", "content-writer", "team/content-writer"),
        ("社媒平台运营/分发 → social-media", "social-media", "team/social-media"),
        ("搜索/商店可发现性 → seo", "seo", "team/seo"),
        ("增长机制/实验 → growth", "growth", "team/growth"),
    ),
    "team/mongolist": (
        ("委派 dev,", "dev", "team/dev"),
    ),
    "team/pm": (
        ("用 `write-prd` skill", "write-prd", "team/pm/write-prd"),
        ("写完票交给 dev/frontend", "dev", "team/dev"),
        ("写完票交给 dev/frontend", "frontend", "team/frontend"),
        ("defer 给 **architect**", "architect", "team/architect"),
        ("defer 给 **researcher**", "researcher", "team/researcher"),
    ),
    "team/pm/write-prd": (
        ("向外取证 defer researcher", "researcher", "team/researcher"),
    ),
    "team/qa": (
        ("交给 `code-reviewer`", "code-reviewer", "team/code-reviewer"),
        ("block 交回 `dev`", "dev", "team/dev"),
        ("`dev`/`frontend`", "frontend", "team/frontend"),
        ("交给 `security`", "security", "team/security"),
    ),
    "team/researcher": (
        ("内部产品决策交给 **pm**", "pm", "team/pm"),
        ("技术选型决断交给 **architect**", "architect", "team/architect"),
    ),
    "team/sales": (
        ("承诺前先问 finance", "finance", "team/finance"),
        ("营销策略/品牌定位/渠道统筹交给 marketing-lead", "marketing-lead", "team/marketing-lead"),
        ("市场/竞品/客户调研交给 researcher", "researcher", "team/researcher"),
    ),
    "team/security": (
        ("按 `claude-code-sanitize`", "claude-code-sanitize", "team/security/claude-code-sanitize"),
        ("交回 `dev`", "dev", "team/dev"),
        ("(后端)/ `frontend`", "frontend", "team/frontend"),
        ("交给 `code-reviewer`", "code-reviewer", "team/code-reviewer"),
        ("交给 `qa`", "qa", "team/qa"),
    ),
    "team/security/owasp-asvs-review": (
        ("architect 的 mcp-builder/", "mcp-builder", "team/architect/mcp-builder"),
        ("mcp-builder/threat-modeling", "threat-modeling", "team/architect/threat-modeling"),
        ("[[secret-scan]]", "secret-scan", "team/security/secret-scan"),
        ("secret → `secret-scan`", "secret-scan", "team/security/secret-scan"),
    ),
    "team/seo": (
        ("内容/文案创作 → content-writer", "content-writer", "team/content-writer"),
        ("社媒平台运营/分发 → social-media", "social-media", "team/social-media"),
        ("增长实验/转化机制 → growth", "growth", "team/growth"),
        ("营销/品牌策略 → marketing-lead", "marketing-lead", "team/marketing-lead"),
    ),
    "team/social-media": (
        ("手艺见 `creative`", "creative", "team/content-writer/creative"),
        ("文案/内容创作 → content-writer", "content-writer", "team/content-writer"),
        ("增长实验/转化机制 → growth", "growth", "team/growth"),
        ("搜索/商店可发现性 → seo", "seo", "team/seo"),
        ("营销/品牌策略 → marketing-lead", "marketing-lead", "team/marketing-lead"),
    ),
    "team/support": (
        ("产品决策交给 pm", "pm", "team/pm"),
    ),
    "automation/reports": (
        ("Use providers to inspect", "providers", "automation/reports/providers"),
        ("Open definitions for", "definitions", "automation/reports/definitions"),
        ("open runs for", "runs", "automation/reports/runs"),
    ),
    "team/architect/write-adr-from-decision": (
        ("use `team/architect/write-design-doc`", "team/architect/write-design-doc", "team/architect/write-design-doc"),
    ),
    "team/architect/threat-modeling": (
        ("use `team/architect/mcp-builder`", "team/architect/mcp-builder", "team/architect/mcp-builder"),
    ),
}

_REVIEWED_USES = {
    "team/architect/write-adr-from-decision": ("team/architect/write-design-doc",),
    "team/architect/threat-modeling": ("team/architect/mcp-builder",),
    "team/security/secret-scan": (),
    "team/social-media": ("team/content-writer/creative",),
}
_UNRESOLVED: dict[str, tuple[tuple[str, str], ...]] = {}


@dataclass(frozen=True)
class ReviewGap:
    program_ref: str
    literal: str
    reason: str


@dataclass(frozen=True)
class RuntimeReviewInventory:
    """Diagnostic coverage, not a claim that every program is accepted."""

    source_digests: Mapping[str, str]
    reviews: Mapping[str, InstructionReview]
    gaps: tuple[ReviewGap, ...]


class IncompleteRuntimeInstructionReview(ValueError):
    def __init__(self, gaps: tuple[ReviewGap, ...]):
        self.gaps = gaps
        super().__init__("Runtime semantic review unresolved: " + "; ".join(
            gap.program_ref + ": " + gap.literal for gap in gaps
        ))


def review_inventory(
    compiled: CompiledApplication, manifest: SeedManifest,
) -> RuntimeReviewInventory:
    """Inspect all exact pinned programs; withhold templates with semantic gaps."""
    from contexture import Role, Skill
    from contexture.core.graph.model import InstructionTemplate

    from .graph_runtime import InstructionReview

    manifest.validate(compiled, "runtime")
    identities = dict(manifest.node_ids)
    nodes = {
        ref: node for ref, node in compiled.index.walk()
        if isinstance(node, (Role, Skill))
    }
    if set(nodes) != set(_PINS):
        raise ValueError("Runtime program inventory changed; explicit review is required")
    if not set(_NAVIGATION) <= set(nodes) or not set(_UNRESOLVED) <= set(nodes):
        raise ValueError("Runtime review record requires a known program")
    for ref, uses in _REVIEWED_USES.items():
        if ref not in nodes or tuple(nodes[ref].uses) != uses:
            raise ValueError("Reviewed Runtime procedure ownership/uses changed: " + ref)
    reviews: dict[str, InstructionReview] = {}
    digests: dict[str, str] = {}
    gaps: list[ReviewGap] = []
    for ref, node in nodes.items():
        source = node.instructions
        digest = "sha256:" + _PINS[ref]
        if "sha256:" + hashlib.sha256(source.encode("utf-8")).hexdigest() != digest:
            raise ValueError("instruction source changed after review")
        digests[ref] = digest
        for literal, reason in _UNRESOLVED.get(ref, ()):
            if literal not in source:
                raise ValueError("Runtime unresolved review span changed: " + ref)
            gaps.append(ReviewGap(ref, literal, reason))
        spans = []
        for context, literal, target in _NAVIGATION.get(ref, ()):
            if source.count(context) != 1 or context.count(literal) != 1:
                raise ValueError("Reviewed Runtime navigation span changed: " + ref)
            if target not in identities:
                raise ValueError("Reviewed Runtime navigation requires an exact seed target: " + target)
            spans.append((source.index(context) + context.index(literal), literal, identities[target]))
        parts: list[dict[str, str]] = []
        offset = 0
        for position, literal, identity in sorted(spans):
            if position < offset:
                raise ValueError("Reviewed Runtime navigation spans overlap: " + ref)
            if position > offset:
                parts.append({"kind": "Text", "text": source[offset:position]})
            parts.append({"kind": "NodeRef", "target_id": identity})
            offset = position + len(literal)
        if offset < len(source):
            parts.append({"kind": "Text", "text": source[offset:]})
        if ref not in _UNRESOLVED:
            review = InstructionReview(digest, InstructionTemplate.from_json({"parts": parts}))
            review.verify_source(source)
            reviews[identities[ref]] = review
    return RuntimeReviewInventory(
        MappingProxyType(digests), MappingProxyType(reviews), tuple(gaps),
    )


def reviewed_instructions(
    compiled: CompiledApplication, manifest: SeedManifest,
) -> dict[str, InstructionReview]:
    """Explicit full opt-in: unresolved programs never receive Text acceptance."""
    inventory = review_inventory(compiled, manifest)
    if inventory.gaps:
        raise IncompleteRuntimeInstructionReview(inventory.gaps)
    return dict(inventory.reviews)


def reviewed_contracts(
    compiled: CompiledApplication, manifest: SeedManifest, contracts: LoweringContracts,
) -> LoweringContracts:
    """Compose the existing lowering seam, refusing a parallel reviewer authority."""
    from .graph_runtime import LoweringContracts

    if not isinstance(contracts, LoweringContracts):
        raise TypeError("Explicit LoweringContracts required")
    if contracts.instruction_reviews:
        raise ValueError("Runtime requires one explicit instruction review authority")
    return replace(contracts, instruction_reviews=reviewed_instructions(compiled, manifest))
