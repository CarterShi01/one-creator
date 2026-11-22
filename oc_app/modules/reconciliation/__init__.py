"""Source Reconciliation: an Agent's session records and its self-description.

A run turns an uploaded session summary into reviewed owner writes; read as a
person sees it, each run is one session (「会话」) that is archived (「归档」)
or not. The Agent's self-description is one page in the space folder.
"""

from .application import AgentSelfDescriptionApplication, ReconciliationApplication

__all__ = ["AgentSelfDescriptionApplication", "ReconciliationApplication"]
