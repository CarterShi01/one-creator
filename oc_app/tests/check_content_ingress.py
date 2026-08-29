#!/usr/bin/env python3
"""Selftest for inbound routing and the capability mesh, with an inline policy so
no yaml file is needed."""
import sys
from pathlib import Path

from oc_app.modules.content_ingress.domain import routing as R
from oc_app.modules.content_ingress.adapters import material_extractor as M

_results = []


def check(name, ok, detail=""):
    _results.append(bool(ok))
    print(("✅" if ok else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


POLICY = {
    "access_control": {"mode": "whitelist", "list": ["feishu:grpA", "feishu:grpB/ouFounder"]},
    "trust_tiers": [
        {"match": {"sender": "ouFounder"}, "trust": "founder"},
        {"match": {"chat_id": "grpA"}, "trust": "trusted"},
        {"match": {}, "trust": "untrusted"},
    ],
    "routes": [
        {"match": {"has_image": True}, "plan_mode": "fixed", "workflow": "oc-content-intel", "risk": "low"},
        {"match": {"contains_any": ["douyin.com", "mp.weixin.qq.com"]}, "plan_mode": "fixed",
         "workflow": "oc-content-intel", "risk": "low"},
        {"match": {}, "plan_mode": "dynamic", "risk": "medium"},
    ],
    "bundles": {"founder": "cockpit", "trusted": "researcher", "untrusted": "researcher"},
    "gate": {
        "founder": {"low": "auto", "medium": "auto", "high": "hitl"},
        "trusted": {"low": "auto", "medium": "hitl", "high": "hitl"},
        "untrusted": {"low": "hitl", "medium": "hitl", "high": "hitl"},
    },
    "rule_of_two": {"enforce": True, "untrusted_tiers": ["untrusted", "semi"]},
}


def rt(item):
    return R.route(item, policy=POLICY)


def main():
    repo = Path(__file__).resolve().parents[2]
    check("第三方抽取工具归 Content Ingress provider",
          M.DEFAULT_SKILLS_DIR == repo / "oc_app/modules/content_ingress/providers/chubbyskills/upstream"
          and M.DEFAULT_SKILLS_DIR.is_dir())

    # 1. Access control: grpA passes, unknown groups are discarded
    check("白名单群 grpA → process", rt({"chat_id": "grpA", "text": "hi there"})["action"] == "process")
    d = rt({"chat_id": "unknownGrp", "text": "hi there"})
    check("未知群 → discard", d["action"] == "discard", d.get("reason", ""))
    check("grpB 仅 ouFounder 放行(grpB 其他人丢弃)",
          rt({"chat_id": "grpB", "sender": "ouFounder", "text": "x" * 9})["action"] == "process"
          and rt({"chat_id": "grpB", "sender": "ouOther", "text": "x" * 9})["action"] == "discard")

    # 2. Trust tiers
    check("sender=ouFounder → founder", rt({"chat_id": "grpA", "sender": "ouFounder", "text": "hi"})["trust"] == "founder")
    check("grpA 普通人 → trusted", rt({"chat_id": "grpA", "sender": "x", "text": "hi"})["trust"] == "trusted")

    # 3. Content routing
    r_img = rt({"chat_id": "grpA", "image_files": ["a.png"]})
    check("有截图 → fixed oc-content-intel", r_img["plan_mode"] == "fixed" and r_img["workflow"] == "oc-content-intel")
    r_link = rt({"chat_id": "grpA", "text": "看 https://v.douyin.com/x", "links": ["https://v.douyin.com/x"]})
    check("抖音链接 → fixed", r_link["plan_mode"] == "fixed")
    r_open = rt({"chat_id": "grpA", "sender": "ouFounder", "text": "帮我调研下竞品的定价策略"})
    check("开放式消息 → dynamic 现场规划", r_open["plan_mode"] == "dynamic")

    # 4. Capability bundle follows the trust tier
    check("founder → cockpit bundle", rt({"chat_id": "grpB", "sender": "ouFounder", "text": "x" * 9})["bundle"] == "cockpit")
    check("trusted → researcher bundle", rt({"chat_id": "grpA", "text": "hi"})["bundle"] == "researcher")

    # 5. Gates: founder/low and founder/medium are auto; trusted/medium is hitl
    check("founder + 截图(low) → auto",
          rt({"chat_id": "grpB", "sender": "ouFounder", "image_files": ["a.png"]})["gate"] == "auto")
    check("founder + 开放式(medium) → auto",
          rt({"chat_id": "grpB", "sender": "ouFounder", "text": "调研竞品定价"})["gate"] == "auto")
    check("trusted + 开放式(medium) → hitl",
          rt({"chat_id": "grpA", "text": "调研竞品定价帮我看看"})["gate"] == "hitl")

    # 6. An untrusted source is human-gated even at low risk. It must pass the
    #    access gate first, so a denylist sets up untrusted-but-allowed.
    pol2 = dict(POLICY); pol2["access_control"] = {"mode": "blacklist", "list": []}
    r_unt = R.route({"chat_id": "randomGrp", "image_files": ["a.png"]}, policy=pol2)
    check("untrusted + low → hitl(Rule-of-Two:不可信不自治)", r_unt["trust"] == "untrusted" and r_unt["gate"] == "hitl")

    ok, n = sum(_results), len(_results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ router:访问控制 · 信任分级 · 内容路由(固定/现场)· 能力包 · 门 · Rule-of-Two —— sound。")


if __name__ == "__main__":
    main()
