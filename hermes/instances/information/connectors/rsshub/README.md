# RSSHub connector

RSSHub turns subscribed public sources into feeds. The thin `poller.py` maps
new entries to the Information Hermes transport envelope and sends them to
`POST /information/inbound`.

```text
source → RSSHub → poller → Information Hermes
                            ↓ InfoInteractionOfficer
                         OC App information Role
```

The poller has no OC token, contains no business workflow and uses no model.
It records a feed GUID as seen only after Information Hermes durably accepts
the envelope. Information Hermes then asks `InfoInteractionOfficer` to create
and process the OC Information Event through Contexture.

The connector remains useful beside LangBot: LangBot receives pushed IM
events, while RSSHub polls long-lived subscriptions. Both end at the same
Hermes transport contract; neither writes a shared inbox or creates Tasks.

To configure it, copy `feeds.example.yaml` to `feeds.yaml`, set the source
cookies required by individual RSSHub routes, and provide the dedicated
`OC_INFORMATION_HERMES_KEY`. The default internal endpoint is
`http://information-hermes:8646` and can be changed with
`OC_INFORMATION_HERMES_INTERNAL_URL`.

Run one local mapping/contract check with:

```bash
python3 hermes/instances/information/connectors/rsshub/selftest_rsshub.py
```

The independent Hermes lifecycle deploys this connector with Information Hermes.
It joins the private Hermes mock network and can be rebuilt independently.
RSSHub binds port 1200 to localhost for health inspection and exposes no
public ingress. Poller state lives at `HERMES_MOCK_STATE_ROOT/rsshub-poller`,
not under `OC_STORAGE_ROOT`; start/stop it only through `hermes/mock/operate.py`.

Source quality still varies by route. Bilibili and Reddit are usually the
least fragile; Douyin, X and Xiaohongshu commonly need cookies and maintenance.
This variability stays in the connector and does not alter the Information
pipeline protocol.
