"""Compatibility use cases for declaration writes."""

def team_upsert(scope, name, body, intent_id=None):
    # The retired bus previously reshaped this exact facade into an intent and
    # sent it to appliers.py.  Team's OC App bridge is now the sole writer.
    import declare_api
    return declare_api.team_upsert(scope, name, body, intent_id=intent_id)
