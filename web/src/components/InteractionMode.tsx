export type InteractionMode = "ask" | "change" | "delegate" | "manage-infra";

export function InteractionModeSwitch({
  value,
  onChange,
  disabled,
}: {
  value: InteractionMode;
  onChange: (value: InteractionMode) => void;
  disabled?: boolean;
}) {
  return (
    <div className="oc-interaction-mode" role="radiogroup" aria-label="意图类型">
      <button type="button" role="radio" aria-checked={value === "ask"} disabled={disabled} onClick={() => onChange("ask")}>
        问系统
      </button>
      <button type="button" role="radio" aria-checked={value === "change"} disabled={disabled} onClick={() => onChange("change")}>
        修改系统
      </button>
      <button type="button" role="radio" aria-checked={value === "delegate"} disabled={disabled} onClick={() => onChange("delegate")}>
        创建工作项
      </button>
      <button type="button" role="radio" aria-checked={value === "manage-infra"} disabled={disabled} onClick={() => onChange("manage-infra")}>
        管理基建
      </button>
    </div>
  );
}
