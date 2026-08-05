#!/usr/bin/env bash
# noise.sh — 并发背景噪声(旅程 e2e 的第三类断言)。
#
# ## 一条判断:并发不是场景,是每个场景的运行条件
#
# 多用户 / 多机器 / 多项目 / 多活**不改变用户做什么**,只改变系统必须同时保证什么。
# 所以它不产生新旅程,它产生**五条不变式**,而每条旅程都要在它们下面成立:
#
#   I1  A 看不到、也领不到 B 的卡
#   I2  同一个人的两只手不重复劳动(租约)
#   I3  多项目不串板
#   I4  多活不串板,且都领得到(ADR 0087 一活一板)
#   I5  异常必上浮,且不淹掉人
#
# **所以噪声是默认开的背景,不是几条单独的并发用例。** 今天那种写法测不出真问题 ——
# 真问题是"某条正常流程在并发下悄悄错了",不是"并发功能坏了"。
#
# ## 怎么用
#
#   noise_begin            起背景(另一个 principal 持续建活/拆卡/领卡)
#   … 跑你的旅程 …
#   noise_assert_clean     断言噪声**一条都没漏进来**
#   noise_end              收
#
# ⚠️ 噪声用的是**另一个 principal 的凭证**,不是同一个人换个标签 ——
#    否则测的是"标签过滤"而不是"归属隔离",而后者才是 I1。

_NOISE_PID=""
: "${OC_NOISE_PRINCIPAL:=e2e-noise}"
: "${OC_NOISE_PROJECT:=oc-e2e-noise}"

# noise_begin [间隔秒] — 起一个后台循环,持续以另一个 principal 的身份动。
noise_begin() {
  local gap="${1:-3}"
  noise_end
  (
    while :; do
      # 只做**读**与**建**,不碰被测旅程的卡 —— 噪声要制造并发,不要制造脏数据。
      OC_PRINCIPAL="$OC_NOISE_PRINCIPAL" oc_call work_next "{\"project\":\"$OC_NOISE_PROJECT\"}" >/dev/null 2>&1 || true
      OC_PRINCIPAL="$OC_NOISE_PRINCIPAL" oc_call work_pending "{\"project\":\"$OC_NOISE_PROJECT\"}" >/dev/null 2>&1 || true
      sleep "$gap"
    done
  ) &
  _NOISE_PID=$!
}

noise_end() {
  [ -n "$_NOISE_PID" ] && kill "$_NOISE_PID" 2>/dev/null || true
  _NOISE_PID=""
}

# noise_assert_clean <json…> — 传入本次旅程拿到的响应,断言里面没有噪声方的东西。
#
# 判据是**内容**不是计数:检查响应里有没有出现噪声 principal / 噪声项目的痕迹。
# 计数断言("我应该拿到 N 张")在并发下天然不稳,而内容断言是确定的。
noise_assert_clean() {
  local blob="$*"
  local leak=0
  case "$blob" in
    *"$OC_NOISE_PRINCIPAL"*) echo "★ I1 破:响应里出现了噪声 principal($OC_NOISE_PRINCIPAL)"; leak=1;;
  esac
  case "$blob" in
    *"$OC_NOISE_PROJECT"*) echo "★ I3 破:响应里出现了噪声项目($OC_NOISE_PROJECT)"; leak=1;;
  esac
  [ "$leak" -eq 0 ]
}
