"""Reports component of Automation: what Agents report (providers, automations, runs).

OC only records these reports; it never runs or triggers an Agent's automation.
A run's result refs are checked through the injected ``ResultRefCheck`` port, so
this component imports no other component.
"""

from .api import ReportsAPI
from .application import ResidentApplication, ResidentProviderRegistration, ResultRefCheck

__all__ = ["ReportsAPI", "ResidentApplication", "ResidentProviderRegistration", "ResultRefCheck"]
