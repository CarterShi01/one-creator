import type { MessageCommandResult, MessagePage, MessageView } from "@oc/contract/message";
import { messageApi } from "./message.api";
import { optimisticQueries } from "./optimistic";
import type { OperationMutationOptions } from "./operation-mutation";

export type MessageDispositionCommand = {
  readonly view: MessageView;
  readonly operation: "read" | "snooze" | "acknowledge";
};

function desired(view: MessageView, command: MessageDispositionCommand): MessageView {
  if (view.message.message_id !== command.view.message.message_id) return view;
  const states = { read: "read", snooze: "snoozed", acknowledge: "acknowledged" } as const;
  return { ...view, effective_disposition: states[command.operation] };
}

export function messageDispositionMutation(): OperationMutationOptions<MessageCommandResult, Error, MessageDispositionCommand, unknown> {
  return {
    mutationFn: ({ view, operation }) => {
      const revision = view.disposition?.revision ?? 0;
      if (operation === "read") return messageApi.read(view.message.message_id, revision);
      if (operation === "acknowledge") return messageApi.acknowledge(view.message.message_id, revision);
      return messageApi.snooze(view.message.message_id, revision, new Date(Date.now() + 2 * 60 * 60 * 1000).toISOString());
    },
    optimistic: {
      scope: "message.disposition",
      updates: [
        optimisticQueries<MessagePage, MessageDispositionCommand>(
          { queryKey: ["message", "list"] },
          (page, command) => ({ ...page, messages: page.messages.map((view) => desired(view, command)) }),
        ),
        optimisticQueries<MessageView, MessageDispositionCommand>(
          { queryKey: ["message", "get"] }, desired,
        ),
      ],
      confirm: (receipt, _variables, client, keys) => {
        for (const key of keys) {
          if (key[1] === "get") client.setQueryData<MessageView>(key, receipt);
          else client.setQueryData<MessagePage>(key, (page) => page ? {
            ...page, messages: page.messages.map((view) => view.message.message_id === receipt.message.message_id ? receipt : view),
          } : page);
        }
      },
    },
  };
}
