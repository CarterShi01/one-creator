import { useState } from "react";
import { CircleSlash2, LoaderCircle, Save } from "lucide-react";
import type { CronActionRequest, CronJobDetail, CronUpdatableFields } from "../../../contract/cron";
import { ApiError, applyCronAction } from "../api";
import { Button, Dialog } from "../ui";

/**
 * Creating or editing a scheduled job.
 *
 * The prompt entered here becomes an instruction fed to an agent on a
 * timer with no human in the loop. This is otherwise an uncontrolled
 * surface on the private side, and it stays open only as a deliberate,
 * informed tradeoff, guarded by three things: schedule.manage in the
 * cockpit, never reachable from the bot surface, and a closed set on the
 * panel side rejecting unknown keys. Never wire this form into any
 * LLM-driven path.
 */

/** The one-time criterion, matching an established convention: a duration
 form like "30m" runs once and deletes itself, never recurring. */
function onceLike(schedule: string): boolean {
  const value = schedule.trim().toLowerCase();
  if (!value || value.startsWith("every ") || value.startsWith("@")) return false;
  const parts = value.split(/\s+/);
  if (parts.length >= 5 && parts.slice(0, 5).every((p) => /^[\d*\-,/]+$/.test(p))) return false;
  if (value.includes("t") && /^\d{4}-\d{2}-\d{2}/.test(value)) return true;
  return /^\d+\s*(m|min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days)$/.test(value);
}

export function CronFormDrawer({ edit, onClose, onSaved }: {
  /** null means creating a new job. */
  edit: CronJobDetail | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [name, setName] = useState(edit?.name ?? "");
  const [schedule, setSchedule] = useState(edit?.schedule_display || edit?.schedule || "");
  const [prompt, setPrompt] = useState(edit?.prompt ?? "");
  const [deliver, setDeliver] = useState(edit?.deliver ?? "local");
  const [model, setModel] = useState(edit?.model ?? "");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isScript = edit?.no_agent === true;
  const invalid = !schedule.trim() || (!isScript && !prompt.trim());

  const save = async (): Promise<void> => {
    setSubmitting(true);
    setError(null);
    try {
      let request: CronActionRequest;
      if (edit) {
        const updates: CronUpdatableFields = { schedule: schedule.trim() };
        if (name.trim() !== (edit.name ?? "")) updates.name = name.trim();
        if (!isScript && prompt !== (edit.prompt ?? "")) updates.prompt = prompt;
        if (deliver !== (edit.deliver ?? "")) updates.deliver = deliver;
        // an empty string expresses clearing an override, different from
        // not having changed it — so it's included only when it genuinely changed
        if (model !== (edit.model ?? "")) updates.model = model;
        request = { action: "cron.update", job_id: edit.id, updates };
      } else {
        request = {
          action: "cron.create",
          prompt: prompt.trim(),
          schedule: schedule.trim(),
          ...(name.trim() ? { name: name.trim() } : {}),
          ...(deliver ? { deliver } : {}),
          ...(model.trim() ? { model: model.trim() } : {}),
        };
      }
      await applyCronAction(request);
      onSaved();
      onClose();
    } catch (caught) {
      setError(caught instanceof ApiError
        ? `${caught.message}:${String(caught.detail ?? "")}`
        : String(caught));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Dialog isOpen onOpenChange={(next) => { if (!next) onClose(); }} placement="drawer" size="large"
      title={edit ? "编辑定时任务" : "新建定时任务"}
      description="保存后立即对调度器生效；无人值守指令应保持自包含。"
      footer={() => <>
        <span className="mr-auto text-xs" style={{ color: "var(--muted)" }}>
          {invalid ? "节奏与指令正文必填。" : "保存后立即对调度器生效。"}
        </span>
        <Button onPress={onClose} isDisabled={submitting}><CircleSlash2 size={13} aria-hidden />取消</Button>
        <Button variant="primary" isDisabled={invalid || submitting} onPress={() => void save()}>
          {submitting ? <LoaderCircle size={13} className="animate-spin" aria-hidden /> : <Save size={13} aria-hidden />}保存
        </Button>
      </>}>
        <div className="grid gap-4">
          {error && <p className="m-0 text-xs" role="alert" style={{ color: "var(--warn)" }}>{error}</p>}

          <label className="oc-create-field">名称(可选)
            <input value={name} onChange={(e) => setName(e.target.value)}
              maxLength={160} placeholder="每日晨报" />
          </label>

          <label className="oc-create-field">节奏 *
            <input className="mono" value={schedule} onChange={(e) => setSchedule(e.target.value)}
              maxLength={120} placeholder="0 9 * * *   —   every 1h   —   @daily" />
          </label>
          {onceLike(schedule) && (
            <p className="m-0 text-xs" style={{ color: "var(--warn)" }}>
              `{schedule.trim()}` 这类时长写法**只跑一次**,跑完就被移除。要循环请写 `every {schedule.trim()}`。
            </p>
          )}

          {isScript ? (
            <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
              这是脚本任务(`{edit?.script}`)。脚本路径与 workdir 不在座舱可改范围内,去 Hermes 改。
            </p>
          ) : (
            <label className="oc-create-field">指令正文 *
              <textarea rows={8} value={prompt} maxLength={32000}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder="这段话会被定时、无人在环地喂给 agent —— 写成自包含的。" />
            </label>
          )}

          <label className="oc-create-field">投递
            <select value={deliver} onChange={(e) => setDeliver(e.target.value)}>
              <option value="local">local(只存输出)</option>
              <option value="origin">origin(回复创建者)</option>
              <option value="telegram">telegram</option>
              <option value="discord">discord</option>
              <option value="slack">slack</option>
              <option value="feishu">feishu</option>
            </select>
          </label>

          <label className="oc-create-field">模型覆盖(留空 = 用默认)
            <input className="mono" value={model} onChange={(e) => setModel(e.target.value)}
              maxLength={64} placeholder="claude-opus-4" />
          </label>

          {/* skills is deliberately not editable — once created, the
              upstream side no longer accepts this field, so making it
              editable would be a false promise. */}
          {edit && edit.skills.length > 0 && (
            <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
              Skills({edit.skills.join(", ")})创建后不可改 —— 要改去 Hermes 重建。
            </p>
          )}
        </div>
    </Dialog>
  );
}
