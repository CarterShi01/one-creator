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
    "work/claim": "2c0b1384ff41b73d31e3be4820d9136f2f1d9abe2879e8b4ce73d8e3162d1fda",
    "work/planning": "288897ec58390d15275522050bb8fbdb800473804aa08af08218325f44f4a88c",
    "work/planning/plan-work": "267bb41a87d5a901be49b4df4873713b1f6baded4ef2507c36d74f2aaf8b9522",
    "work/planning/frame-outcome": "00193d147e12eb8785173c6a8c6a4706ab1aef5b011de8fc30c563fa9dcda486",
    "work/planning/compose-team": "ac05b1b38e332d70a1cc9e129167332b7f981787428cf73ad4b775c5de58e88b",
    "work/planning/design-task-dag": "9083d921cf413df99d4d3a17151c2e7be211623d692b588f00217873bc897da1",
    "work/planning/critique-plan": "e44655b2ff65cd71dd8f897b7eacff072bff61e81c48d21472a821ed664babd9",
    "work/task-execution": "b387bdbdedec0e2c891c34cd824ad872d0e0192f185c7cd23010fbb67e51dcd5",
    "work/task-execution/task-result": "56577ea1fae3067655d67a5d3cc4b981f958668c37a45fad5b368c0be2844922",
    "work/root-task-execution": "8d444b4046d474a1cb1bf817707d5eacb69ede6cddbef3e98c9079bcb7aba804",
    "work/root-task-execution/root-task-result": "5aaedcafc84bbaf08cd0172bf68ad2ec43ee9cc367554ee60f8cf31f60522cc9",
    "work/root-task-execution/root-task-result/task-result": "56577ea1fae3067655d67a5d3cc4b981f958668c37a45fad5b368c0be2844922",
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
    "automation/router": "d2bb9021f409e3318235e869d8cbfbbeb851fc94cf3f2ca4e48f070abb11c7f6",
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
    "agent": "2deb545f66346859a1abecc0d0d9222e63c21120b9a1b8243f9fa4873a635dac",
    "agent/inventory": "c71b90c4fffd671d40422b6aba18b418867be03ade85e3bbb360ad7db02dd8ef",
    "project/save": "6c3191e0f6ff10e2505ccf8c12047032cd9f3172acc17a1bdf68d236ee3ce290",
    "project/organize": "d17b2b04c79f7ccce42995182d61dde9e71398f6ecb33235771b04ffe21d7ace",
    "project/merge": "8952487df1958390c683394024420acc27f8f1865273bb8a62b57be79b5f26d2",
    "project/distill": "fd1a60f1e9f901e8d28dd02ea6ee1405ba6347750da4917795425695c713208d",
    "project/create": "65bed5b4ab97eb81fbfb124875ac9ad1dba32583db0c8a3abb29492f7a7844e1",
    "work/plan": "912d2565043149880194952bd513c5af7e881737aa5ff3d43a327c668a1656f8",
    "work/explain": "d7846e45f124bc640155d0cd4fb134fad2a328de063638a873ced8ebb753b92d",
    "work/tidy": "84a2d2b53cf4c3be0aaad592b98ad20090064f63e591c281a8319f4c13003629",
    "team/consult": "48b9ab237576721ee540f8c4dd63aa07a3309ffbc07534464528cacafbf615c6",
    "team/capture": "923b675bf89972fcab7cc021d30091d1cd87743e00bd586c063d995ee7c48900",
    "automation/personal-assistant": "bc680fbb244539fa04c44db25483d7eb6159a2682a7ca99466dc68ddf05504f6",
    "automation/review": "3328a4993249df8ae3f7f77b4d8a232cd99fcaa11bddec46544640d01cd35a65",
    "project/create-sub": "f0f75d283494c628353ed21d67ac22dfe971403c43d0acad2e095cd5687d311d",
    "project/use": "ffc0a4efb1db1f3d5e105c264fe5c2642580b89ec1bd51435af694fc0e1af9a4",
    "project/plan": "808ac332878e9fe41828f2f3f8aca1257e2c7f604e372bddc51f29bde3775e4d",
    "project/organize-all": "09402e7a58a2e9cd3e868c793e43cc0e7b77742114d098fce20f4fc1f008c4bb",
    "work/take": "b4b43760abb9ac7e8992faae8a74de68855844299ca95055313c7cfa46553875",
    "work/take-task": "45e98d0290b9292b7edeff214f7e9fa09b886844044418d4547dd86efbd7e4c1",
    "work/split": "0056516a1cd7d062f99854ef63c3d3e64f3c435ddcdd8181333a88497e455c88",
    "agent/archive-session": "288ee8151ba7a14a03ca291940fd8e45ea2841c4107a6f383ae6a43185d7e194",
    "agent/resume": "845b90b0da6f435e63a3b692f4b3fb8ad1a8d109718c4e5e4f7fd2d8e0f2acfc",
    "agent/organize-sessions": "80ab07106e52b7982dad35b2bcb604a6e5ecb7f80005a068c204af471b8539ad",
    "agent/prepare-scanned-session": "00e0980a25db0ba786d96176c6f424832f9307d76fcb7715930155c5bb07dcba",
    "agent/archive-selected-sessions": "eed0c0e9ba029172632a599e93fb1da5f61879f03e4000e2faedf142540f1d7c",
    "agent/overview": "eadbfdbefa7facd817f6a69a0dc467c828a4b2da2a2a1145f11cce6f1615dc3b",
    "agent/review-sessions": "73d877bf86221e767256fd469cddb19e51d95b41468c39e01a70ce9eea1b0432",
    "team/hire": "28eac43d89fc2a67585418bc7e550d4cd209b14485830246560cb83c87b065da",
    "team/assign": "49c16f1420fc4b3c9cb19d792e3e4070b1f937c78d02aa357c7a16dc0e2f17d7",
    "team/organize": "b61daa41acd747b18a74d7b5bc74f8e7169f7d9f5f89a7f431fc1b465e42420f",
    "team/gaps": "121a97a8bd3f94c1c4461bc09a1e16a38388d5a8316f323127ed180ec2995821",
    "work/task-context": "68abbc96e8009d21fe11047f6d60c601d6bb5363119e92a6944ff134449983ac",
    "team/capture-member": "283e5ed24700dbd113704b73619d98e9e7c795dd3e432a0e8517854f95c53349",
    "team/discuss": "88fa90e5a3250d7099931d088a54d84738963ae1eec661ef33d81f59c85d3c56",
    "project/review-portfolio": "beb606111bee3e9a0c076cbcb6b264821186b7a9f41826d4010052c8a41414aa",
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
        ("then call report-session-scan once", "report-session-scan", "agent/report-session-scan"),
        ("call prepare-session-archive for", "prepare-session-archive", "agent/prepare-session-archive"),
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
        ("Finish with submit-task and", "submit-task", "work/claim/submit-task"),
        ("Use release-task only", "release-task", "work/claim/release-task"),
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
