"""Machine-side observation probe: stdlib only, read-only, silent on failure.

Installed on every machine that runs a hand. It reports two things and changes
nothing: that a seat is alive (`beat`), and what agent sessions this machine's
disk holds (`scan`). It never moves credentials, never writes to a project, and
never prints into an agent's context.
"""
