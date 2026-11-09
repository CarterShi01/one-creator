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
    "project": "092d0f25a0d438dcc69f68b5891cb8740c4e40988a165e93f5f87e3ad4867af4",
    "project/types": "22a69d3d6d2788f69ec26b22e6035428e5fe1abce61f27e963f5b3d1549d28aa",
    "project/resource": "a17fe1f7becd8398230aa592754c21c6c09a60c2606e348c60d0eb2d29cbefdf",
    "project-intent": "ff72b23a660f3e86062c1ac01d7a168081908605f5124f7e350806f20de2d316",
    "reconciliation": "a5b32285ac4b526338e7ad96f090e1a8c3d6f79c1415f55f28af9001aea02852",
    "work": "34d270e57d9a678480b8d70a4a9596b29ac99261acba197063751e95e0b64f87",
    "work/planning": "90d6ab3a513250c7870be296fe6843c9cb930be9213a1120b8ef59b9791a51db",
    "work/planning/plan-work": "6deff9eb113b116eb7a48db60bf21a91e7e19fe861146278a57b23242a1e9b5b",
    "work/planning/frame-outcome": "00193d147e12eb8785173c6a8c6a4706ab1aef5b011de8fc30c563fa9dcda486",
    "work/planning/compose-team": "ac05b1b38e332d70a1cc9e129167332b7f981787428cf73ad4b775c5de58e88b",
    "work/planning/design-task-dag": "9083d921cf413df99d4d3a17151c2e7be211623d692b588f00217873bc897da1",
    "work/planning/critique-plan": "37baf6a80e4c5a488046d00acc3cc61af83069c94bcc1109162dc23b4406fed4",
    "work/task-execution": "a74c0f65cf52060e978d2581807d28168b11bd6603817f0bd3e866729e73b075",
    "work/task-execution/task-result": "8d55d140d462358cf81403784c8ef8235b34831b3129993e58ffcc31d12fcea9",
    "work/root-task-execution": "bd429c6b5bd6de5c1d2de808eac309a8a128b17bdfe92e773ccedd5b7ac68ac5",
    "work/root-task-execution/root-task-result": "05700f47c983ffad98ca1c4eb4e61f178c76210c79f7399b7a73291a5c1acaf0",
    "work/root-task-execution/root-task-result/task-result": "8d55d140d462358cf81403784c8ef8235b34831b3129993e58ffcc31d12fcea9",
    "work/root-task-execution/root-task-result/project-knowledge": "1161f6480d444d1b18f8e24edff1ea42b681b2ba43e7337b2a55340b4c1e6e1b",
    "hands": "9f64ab3a71551ec45c26bd8e603c309ec98b59f7f7bf41c912ce2eedaa938c52",
    "hands/execution-control": "3fcc512166a5ad25ff6c0c3425039d94d2ed42e1149058447a156badd1f8c44e",
    "infrastructure": "0628066dc8c0ad4135e2b5e3dea789a40f23255ea552b361cd80f04188b7f2ed",
    "infrastructure/machines": "1787f221bc75e552d14bcb647e1f80c05d50dfa7b427231d8e3982be9f3af8e6",
    "team": "e608ce7208fa30290a644188a537237283ab93f9a3d49c043d96ba52a1b9ec35",
    "team/area": "1660a8a3e68c911a962737a6d820cad250da6a395810b929ad851e7ce6c39bc3",
    "team/area/manage-area-project": "ff84d5ae9574ce085b3dd8f74c4188bb747d71f8826414fa10c0d5431d0a3e56",
    "team/automation-operator": "7d8fc6df475b06b88d1e1933417eee09557f654e20c625ace4598f7aae3a55de",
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
    "team/claude-vscode-operator": "e13feca417467d3276ab3fbe84c2dadfab41b7f0c2be76de6d8b96565cd50805",
    "team/content-writer": "87fb956c9441b09de8c6305e8cffba93b63126dd0e345b9135955a7bb5c52500",
    "team/content-writer/creative": "795d5d32e46b0f84e53a742792d1cd1e949121c9dca7d70a5bbacf0b13a788b7",
    "team/copilot-operator": "f4a3c0ce6fa5cc19605d6a0fbe08588cdb1b7a928e4af1867658c7cc6c53cf01",
    "team/copilot-vscode-operator": "53a8f55bc6926b74e3af446322baaae5d2ee5cd53f0caf2c12e52024095fab8e",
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
    "team/goal/manage-goal-project": "7e927a4f08930295ab402cac1d6d07b21f6232474f8de6220e141ab5ce457d85",
    "team/growth": "151c739a951844a659eb54774e31b252f5685b61b2fda3e3b90694d83f7e0b2c",
    "team/growth/productivity": "ae46f4ee5c458f1b65f12b0e09693c1dd503091d06b6951739c95e891958d4e3",
    "team/growth/research": "3342e9220dcecad87587b7cb971c5dc148ec9beea398652acf3b5847cb7ad54e",
    "team/HumanAgentCoIntent": "65f7c944fb25d636424a5625ee62ed6b1ebe71c129dbf12183e23fae1a11384a",
    "team/marketing-lead": "70b801d08d8af51c26be25f4b350a5150f710f10ab850df1f69626a44df358c8",
    "team/marketing-lead/productivity": "ae46f4ee5c458f1b65f12b0e09693c1dd503091d06b6951739c95e891958d4e3",
    "team/marketing-lead/research": "3342e9220dcecad87587b7cb971c5dc148ec9beea398652acf3b5847cb7ad54e",
    "team/mcp-canary": "4c9221bbc3ab50d941eed6f9b0055ea4597115d7b48b65bff5e30b9952465560",
    "team/mongolist": "1af08c2abd9c14c7a76bfd7f58873d58d41983cd3cd480c13bd435ff54e1ca7f",
    "team/oc-revolution": "1800686a0caac5a9fd7fae01f56fd92322dd816d4c08683b8c147ff96e63ae20",
    "team/oc-revolution/research": "3342e9220dcecad87587b7cb971c5dc148ec9beea398652acf3b5847cb7ad54e",
    "team/oc-revolution/software-development": "e7135d4d984280f78040de979858281caab1416293dc84eb7047c44fca3ecd42",
    "team/office-docs-codex": "109ce7875432ddfe5ee794d702a76c5be160f1f68d6f501bdf67baf13c8cb435",
    "team/personal-assistant": "87d5aed80b7da0d0ed83f5a66da0dd57337a06878dfa47f36a82c67105e6f5d7",
    "team/pm": "a338eb1d0899758456883cd23ff861ba848e0ece180476c155199de1e475e6f5",
    "team/pm/productivity": "ae46f4ee5c458f1b65f12b0e09693c1dd503091d06b6951739c95e891958d4e3",
    "team/pm/research": "3342e9220dcecad87587b7cb971c5dc148ec9beea398652acf3b5847cb7ad54e",
    "team/pm/write-prd": "d4bf084e975fe68c6334c2a3c769b1f7b6c4805cd5b32a2a1af76960b25d3801",
    "team/project-learner": "499d45f53ab707a27ff04e352104251e2456e7123b43abad53dc638b24db3ab1",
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
    "team/team-consult": "ef73a1a5a17a81b753de49d5b797ed310843418626a8b7a5414451a39f38247c",
    "team/team-discuss": "bdc07e7669229100e27c9396c9b0ad10dcc5549e2c59cbdae637eae69b24584e",
    "team/windows-vps-operation": "53de5e0e2a65002540ddd31b239c30aee712dd6abd40b66d0229f310efb524a8",
    "team/windows-vps-operation/browser": "0ea33c44fd14b81ebb2522365b2cee0f7bbf339e26b0dab1b64a06b45b882249",
    "team/windows-vps-operation/windows-ui": "cafb6f70a91c2681a3c6de38d39eea00422295c4cd52102e7c8524e28fe227a7",
    "team/windows-vps-operation/computer-use": "03f5333b87973994b2b736cbcdc162ec3f4e526f520bb6ffb8d29348a8c685d7",
    "team/ops": "6ba5c3d44b42e4973b70dec06fb6b901a3083d42307ffa24543c9a286fb2f095",
    "team/ops/inspect": "29037eef0f3517f4900ce89830aef2df1da35360bfc9a13f0498be63558f921a",
    "team/ops/inspect/inspect-team": "99db7f1bc42fe1d55694c54f85e049004051c587ce8830aae004b6a654c0d97b",
    "team/ops/discover": "54c26cd72cc092c177edfda80671702225b228ca9f0d338db9bafc39ba7744ae",
    "team/ops/discover/discover-team-opportunities": "f4176fb119a494aa707f563daa5689198e9a222a4381fc512c49143c2eef7ac2",
    "team/ops/develop": "6513223af649ba5e7d811f5427f05661d114af657990e4a07adc1fd5fe99825a",
    "team/ops/develop/develop-team-capability": "80e20c2c1431b13442aa8252240f643095643d2891f6e0624cc10e7eb217bf28",
    "team/ops/govern": "c356286266188c31a60fe884cad3241ae96c4ae51fc114568c7a34987fb1592a",
    "team/ops/govern/govern-team-change": "97c5d39fd1fb1f83161403f9b68462be27cb58057147d06928695c13e59dd8bc",
    "team/ops/operate": "52377214138305ff3d14edf0b1f280dffb0243158018f67acea40ef9450ee86b",
    "team/ops/operate/operate-team-routines": "f975f1898e54c1bbf4efe3494b3c5585b1a56573584cdbc02b501d058a2c7cc8",
    "information": "080075b66bd8c4b698d943eef58e343a1a027b53e47df4ba45cd94da6f673cab",
    "message": "292d2cfca9dff29404e4a77d7cd4f81ac3ca0716314e7d2ce270c9fa57f228fb",
    "notebook": "409fccd9762021c37b67cea77273aa4bc6751df1f71de03380f15641e12357a0",
    "account": "ee4d5cb1466545bbaa43fddf23836a4a062f1b630a7c6f7a7fcf3a6b7ef37c5f",
    "resident": "b6e2e3c127c755356dde75f610c7dfe4a1cd90d0c0e3873a75f4f6ba3cf60082",
    "resident/providers": "707e71cc0d5a85d5f8a83dffb4af06b6e0bc23d3a5c04132411837b554777f17",
    "resident/providers/diagnose-provider": "76e37f500a3829969f4dc8c4b4aaa881422ae4d2002a47c939f79fdeb84aecc9",
    "resident/automations": "a2d7093467e8f02075a102128af14d8857177a6557878c8715e6de2ca87f7022",
    "resident/automations/definitions": "9a89335f08a8ff5315a46bb54022591b4acfc039c133db48a810016b43b3fcea",
    "resident/automations/definitions/author-automation": "613eb3dae61d6b8c43e4440f01dc3ae647c4534dbb716251a0ca6e30b3cfbce3",
    "resident/automations/definitions/change-automation": "e64a1d119bd8121900517cca4721a146b442a9407f94684f3da905c051e9e751",
    "resident/automations/runs": "ef181d488ec6626d9cbfc8f3a9546b07c45e0f54c57fb74fff233fd2856b2401",
    "resident/automations/runs/recover-automation-run": "2b6136815b0550f7b2a2e369202f5819199788f471b79d6d597821414fd62f5b",
    "resident/connections": "fde4bc2afed13547cc93287e0605b2bc7136344072c5a5ea575c09fd9f95910f",
    "resident/connections/diagnose-connection": "3afaf4fd7870c3322796964defc1d43803ba25b439be53fe8eb2c0eaa9b1b10c",
    "schedule": "70f7e2b1ea38a1379e698a087b214be35f0a067ba37e9641b05c29f2b8392055",
    "audit": "8bcfac6bd975f290d829b29c84c0502c3198e5e727b544947b4d64c598981e3f",
    "oc": "2a51de88cfb006459a3b566857b597f9be59d055551704a3e779ef577d2d83a8",
    "oc/do": "88344585c251750831e549e3163e0a5c61585c45ac552067b9e22d88cfab560b",
    "oc/next": "4a6fc26fa3367cbc83ed319a7edb9eede91aa6653b8eec78a4e5c7c2446093ec",
    "oc/ask": "4a77073af9447fa6bc8147c954a75056aee97387e87eaa4ee87196dd67b8eb95",
    "oc/result": "04d9e75adc35ddd0b3918044332c7dd3ae4dcd5f4a46b445f7a59e7e1fb28c46",
    "oc/learn": "452c4e357d8350db69d79ae447608f1f4ab790185cf0c04b54808fac5f802fc6",
    "oc/adopt": "dc2c120c0fd02f7de8dfd1064daa3eecf4436cc2d356a8a9f0030893f078c8ca",
    "oc/oc": "00c6dd113cbcbca42bc266882de9c7d594f88f7584c31b8812718582551495b1",
    "oc/work": "cc7f6db0def1e5d8baf19a28b091ba690a1784862d09769fffab952a4bda5456",
    "oc/project": "d7b3a935688fb7e892c3a247c27ae8616a757ab8f628b9aca7865245582edcc8",
    "oc/team": "5a72fbb174117b216726c64ba004ca212dfd753065138929506fa2203e15dd83",
    "team/architect/write-adr-from-decision": "f779b7542bfeca1671caa4e5013a149891421a5f05a9972b6ca204eb2685cd9c",
    "team/architect/threat-modeling": "3637b876b5470059a8412515487753646f52581a38acb1b8ae75a0c448bf0e74",
    "team/security/secret-scan": "64eecaafc95a7337131e130c525c0d0ec9d17c9a219c9a6175619435c5dd7fc6",
}

