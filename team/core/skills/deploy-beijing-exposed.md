---
name: deploy-beijing-exposed
description: 从 OC 核心机经既有 beijing-idea-factory SSH 路径部署/验证北京 EXPOSED 区 idea-factory
  等服务的流程。
platforms:
- linux
- macos
- windows
metadata:
  oc:
    from: session
---

# Deploy Beijing EXPOSED

Use this when a task asks to deploy or verify a service on the Beijing EXPOSED machine, especially `idea-factory`.

Deployment changes runtime state on a publicly exposed machine, so do a read-only preflight first,
then state the exact commands and impact, and wait for the founder's explicit YES before changing
anything. This is **this skill's own discipline**, not a system-enforced gate — OC's 7 permanent
hard gates were removed on 2026-07-28 and nothing will stop you automatically.

## Guardrails

- Treat Beijing as EXPOSED: do not place core secrets there, do not use agent forwarding, do not add it to the core tailnet, and prefer pull-only GitHub code flow.
- Use the existing SSH alias `beijing-idea-factory`; do not copy raw IPs, full ACLs, credentials, or security topology into git-tracked notes or skills.
- Read the target repo instructions and OC Beijing connectivity runbook before changing runtime state.
- If SSH fails, diagnose the existing bridge and cloud firewall path first. `refused`, banner timeout, and TCP timeout point to different layers; do not churn app code while transport is broken.

## Preflight

Run these as read-only checks:

```bash
ssh -G beijing-idea-factory
ssh -o BatchMode=yes -o ConnectTimeout=8 beijing-idea-factory 'hostname; whoami; pwd'
ssh -o BatchMode=yes -o ConnectTimeout=8 beijing-idea-factory 'cd ~/idea-factory && git status -sb && git log -1 --oneline'
ssh -o BatchMode=yes -o ConnectTimeout=8 beijing-idea-factory 'curl -fsS -o /dev/null -w "%{http_code}\n" http://127.0.0.1:3010/api/me'
```

Check for untracked runtime artifacts such as logs or generated `data/processed/versions/`. Do not delete or overwrite them unless the task explicitly requires it.

## Idea Factory Studio Deploy

After approval, use the smallest deploy that updates code and reloads the Studio process:

```bash
ssh -o BatchMode=yes -o ConnectTimeout=8 beijing-idea-factory '
set -euo pipefail
cd "$HOME/idea-factory"
git pull --ff-only
PATH="$HOME/.local/node/bin:$PATH"
cd studio/web
npm run build
cd ../..
'
```

Then restart the current `deploy`-owned Studio backend. Identify the exact old PID first:

```bash
ssh -o BatchMode=yes -o ConnectTimeout=8 beijing-idea-factory \
  'ps -eo pid,user,ppid,stat,lstart,cmd | grep "[s]tudio/server/app.py"'
```

Restart by exact PID, then verify:

```bash
ssh -o BatchMode=yes -o ConnectTimeout=8 beijing-idea-factory '
set -euo pipefail
cd "$HOME/idea-factory"
kill <OLD_PID>
sleep 1
nohup env STUDIO_HOST=127.0.0.1 STUDIO_PORT=3010 /usr/bin/python3 studio/server/app.py >> studio.log 2>&1 &
sleep 2
curl -fsS -o /dev/null -w "health=%{http_code}\n" http://127.0.0.1:3010/api/me
ps -eo pid,user,ppid,stat,lstart,cmd | grep "[s]tudio/server/app.py"
'
```

## Pitfalls

- Remote `node` may not be in the default SSH PATH; prepend `"$HOME/.local/node/bin"`.
- Do not use a broad `pgrep -f "/usr/bin/python3 studio/server/app.py"` inside the same deployment shell. It can match the shell command text and kill the SSH session. Use `ps ... | grep "[s]tudio/server/app.py"` and restart the exact PID.
- Build before stopping the old process. A frontend build failure should not take the current service down.
- `curl -I` may return `501` because the stdlib backend does not implement HEAD. Use GET status for public verification.

## Verification

Verify all of these before reporting done:

- Remote git HEAD is the intended latest commit.
- New `studio/server/app.py` process is running as `deploy` and remains after SSH exits.
- `http://127.0.0.1:3010/api/me` on the remote machine returns 200.
- The public URL from the runbook returns 200 on GET.
