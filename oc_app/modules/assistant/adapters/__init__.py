from .session_bindings import SqlAssistantSessionBindings, schema_contributions

__all__ = ["HermesResidentAssistantProvider", "SqlAssistantSessionBindings", "schema_contributions"]


def __getattr__(name: str):
    if name == "HermesResidentAssistantProvider":
        from .hermes import HermesResidentAssistantProvider
        return HermesResidentAssistantProvider
    raise AttributeError(name)
