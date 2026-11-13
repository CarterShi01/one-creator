export type CommandGroup = "application" | "edit" | "view" | "window" | "surface" | "help" | "navigation";
export interface CommandMetadata {
  readonly id: string;
  readonly label: string;
  readonly group: CommandGroup;
  readonly shortcut?: string;
  readonly enabled: boolean;
}
export interface CommandMenuBridge {
  publish(commands: readonly CommandMetadata[]): Promise<void>;
  observe(listener: (id: string) => void): () => void;
  invokeHost(id: string, operationId?: string | null): Promise<void>;
}
