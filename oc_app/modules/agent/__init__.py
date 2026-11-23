"""Agent: the Agents connected to this OC.

Sessions (an Agent uploads a session summary; it becomes a reviewed plan, is
approved and applied as owner writes — read as a person sees it, each run is
one session (「会话」) that is archived (「归档」) or not), each Agent's
self-description page in the space folder, the roster read from Account's
credentials, and what happens when an Agent is disconnected. Registration and
reachability stay with Work; identity and credentials stay with Account.
"""

from .application import (
    AgentModule, AgentSelfDescriptionApplication, AgentSessions, calling_credential, kind_aliases,
)

__all__ = ["AgentModule", "AgentSelfDescriptionApplication", "AgentSessions",
           "calling_credential", "kind_aliases"]
