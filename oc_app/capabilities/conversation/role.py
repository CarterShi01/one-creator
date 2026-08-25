from contexture import Role, Tool


class CreateConversation(Tool):
    def __init__(self): super().__init__(name="create-conversation", description="Create an owner-scoped human/agent conversation index.")
    async def invoke(self, runtime: str = "panel", anchor: dict | None = None):
        return self.channels.conversation_api.create(runtime, anchor)


class ListConversations(Tool):
    def __init__(self): super().__init__(name="list-conversations", description="List the caller's conversations grouped by anchor.", read_only=True)
    async def invoke(self): return self.channels.conversation_api.list()


class GetConversation(Tool):
    def __init__(self): super().__init__(name="get-conversation", description="Read one caller-owned conversation index and turn pointers.", read_only=True)
    async def invoke(self, conversation_id: str): return self.channels.conversation_api.get(conversation_id)


class AppendConversationTurn(Tool):
    def __init__(self): super().__init__(name="append-conversation-turn", description="Append an input and Provider run pointer to a caller-owned conversation.")
    async def invoke(self, conversation_id: str, question: str, run_id: str,
                     flow_id: str | None = None):
        return self.channels.conversation_api.append_turn(
            conversation_id, question, run_id, flow_id)


class DeleteConversation(Tool):
    def __init__(self): super().__init__(name="delete-conversation", description="Delete one caller-owned conversation index.")
    async def invoke(self, conversation_id: str): return self.channels.conversation_api.delete(conversation_id)


class ConversationRole(Role):
    def __init__(self):
        super().__init__(name="conversation",
            description="Own cross-endpoint human/agent conversation indexes, not Provider answer bodies.",
            instructions="Conversation stores only human inputs and Provider run pointers; answers remain Provider-owned.",
            tools=[CreateConversation(), ListConversations(), GetConversation(),
                   AppendConversationTurn(), DeleteConversation()])


__all__ = ["ConversationRole"]
