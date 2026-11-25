"""Hosting: the OC application starts Agents on this computer and keeps them working.

The component talks to the person's OC only through the Work lease contract
(MCP Role ``work/claim``) and drives local Agents over the Agent Client
Protocol (ACP, stdio). It imports nothing from OC.
"""

__version__ = "0.2.0"
