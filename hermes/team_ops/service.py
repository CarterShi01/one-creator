"""Compatibility entrypoint for the Team resource-agent instance."""

from hermes.instances.team.service import TeamAgentApi, main


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())


__all__ = ["TeamAgentApi"]
