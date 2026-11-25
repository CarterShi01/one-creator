# OC server request log export

- Source instance: `/var/lib/contextoctopus/instance/state/logs`
- Requested window: 2026-11-18 17:19:19 +0800 through 2026-11-25 17:19:19 +0800
- Export: `server-requests.log`
- Export format: `relative source filename`, one tab, then the complete original log line
- Matching lines: 26,765

All matching lines in the selected `.log` files were dated between 2026-11-24 15:27:39 +0800 and 2026-11-25 17:19:16 +0800, so no matched line fell outside the requested seven-day window.

| Log file | Size (bytes) | Matching lines |
| --- | ---: | ---: |
| `state/logs/edge.log` | 886,537 | 0 |
| `state/logs/maintenance.log` | 56,963 | 0 |
| `state/logs/oc-app.log` | 4,235,287 | 26,765 |

`state/logs/oc-app.log.1` was not included because the requested scope is files whose names end in `.log`.
