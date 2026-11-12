"""OC Autopilot: runs unattended OC Tasks with the Code Agents on this machine (ADR 0155).

OC Autopilot is a separate product from OC. It talks to the central OC only
through the Work lease contract (MCP Role ``work/claim``) and drives local
Agent sessions through the Omnigent server and Host it carries, bound to
127.0.0.1. It imports nothing from OC.
"""

__version__ = "0.1.5"
PRODUCT = "OC Autopilot"
