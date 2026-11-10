# Provider integration harness

`lib.py` is the shared isolation, black-box client and receipt harness for explicit Provider integration
journeys such as `hermes/tests/integration/provider_journey.py`. It is not an E2E entry and must not be used
to claim that a user-visible workflow passed.

Journeys built on it can connect to live Providers and may spend model tokens in `full` mode. Credentials and
generated receipts remain local; the supported product acceptance command is always `bash e2e/run.sh contract|full`.
