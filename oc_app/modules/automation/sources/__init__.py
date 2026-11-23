"""Sources component of Automation: events received from outside OC.

It stores the event, its triage record and outbound delivery intents, and —
like any producer — leaves one Message for whoever let the event in.
"""

from .application import EventNotice, InformationApplication

__all__ = ["EventNotice", "InformationApplication"]
