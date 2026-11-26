export type CommandGroup = "application" | "edit" | "view" | "window" | "surface" | "help" | "navigation";
export interface CommandMetadata {
  readonly id: string;
  readonly label: string;
  readonly group: CommandGroup;
  readonly shortcut?: string;
  readonly enabled: boolean;
}
export interface QuitPromptAction {
  readonly id: "cancel" | "background" | "quit";
  readonly label: string;
  readonly tone?: "primary" | "danger";
}
export interface QuitPrompt {
  readonly requestId: string;
  readonly title: string;
  readonly body: string;
  readonly consequence: string;
  readonly actions: readonly QuitPromptAction[];
}
export interface CommandMenuBridge {
  publish(commands: readonly CommandMetadata[]): Promise<void>;
  observe(listener: (id: string) => void): () => void;
  invokeHost(id: string, operationId?: string | null): Promise<void>;
  observeQuit(listener: (prompt: QuitPrompt) => void): () => void;
  respondQuit(requestId: string, response: QuitPromptAction["id"]): Promise<void>;
}
