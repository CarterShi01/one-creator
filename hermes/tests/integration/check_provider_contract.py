"""Opt-in OC legacy contract integration, not an independent runtime test."""
from hermes.provider_contract import information_provider_contract, provider_contract

def check():
    contract = provider_contract()
    assert contract["responsibilities"] == ["cockpit-assistant-session"]
    assert contract["business_write_via"] == "oc-app"
    assert "business-orchestrator" in contract["forbidden_authorities"]
    information = information_provider_contract()
    assert information["responsibilities"] == ["information-processing"]
    assert information["fixed_role"] == "info-interaction-officer"
    assert information["external_delivery_via"] == "information-outbox"

if __name__ == "__main__":
    check()