# Windows Client 0.5.3 updater recovery

Date: 2026-11-24
Status: source repair validated on Linux; native Windows launch model proven; exact product-shaped gate pending

## Scope

This release is a narrow follow-up to the failed 0.5.1 to 0.5.2 in-product update on the persistent Windows 11
workstation. The 0.5.2 installer bytes and Carter deployment remain immutable. The workstation remains on its usable
0.5.1 profile; its Account session, selected Carter center, local-placement state and all previous transaction evidence
must remain untouched until the superseding 0.5.4 candidate opens Round 4.

The updater launcher belongs to the installed Client, not the downloaded candidate. Therefore the broken 0.5.1 launcher
cannot install a fixed Client through the in-product button: it would repeat the same pre-handoff failure before any new
code ran. The repaired 0.5.3 source was subsequently joined by the automation two-lines release before Windows
publication, while the immutable Linux 0.5.3 already existed. Round 4 therefore uses one official-site no-uninstall
over-install to establish 0.5.4 while preserving the profile. The repaired in-product path is then accepted only by a
separate 0.5.4 to 0.5.5 canary round.

## Field failure and root cause

The 0.5.2 download matched its approved 158,963,475-byte size and SHA-256. The Client created the complete
`0.5.1-to-0.5.2` transaction, copied its rollback installer and update script, and created nonce-bound stdout/stderr files.
It then reported that the updater exited before handoff with code 0. No handoff or receipt existed and both logs were
empty. The 0.5.1 Client correctly stayed open, proving that the new fail-before-quit guard contained the defect.

A TEMP-only workstation matrix then used the installed `OC.exe` with `ELECTRON_RUN_AS_NODE=1`, Windows PowerShell 5.1
and a pure-ASCII marker script. With otherwise identical inputs:

- `detached:true` returned a child PID, exited 0 in about 230 ms, wrote no marker and emitted zero stdout/stderr;
- `detached:false` executed the script, wrote the marker and emitted both streams;
- pipe versus file-descriptor stdio and `windowsHide` true versus false did not change the result;
- standalone Node 24.22.2 reproduced the same split, excluding Electron and the OC script as the cause.

This is the exact production failure signature. PATH, the PowerShell file, execution policy, MotW and stdio inheritance
were independently excluded.

The workstation then tested process survival. An attached PowerShell worker did execute, but died when its parent
`OC.exe` exited, so that intermediate design was rejected. An attached system `cmd.exe` bootstrap that invokes
`start "" /b` launched PowerShell successfully and the worker survived its original Node/OC parent exiting. The result
was the same whether the cmd bootstrap itself used `detached:true` or `detached:false`; the attached form retained
worker stdout/stderr evidence and avoids the broken detached launch path.

## Repair

1. The Windows Client starts the inbox `cmd.exe` with `detached:false`; a fixed transaction-local cmd file invokes
   `start "" /b` to create an independent PowerShell worker. macOS keeps its established detached shell contract.
2. The Client resolves the inbox executables only from `%SystemRoot%\\System32\\cmd.exe` and
   `%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe`, and fails closed if either is unavailable.
   All dynamic paths and booleans live in a private JSON plan, not in cmd arguments.
3. After the native cmd spawn event, the parent atomically records a nonce and launcher PID in the transaction. It still
   refuses to quit until the independent worker returns a matching nonce, launcher PID and its own worker PID.
4. The worker writes an initial update receipt and authenticated handoff before slow SHA-256 and Authenticode checks,
   then waits for the old Client to exit. Every later verification or installation failure is inside the recovery branch
   and reopens the retained Client without mutating its identity.
5. A Windows-only native test now launches the real system cmd/PowerShell pair with the production spawn options and requires a real
   handoff plus inherited stdout/stderr. The mock test separately preserves nonce/PID rejection and pre-handoff safety.

## Validation ledger

- Desktop host full suite on the merged automation source: 218 tests, 217 passed, one native-Windows test skipped on
  Linux, zero failures.
- Updater, release-contract and platform-ledger focused suite: 25 tests, 24 passed, the same native-Windows test skipped,
  zero failures.
- JavaScript syntax and diff whitespace gates: passed.
- Workstation exact launch matrix: attached PowerShell executed and detached PowerShell failed deterministically, as expected.
- Workstation parent-exit matrix: attached PowerShell died with its parent; the selected attached-cmd plus `start /b`
  worker survived and retained its evidence streams.

## Publication and Round 4

Fill only after the parent-exit probe and immutable artifacts are complete:

- source SHA: pending
- release-metadata SHA: pending
- Windows installer size / SHA-256: pending
- Linux bundle size / SHA-256: pending
- Carter release and retained identity: pending
- public descriptor, exact Range and bootstrap verification: pending
- Windows 0.5.1 to 0.5.4 official-site over-install and preserved profile: pending (Round 4)
- Windows 0.5.4 to 0.5.5 in-product handoff / receipt / install / restart: pending (Round 5)
- Project visibility, account/device/Carter preservation and close/reopen/Windows restart: pending