# Exact surrounding spans distinguish navigation from names in comparisons,
# self-identity, Prompt arguments, document paths, and external Hand methods.
_NAVIGATION = {
    "project": (
        ("`types` child Role", "types", "project/types"),
        ("`resource` child Role", "resource", "project/resource"),
        ("`oc/project` command", "oc/project", "oc/project"),
    ),
    "reconciliation": (
        ("or list-sources;", "list-sources", "reconciliation/list-sources"),
        ("call request-reconciliation once", "request-reconciliation", "reconciliation/request-reconciliation"),
        ("use decide-reconciliation for", "decide-reconciliation", "reconciliation/decide-reconciliation"),
        ("use resume-reconciliation on", "resume-reconciliation", "reconciliation/resume-reconciliation"),
        ("call request-reconciliation with", "request-reconciliation", "reconciliation/request-reconciliation"),
    ),
    "work": (
        ("Enter `planning` to", "planning", "work/planning"),
        ("enter task-execution or", "task-execution", "work/task-execution"),
        ("or root-task-execution from", "root-task-execution", "work/root-task-execution"),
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
    "hands": (
        ("open the execution-control child", "execution-control", "hands/execution-control"),
    ),
    "hands/execution-control": (
        ("read project-session-options first", "project-session-options", "hands/execution-control/project-session-options"),
        ("use start-project-session.", "start-project-session", "hands/execution-control/start-project-session"),
    ),
    "team": (
        ("沿 ops 的", "ops", "team/ops"),
        ("的 inspect/discover", "inspect", "team/ops/inspect"),
        ("inspect/discover/develop", "discover", "team/ops/discover"),
        ("discover/develop/govern", "develop", "team/ops/develop"),
        ("develop/govern/operate", "govern", "team/ops/govern"),
        ("govern/operate 渐进披露", "operate", "team/ops/operate"),
    ),
    "team/area": (
        ("打开 `manage-area-project`", "manage-area-project", "team/area/manage-area-project"),
        ("`project-learner` 可以提供", "project-learner", "team/project-learner"),
    ),
    "team/area/manage-area-project": (
        ("调用 `project/types/resolve`", "project/types/resolve", "project/types/resolve"),
        ("可请 `project-learner`", "project-learner", "team/project-learner"),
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
        ("可请 `project-learner`", "project-learner", "team/project-learner"),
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
    "team/personal-assistant": (
        ("那是 [[cto]] 的活", "cto", "team/cto"),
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
    "team/project-learner": (
        ("拆卡与派活 → `cto`", "cto", "team/cto"),
        ("项目内部技术质量 → `architect`", "architect", "team/architect"),
        ("项目内部技术质量 → `architect` / `code-reviewer`", "code-reviewer", "team/code-reviewer"),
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
    "team/team-consult": (
        ("要多角色围坐辩论找 `team-discuss`", "team-discuss", "team/team-discuss"),
    ),
    "team/team-discuss": (
        ("那是 `team-consult` 的活", "team-consult", "team/team-consult"),
    ),
    "team/windows-vps-operation": (
        ("enter `browser` first", "browser", "team/windows-vps-operation/browser"),
        ("enter `windows-ui` first", "windows-ui", "team/windows-vps-operation/windows-ui"),
        ("Enter `computer-use` only", "computer-use", "team/windows-vps-operation/computer-use"),
    ),
    "resident": (
        ("Use providers to inspect", "providers", "resident/providers"),
        ("Use automations for", "automations", "resident/automations"),
        ("Use connections for", "connections", "resident/connections"),
    ),
    "resident/automations": (
        ("Open definitions to", "definitions", "resident/automations/definitions"),
        ("Open runs to", "runs", "resident/automations/runs"),
    ),
    "oc/do": (
        ("`work/planning/plan-work`", "work/planning/plan-work", "work/planning/plan-work"),
        ("`planning/context`", "planning/context", "work/planning/context"),
        ("`planning/validate-plan`", "planning/validate-plan", "work/planning/validate-plan"),
        ("`planning/commit-plan`", "planning/commit-plan", "work/planning/commit-plan"),
        ("逐卡调用 `create-task`", "create-task", "work/create-task"),
    ),
    "oc/learn": (
        ("打开 `reconciliation` Role", "reconciliation", "reconciliation"),
        ("用 `list-sources`", "list-sources", "reconciliation/list-sources"),
        ("调一次 `request-reconciliation`", "request-reconciliation", "reconciliation/request-reconciliation"),
        ("才调用 `decide-reconciliation`", "decide-reconciliation", "reconciliation/decide-reconciliation"),
        ("调\n   `resume-reconciliation`", "resume-reconciliation", "reconciliation/resume-reconciliation"),
    ),
    "oc/adopt": (
        ("打开 `reconciliation` Role", "reconciliation", "reconciliation"),
        ("调用 `request-reconciliation`", "request-reconciliation", "reconciliation/request-reconciliation"),
        ("调用 `decide-reconciliation(approve_exact)`", "decide-reconciliation", "reconciliation/decide-reconciliation"),
        ("调 `resume-reconciliation`", "resume-reconciliation", "reconciliation/resume-reconciliation"),
    ),
    "oc/work": (
        ("查看 `task-attempts`", "task-attempts", "work/task-attempts"),
    ),
    "oc/project": (
        ("调用 `project/types/resolve`", "project/types/resolve", "project/types/resolve"),
        ("新建调用 `project/create-project`", "project/create-project", "project/create-project"),
        ("调用 `project/update-project`", "project/update-project", "project/update-project"),
        ("其方法来自 `team/goal`", "team/goal", "team/goal"),
        ("`team/goal` / `team/area`", "team/area", "team/area"),
        ("调 `project/issue-project-binding`", "project/issue-project-binding", "project/issue-project-binding"),
        ("调 `project/select-project-workspace`", "project/select-project-workspace", "project/select-project-workspace"),
    ),
    "oc/team": (
        ("调用 `team/ops/inspect/list-roster`", "team/ops/inspect/list-roster", "team/ops/inspect/list-roster"),
        ("和 `team/ops/inspect/list-hands`", "team/ops/inspect/list-hands", "team/ops/inspect/list-hands"),
        ("使用 `team/ops/inspect/scope-roster`", "team/ops/inspect/scope-roster", "team/ops/inspect/scope-roster"),
        ("、`list-roster`", "list-roster", "team/ops/inspect/list-roster"),
        ("和 `list-resources`", "list-resources", "team/ops/inspect/list-resources"),
        ("用 `team/ops/govern/get-draft`", "team/ops/govern/get-draft", "team/ops/govern/get-draft"),
        ("调用 `team/ops/govern/decide-draft`", "team/ops/govern/decide-draft", "team/ops/govern/decide-draft"),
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
