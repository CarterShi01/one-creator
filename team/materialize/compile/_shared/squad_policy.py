#!/usr/bin/env python3
"""squad_policy.py — squad 运行期门的【hand-neutral 策略内核】(ADR 0050:enable 两阶段统一)。

★系统最核心价值之一★:把「该不该放行一个资源」的策略,从任何具体手(claude-code / codex /
   hermes / 未来某个 L2 通用平台)里彻底剥离。本模块**零 I/O、零平台依赖、纯函数** —— 每个手的
   gate adapter 只负责三件事:
     ① 把本平台的"拦截事件"翻译成平台中立的 ResourceRef;
     ② 喂入本项目 squad(已开集)+ OC 管辖清单(哪些资源归 OC 治理);
     ③ 把返回的 Verdict 翻译回本平台的"裁决"格式(CC=permissionDecision JSON,Codex/L2=各自机制)。
   策略本身永远只有这一份 —— 加一只手 = 写一个薄 adapter,绝不重写本内核。

两阶段模型(enable 统一,见 ADR 0050 / docs/design/resource-model.md):
  · 阶段一(物化/全量,读 **roster**)= install/onboarding 期把资源全局物化到各手原生位
    (profile→agents、skill→skills、mcp→注册端点、cc-plugin→plugin 装)。projector/install-team 干。
  · 阶段二(本内核,读 **squad**)     = 运行期按本项目 squad 收窄;`/team enable` 只写 squad、
    门 live 读 squad → 即时生效、零重启。
  → 两个不同的源回答两个不同的问题(roster=宇宙里有啥 / squad=这项目这只手开了谁),不矛盾。

资源 kind(对齐 brain-mcp squad_api.KINDS,单一真相):
  profile / skill / mcp = 运行期可门控(GATEABLE_KINDS)。
  cc-plugin             = **不在运行期门控**:plugin 带进来的 skill/command/agent 由 skill/profile 门
                          自然收窄,plugin 本身的 enable 仅作 squad 记账(见 ADR 0050 §取舍)。
"""
from __future__ import annotations

# kind → squad.yaml / 本地缓存里的复数键(镜像 brain-mcp squad_api.KINDS;改一处两处对齐)。
KIND_TO_KEY = {"profile": "profiles", "skill": "skills", "mcp": "mcp", "cc-plugin": "plugins"}

# 运行期可门控的 kind(阶段二)。cc-plugin 故意不在内(见模块 docstring)。
GATEABLE_KINDS = ("profile", "skill", "mcp")

# 每 kind 的默认强度 —— 本项目该 kind「一个都没开」(squad 空)时怎么办:
#   profile / mcp = 严(空=DENY,选 B):founder 显式 spawn / 开,空 = 就当没 team。
#                   (mcp 是 founder 明确要的 opt-in:浏览器/远程控制类不该到处可用。)
#   skill         = 宽(空=passthrough):skill 多为「角色自带、被 subagent 隐式使用」且未全局物化,
#                   采纳前一律不拦以免误伤;本项目一旦开过任一 skill(squad 该 kind 非空)→ 自动转 DENY-by-default。
# 这是策略原语(属内核),不是临时开关:表达「采纳前宽、采纳后严」的差异化默认。
DENY_WHEN_KIND_EMPTY = {"profile": True, "mcp": True, "skill": False}

ALLOW = "allow"
DENY = "deny"


class ResourceRef:
    """一次"拦截事件"指向的资源引用(平台中立)。

    kind ∈ KIND_TO_KEY;name = 资源名(角色名 / skill 名 / mcp server 名)。
    由各手 adapter 从本平台的工具调用/事件翻译而来(如 CC 的 mcp__<server>__<tool> → kind=mcp,name=server)。
    """

    __slots__ = ("kind", "name")

    def __init__(self, kind: str, name: str):
        self.kind = kind
        self.name = name or ""

    def __repr__(self):
        return f"ResourceRef({self.kind!r}, {self.name!r})"

    def __eq__(self, other):
        return isinstance(other, ResourceRef) and (self.kind, self.name) == (other.kind, other.name)


class Verdict:
    """策略裁决:decision ∈ {ALLOW, DENY} + 人类可读 reason(供 adapter 翻译成本平台格式)。"""

    __slots__ = ("decision", "reason")

    def __init__(self, decision: str, reason: str = ""):
        self.decision = decision
        self.reason = reason

    @property
    def allowed(self) -> bool:
        return self.decision == ALLOW

    def __repr__(self):
        return f"Verdict({self.decision!r}, {self.reason!r})"


def enabled_names(squad_enabled, kind) -> set:
    """从 squad enabled dict 取某 kind 的已开集合(容错:缺键/None = 空集)。"""
    return set((squad_enabled or {}).get(KIND_TO_KEY.get(kind, kind)) or [])


def decide(ref, squad_enabled, managed) -> Verdict:
    """★策略内核★ —— 给定资源引用 + 本项目 squad + OC 管辖清单,裁决放行/拦截。

    ref           : ResourceRef(kind, name)。None / 无 name → 视为不可判,放行。
    squad_enabled : 本项目已开集 {profiles/skills/mcp/plugins: [...]}(脑权威;手读本地缓存)。
    managed       : OC 管辖清单 {kind: set(names)} —— 哪些资源是 OC 物化/治理的;**只 police 这些**。

    放行优先级(核心不变式:只拦「OC 管辖、可门控、但本项目没开」的资源,绝不误伤非 OC 工具):
      1. kind 不可门控(cc-plugin / 未知)/ ref 空                 → ALLOW(passthrough)
      2. name 不在 managed[kind](非 OC 资源,如 brain-mcp / 内置 skill / 通用 agent) → ALLOW
      3. name 在本项目 squad                                       → ALLOW(已 enable)
      4. 该 kind 本项目一个都没开(squad 空)且该 kind 默认宽(skill) → ALLOW(采纳前不拦,见 DENY_WHEN_KIND_EMPTY)
      5. 其余(OC 管辖、可门控、本项目未开)                        → DENY(就当没 team)
    """
    if ref is None or not ref.name or ref.kind not in GATEABLE_KINDS:
        return Verdict(ALLOW, "non-gateable")
    managed_set = set((managed or {}).get(ref.kind) or [])
    if ref.name not in managed_set:
        return Verdict(ALLOW, f"{ref.kind} '{ref.name}' 非 OC 管辖 → 放行(不干涉非 OC 资源)")
    enabled = enabled_names(squad_enabled, ref.kind)
    if ref.name in enabled:
        return Verdict(ALLOW, f"{ref.kind} '{ref.name}' 已在本项目 squad → 放行")
    if not enabled and not DENY_WHEN_KIND_EMPTY.get(ref.kind, True):
        return Verdict(ALLOW, f"{ref.kind} 本项目未采纳(squad 空)→ 放行(采纳任一后转严)")
    return Verdict(
        DENY,
        f"{ref.kind} '{ref.name}' 不在本项目 squad(用什么开什么)。"
        f"先 /team enable --kind {ref.kind} {ref.name}(即时生效,无需重启)再用;就当没 team 时一律不放行。",
    )
