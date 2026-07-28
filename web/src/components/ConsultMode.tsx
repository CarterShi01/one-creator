import type { AskMode } from "../../../contract/consult";

const MODES: { value: AskMode; label: string; title: string }[] = [
  { value: "auto", label: "自动", title: "快照能答就快答,否则请私域 profile" },
  { value: "snapshot", label: "快答", title: "只用 metadata 快照,不穿透私域" },
  { value: "project-review", label: "项目复盘", title: "固定交给只读 project-learner" },
  { value: "team-consult", label: "团队咨询", title: "固定交给只读 team-consult" },
];

export function ConsultMode({
  value,
  onChange,
  disabled,
}: {
  value: AskMode;
  onChange: (value: AskMode) => void;
  disabled?: boolean;
}) {
  return (
    <div className="oc-consult-mode" role="radiogroup" aria-label="回答模式">
      {MODES.map((mode) => (
        <button
          key={mode.value}
          type="button"
          role="radio"
          aria-checked={value === mode.value}
          disabled={disabled}
          title={mode.title}
          onClick={() => onChange(mode.value)}
        >
          {mode.label}
        </button>
      ))}
    </div>
  );
}
