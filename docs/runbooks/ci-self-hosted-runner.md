# CI on an owned Linux machine

日期：2026-11-08。本 runbook 交给受控 Linux 机器执行。

GitHub is a source and CI convenience only, as `release.yml` states. Its hosted
runners were nonetheless the entire GitHub bill: a free personal account gets
2,000 multiplier-weighted Actions minutes a month, and eight days of ordinary
work consumed 2,063 of them. A self-hosted Linux runner removes that ceiling,
because minutes on an owned machine are not metered at all.

Every automatically triggered Linux job now targets
`[self-hosted, linux, x64, oc-ci]`. Until a runner answers those labels, those
jobs queue instead of running. Register the runner before re-enabling Actions.

## What moved and what did not

| Jobs | Runner | Why |
| --- | --- | --- |
| `adr-validate`, `cockpit-validate`, `comment-hygiene`, `infra-validate`, `oc-app-selftest`, `runtime-layout`, `desktop-validate` (`personal-edge`, `entry-web`), `release` (`verify`) | `[self-hosted, linux, x64, oc-ci]` | Push and pull-request triggered, so they are the recurring cost |
| `desktop-validate` (`native`, `windows-2022`) | hosted | Windows cannot run on this machine. 49 minutes weighted to 98 is about 5% of the allowance |
| `desktop-release-*`, `public-*-validate`, `interactive-native-acceptance` | hosted | `workflow_dispatch` only, and they read other runs through the GitHub API. Rare enough to stay inside the allowance |

## Which machine

A dedicated CI machine, separate from the host that runs the product. A job
executes arbitrary repository code, and three jobs need `docker build`, so the
runner user must be in the `docker` group — which is root-equivalent on that
Docker host. Keeping CI off the production host is what makes that acceptable.

Reserve roughly 40 GB of disk: the work directory, npm and uv caches, Playwright
browsers and Docker layers all accumulate.

## One-time host provisioning

Node and Python arrive per job through `actions/setup-node` and
`actions/setup-python`, so they do not need to be installed. These do:

```bash
sudo apt-get update
sudo apt-get install -y curl tar git jq
# Playwright browser OS packages. The workflows no longer pass --with-deps,
# because that runs apt through sudo on every job.
npx --yes playwright@latest install-deps chromium
```

Docker must be present and usable by the runner user without sudo:

```bash
sudo apt-get install -y docker.io docker-compose-v2
sudo usermod -aG docker ocrunner
```

Verify before registering anything, as the runner user:

```bash
docker run --rm hello-world
```

## Register the runner

Create the dedicated user, then take a registration token from
`https://github.com/CarterShi01/one-creator/settings/actions/runners/new`
(tokens expire in an hour).

```bash
sudo useradd -m -s /bin/bash ocrunner
sudo -iu ocrunner
mkdir -p ~/actions-runner && cd ~/actions-runner
curl -o runner.tar.gz -L \
  https://github.com/actions/runner/releases/download/v2.330.0/actions-runner-linux-x64-2.330.0.tar.gz
tar xzf runner.tar.gz
./config.sh --url https://github.com/CarterShi01/one-creator \
            --token <REGISTRATION_TOKEN> \
            --name oc-ci-linux \
            --labels self-hosted,linux,x64,oc-ci \
            --work _work --unattended
```

`--labels` must contain `oc-ci`; the others are implicit but harmless to repeat.
Check the release page for the current runner version rather than trusting the
number above.

Install it as a service so it survives reboots:

```bash
exit                       # back to a sudo-capable shell
cd /home/ocrunner/actions-runner
sudo ./svc.sh install ocrunner
sudo ./svc.sh start
sudo ./svc.sh status
```

The runner should now read `Idle` under
`Settings -> Actions -> Runners`.

## Verify, in this order

1. `Settings -> Actions -> Runners` shows `oc-ci-linux` as **Idle**. Do not
   proceed while it is offline.
2. Re-enable Actions: `Settings -> Actions -> Actions permissions` ->
   `Allow all actions and reusable workflows`.
3. Open a pull request touching `docs/**`. `adr-validate` must pick up on
   `oc-ci-linux` and finish green.
4. Open one touching `cockpit/**`, which exercises the harder path: Docker
   build plus Playwright against a pre-provisioned Chromium.
5. `https://github.com/settings/billing` must stay flat afterwards. Minutes on
   an owned runner are not billed, so the only consumption left is the Windows
   job and the manual release workflows.

## When a job queues forever

The labels found no runner. Either the service is down
(`sudo ./svc.sh status`), or the registered labels do not include `oc-ci`
(re-run `config.sh --labels`), or the runner is busy on another job — one runner
serves one job at a time, so a push to several paths at once serializes.
Register a second runner with the same labels if that becomes the bottleneck.

## Rollback

One command returns every moved job to hosted runners:

```bash
sed -i 's/runs-on: \[self-hosted, linux, x64, oc-ci\]/runs-on: ubuntu-latest/' \
  .github/workflows/*.yml
```

Playwright then needs `--with-deps` restored in `cockpit-validate.yml`,
`desktop-validate.yml` and `oc-app-selftest.yml`, because a hosted runner has no
pre-provisioned browser packages.
