import { useEffect, useState } from "react";
import { getPlatformBridge } from "@/platform/runtime";
import type { QuitPromptAction, QuitPrompt } from "@/platform/commands";
import { Dialog } from "@/ui/primitives";

export function NativeQuitDialog() {
  const commands = getPlatformBridge().commands;
  const [prompt, setPrompt] = useState<QuitPrompt | null>(null);
  useEffect(() => commands?.observeQuit(setPrompt), [commands]);
  if (!commands || !prompt) return null;
  const answer = (response: QuitPromptAction["id"]) => {
    const requestId = prompt.requestId;
    setPrompt(null);
    void commands.respondQuit(requestId, response);
  };
  return <Dialog open role="alertdialog" title={prompt.title} className="oc-native-quit"
    onOpenChange={(open) => { if (!open) answer("cancel"); }}>
    <h2>{prompt.title}</h2>
    <p>{prompt.body}</p>
    <p className="oc-resource-muted"><strong>退出后的影响：</strong>{prompt.consequence}</p>
    <div className="oc-resource-dialog__actions">
      {prompt.actions.map((action) => <button type="button" key={action.id}
        className={action.tone ?? ""} onClick={() => answer(action.id)}>{action.label}</button>)}
    </div>
  </Dialog>;
}
