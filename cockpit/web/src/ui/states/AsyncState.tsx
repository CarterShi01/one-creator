import { AlertTriangle, CircleCheck, Inbox, LoaderCircle } from "lucide-react";
import type { ReactNode } from "react";

type HeadingLevel = 1 | 2 | 3;

function StateTitle({ level, children }: { level: HeadingLevel; children: ReactNode }) {
  if (level === 1) return <h1 className="ui-state-title">{children}</h1>;
  if (level === 3) return <h3 className="ui-state-title">{children}</h3>;
  return <h2 className="ui-state-title">{children}</h2>;
}

export function LoadingState({ label = "正在加载…", headingLevel = 2 }: { label?: string; headingLevel?: HeadingLevel }) {
  return <div className="ui-state" role="status"><LoaderCircle className="ui-state-spinner" size={20} aria-hidden="true" /><StateTitle level={headingLevel}>{label}</StateTitle></div>;
}

export function EmptyState({ title, description, action, headingLevel = 2 }: { title: string; description: string; action?: ReactNode; headingLevel?: HeadingLevel }) {
  return <div className="ui-state"><Inbox size={21} aria-hidden="true" /><StateTitle level={headingLevel}>{title}</StateTitle><p>{description}</p>{action}</div>;
}

export function ErrorState({ title, description, action, headingLevel = 2 }: { title: string; description: string; action?: ReactNode; headingLevel?: HeadingLevel }) {
  return <div className="ui-state ui-state--error" role="alert"><AlertTriangle size={21} aria-hidden="true" /><StateTitle level={headingLevel}>{title}</StateTitle><p>{description}</p>{action}</div>;
}

export function SuccessState({ title, description, headingLevel = 2 }: { title: string; description?: string; headingLevel?: HeadingLevel }) {
  return <div className="ui-state ui-state--success" role="status"><CircleCheck size={21} aria-hidden="true" /><StateTitle level={headingLevel}>{title}</StateTitle>{description ? <p>{description}</p> : null}</div>;
}
