import { Group, Panel, Separator } from "react-resizable-panels";
import { useEffect, useState, type ReactNode } from "react";

export function SplitPane({ primary, secondary, label, size = 420, onSize }: {
  readonly primary: ReactNode; readonly secondary: ReactNode; readonly label: string;
  readonly size?: number; readonly onSize?: (size: number) => void;
}) {
  const [pointer, setPointer] = useState(() => window.matchMedia("(hover: hover) and (pointer: fine)").matches);
  useEffect(() => {
    const query = window.matchMedia("(hover: hover) and (pointer: fine)");
    const update = () => setPointer(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  if (!pointer) return <div className="oc-split-stack">{primary}{secondary}</div>;
  return <Group className="oc-split" orientation="horizontal" disabled={!pointer} aria-label={label}>
    <Panel id="primary" minSize="30%">{primary}</Panel>
    <Separator className="oc-split__separator" aria-label={`调整${label}`} disabled={!pointer} />
    <Panel id="detail" defaultSize={size} minSize={280} maxSize="65%" onResize={(next) => onSize?.(next.inPixels)}>{secondary}</Panel>
  </Group>;
}
