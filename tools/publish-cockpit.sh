#!/usr/bin/env bash
# publish-cockpit — 把 `cockpit/` 子树发布到公网 `oc-cockpit` 仓(北京机从那里 pull)。
#
# ## 为什么还需要两个仓
#
# 分仓的承重理由**不是** GitHub 的 public/private 标记,是**投递介质**:
# `tools/oc-cockpit-release.beijing-root.sh:66` 在北京公网机上跑 `git pull --ff-only`。
# 把 one-creator clone 到那台机 = 把 `goal/ project/ team/ context/ notebook/ infra/`
# 与全部 ADR 放进一台公网机的磁盘。合仓不改变这一条:**人只写 one-creator,
# 机器把 `cockpit/` 子树投影出去。**
#
# ## 为什么是 subtree split 而不是拷贝
#
# `git subtree split --prefix=cockpit` 复用 `subtree add` 记在 merge commit 里的
# `git-subtree-split` 映射,对已投影过的提交**复现原 SHA**。实测(2026-08-03 合仓当时):
# split 输出 == 当时的 oc-cockpit master `62011f9`,一字不差。
# 这条性质是整个方案的地基 —— 它意味着:
#   · 输出是原历史的 fast-forward,**不需要强推**;
#   · 北京机的 `git pull --ff-only` 照旧工作,那个 root-owned 脚本一个字节不用改。
# 一旦这条不成立(见 A-FF),必须停下来查,而不是加 `--force` 绕过去。
#
# ## 泄漏防护:构造式白名单,不是黑名单扫描
#
# subtree split 的产出树**在构造上**只可能含 `cockpit/` 下的内容 —— 这是白名单。
# 底下那段 grep 是**纵深**,不是主防线:黑名单漏一条模式就 fail-open(内容照发),
# 白名单漏一条就 fail-closed(发不出去)。方向必须是后者。
#
# 用法:
#   tools/publish-cockpit.sh --dry-run    # 只算、只验、不推(首次务必先跑这个)
#   tools/publish-cockpit.sh
set -euo pipefail

PREFIX="cockpit"
REMOTE_URL="${OC_COCKPIT_REMOTE:-git@github-personal:CarterShi01/oc-cockpit.git}"
REMOTE_NAME="cockpit-origin"
BRANCH="master"
DRY_RUN=0
[ "${1:-}" = "--dry-run" ] && DRY_RUN=1

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
log() { printf '\n== %s ==\n' "$*"; }

cd "$(git rev-parse --show-toplevel)"

# ── 前置 ────────────────────────────────────────────────────────────────────
[ -d "$PREFIX" ] || die "missing $PREFIX/ — 这个脚本只在合仓后的仓里有意义"
[ -z "$(git status --porcelain -- "$PREFIX")" ] \
  || die "$PREFIX/ 有未提交改动 —— 发布必须来自已提交的状态,否则发出去的东西在本仓无迹可查"

git remote get-url "$REMOTE_NAME" >/dev/null 2>&1 || git remote add "$REMOTE_NAME" "$REMOTE_URL"
log "fetch $REMOTE_NAME"
git fetch -q "$REMOTE_NAME" "$BRANCH"
REMOTE_HEAD="$(git rev-parse "$REMOTE_NAME/$BRANCH")"

# ── split ───────────────────────────────────────────────────────────────────
log "split $PREFIX/"
SPLIT="$(git subtree split --prefix="$PREFIX")"
[ -n "$SPLIT" ] || die "subtree split 没有产出 —— 检查 $PREFIX/ 是否经 subtree add 引入"
printf 'split   = %s\n' "$SPLIT"
printf 'remote  = %s\n' "$REMOTE_HEAD"

# ── A-FF · 必须是 fast-forward ──────────────────────────────────────────────
#
# 两件事都由这一条兜住:
#   ① split 复现原 SHA 的性质失效(历史被重写)→ 强推会让北京机的 --ff-only 直接失败;
#   ② 有人**直接往 oc-cockpit 提交**(合仓前核心机热修过两次)→ 那条提交不在本仓血统里,
#      强推会把它**无声抹掉**。这里改成大声拒绝,并告诉人该怎么捞回来。
if [ "$SPLIT" = "$REMOTE_HEAD" ]; then
  log "already up to date — 远端已是本子树的精确投影,无需发布"
  exit 0
fi
if ! git merge-base --is-ancestor "$REMOTE_HEAD" "$SPLIT"; then
  printf '\n远端有不在本仓子树血统里的提交:\n' >&2
  git log --oneline "$SPLIT..$REMOTE_HEAD" >&2 || true
  die "非 fast-forward。**不要加 --force** —— 先把上面那些提交搬进本仓的 $PREFIX/
     (git cherry-pick 或手工搬运),再重新发布。强推会让它们消失且无人知晓。"
fi

# ── A6 · 发布树 == HEAD:cockpit 的精确子树 ─────────────────────────────────
log "A6 · 发布树必须与 HEAD:$PREFIX 逐路径相等"
diff <(git ls-tree -r --name-only "$SPLIT" | sort) \
     <(git ls-tree -r --name-only "HEAD:$PREFIX" | sort) \
  || die "发布树与 HEAD:$PREFIX 不一致 —— 构造式白名单被破坏,停止"
printf '✓ %s 个文件,与 HEAD:%s 完全一致\n' "$(git ls-tree -r --name-only "$SPLIT" | wc -l)" "$PREFIX"

# ── A1 · 语义包必须与 brain 的源同鲜 ───────────────────────────────────────
log "A1 · 语义运输副本与源同步"
python3 brain-mcp/projection/semantic/compiler/build.py --check \
  || die "语义包漂了 —— 先跑 build.py 重生成并提交,再发布。
     发一份陈目录出去 = 座舱会用过时的说法向人和 bot 介绍这个系统。"

# ── 纵深扫描(不是主防线)──────────────────────────────────────────────────
log "纵深扫描(白名单之外的兜底)"
LEAK=0
scan() {
  local pattern="$1" label="$2" hits
  hits="$(git grep -nIE "$pattern" "$SPLIT" -- . 2>/dev/null | head -5 || true)"
  if [ -n "$hits" ]; then
    printf '⚠ %s:\n%s\n' "$label" "$hits" >&2
    LEAK=1
  fi
}
scan '/home/[a-z]' '宿主家目录路径'
scan '/root/' 'root 家目录路径'
scan '(^|[^0-9])100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.[0-9]+\.[0-9]+' 'tailnet IP'
scan 'OC_[A-Z_]*(SECRET|KEY|TOKEN|PASSWORD)[A-Z_]*[[:space:]]*=[[:space:]]*[^$"'"'"'[:space:]]' '疑似明文凭据'
[ "$LEAK" = "0" ] || die "纵深扫描命中 —— 逐条确认后再发布(若确为误报,收窄该条模式而不是删掉它)"
printf '✓ 无命中\n'

# ── push ────────────────────────────────────────────────────────────────────
if [ "$DRY_RUN" = "1" ]; then
  log "dry-run — 到此为止,不推送"
  printf '将要推送:%s -> %s/%s\n' "$SPLIT" "$REMOTE_NAME" "$BRANCH"
  printf '新增提交:\n'
  git log --oneline "$REMOTE_HEAD..$SPLIT"
  exit 0
fi

log "push $SPLIT -> $REMOTE_NAME/$BRANCH"
git push "$REMOTE_NAME" "$SPLIT:refs/heads/$BRANCH"
printf '\n✓ 已发布。北京机跑 `oc-cockpit-release` 即可(它的 git pull --ff-only 照旧成立)。\n'
