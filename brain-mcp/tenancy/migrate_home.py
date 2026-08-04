"""brain-mcp · tenancy/migrate_home — 单家 → 多家的一次性迁移(实施计划 W6)。

    hermes-home/{memories,projects,cockpit,cron,claude-code,...}
      ↓
    hermes-home/users/<owner>/{memories,projects,cockpit,cron,claude-code,...}

## 纪律(与 backfill 同款)

- **默认 dry-run**,`--apply` 才动;
- **搬,不拷** —— 拷会留下两份会漂移的真相;
- **不动**平台层(`_platform/`)、不动 `users/` 本身、不动 `.git`;
- 幂等:搬完再跑 dry-run 应为空。

## ⚠️ 这一步要停服务

搬的是**正在被进程持有的目录**(kanban.db 尤其)。热搬 = 句柄指向旧 inode,
写入静默落到一个没人读的地方 —— 那是最难查的一类故障。
脚本会检查一个哨兵,拒绝在检测到活跃 kanban.db 时动手。

## 不搬的东西,以及为什么

`kanban.db` **不在默认清单里**。它是 Hermes 的运行库、被 dispatcher/bridge 长期持有,
拆它需要停 Hermes 且要同时改 compose 的 `HERMES_HOME` 挂载 —— 那是一次部署改造,
不是一次文件移动。`--include-db` 显式开,并自己保证服务已停。
"""
import argparse
import os
import shutil
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
_BRAIN = os.path.dirname(_HERE)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)

import home as HOME  # noqa: E402
import users_store  # noqa: E402

# 会被搬进用户家的条目。**白名单** —— 黑名单会在上游新增目录时静默漏搬。
MOVABLE = ("memories", "projects", "cockpit", "cron", "claude-code",
           "sessions", "logs", "audit", "reflux")

# 绝不动的东西。
FROZEN = ("_platform", HOME.USERS_DIR, ".git", ".gitignore", "profiles",
          "config.yaml", "SOUL.md", ".env", "plugins", "skills")

DB_FILES = ("kanban.db", "kanban.db-wal", "kanban.db-shm")


def plan(owner):
    base = HOME.base_home()
    target = HOME.home_for(owner)
    rows = []
    if not os.path.isdir(base):
        return base, target, rows
    for name in sorted(os.listdir(base)):
        if name in FROZEN or name in DB_FILES:
            continue
        if name not in MOVABLE:
            continue
        source = os.path.join(base, name)
        if not os.path.exists(source):
            continue
        rows.append((name, source, os.path.join(target, name)))
    return base, target, rows


def _occupied(dest):
    """目标"已被占"= 存在**且非空**。

    ★ 空目录不算占用 —— 否则任何一处预建骨架的代码都会让迁移变成
      「一件都没搬,却报完成」。2026-08-04 实测踩过:`ensure_home` 曾预建
      `memories/` 等子目录,于是每一项都命中"目标已存在"而被跳过。
      不报错的静默无操作是最坏的一类失败。
    """
    if not os.path.exists(dest):
        return False
    if os.path.isdir(dest):
        return bool(os.listdir(dest))
    return True


def _db_busy(base):
    """粗判 kanban.db 是否在用:存在 -wal/-shm 通常意味着有活跃连接。"""
    return any(os.path.exists(os.path.join(base, f)) for f in DB_FILES[1:])


def main(argv=None):
    ap = argparse.ArgumentParser(description="单家 → 多家迁移(默认 dry-run)")
    ap.add_argument("--owner", required=True, help="存量数据归给谁")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--include-db", action="store_true",
                    help="连 kanban.db 一起搬(必须先停 Hermes;见模块 docstring)")
    args = ap.parse_args(argv)

    if not users_store.USER_ID.match(args.owner):
        print("✗ owner 形状非法")
        return 1
    if args.owner not in set(users_store.active_ids()):
        print("✗ %s 不是用户表里的 active 用户。先 bootstrap。" % args.owner)
        return 1
    if not HOME.enabled():
        print("✗ 多家模式没开(OC_MULTI_HOME=1)。先开再迁,否则迁完代码仍读旧路径 —— "
              "那会表现为『数据全没了』。")
        return 1

    base, target, rows = plan(args.owner)
    print("基础 home : %s" % base)
    print("目标用户家: %s" % target)

    if not rows:
        print("· 没有需要搬的条目(可能已经迁过 —— 幂等)。")
    for name, source, dest in rows:
        exists = " ⚠ 目标已存在且非空,跳过" if _occupied(dest) else ""
        print("    %-14s %s → %s%s" % (name, source, dest, exists))

    if args.include_db:
        if _db_busy(base):
            print("\n✗ 检测到 kanban.db 的 -wal/-shm —— 数据库**正在被使用**。")
            print("  热搬会让已打开的句柄指向旧 inode,写入静默落到没人读的地方。")
            print("  先停 Hermes(docker compose stop hermes-agent)再来。")
            return 1
        for f in DB_FILES:
            if os.path.exists(os.path.join(base, f)):
                print("    %-14s %s → %s" % (f, os.path.join(base, f), os.path.join(target, f)))

    if not args.apply:
        print("\n以上是 **dry-run**。确认无误后加 --apply。")
        return 0

    HOME.ensure_home(args.owner)
    moved = 0
    for _name, source, dest in rows:
        if _occupied(dest):
            continue
        if os.path.isdir(dest):
            os.rmdir(dest)          # 空壳,让 move 能整体落位
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.move(source, dest)
        moved += 1
    if args.include_db:
        for f in DB_FILES:
            s = os.path.join(base, f)
            if os.path.exists(s) and not _occupied(os.path.join(target, f)):
                shutil.move(s, os.path.join(target, f))
                moved += 1

    print("\n✓ 迁移完成 %d 项。" % moved)
    print("  下一步:① 再跑一次不带 --apply 应为空(幂等自检);"
          "② 若搬了 db,记得把 compose 的 HERMES_HOME 指到用户家再起服务。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
