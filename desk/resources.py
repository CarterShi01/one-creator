"""Desk-owned Resource declaration."""


def templates():
    return [{
        "name": "central-desk",
        "uriTemplate": "desk://{principal}/{path}",
        "title": "Central Desk file",
        "mimeType": "application/octet-stream",
        "annotations": {"audience": ["user", "assistant"], "priority": 0.6},
    }]
