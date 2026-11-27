import { useEffect, useState } from "react";
import type { DraftRecord } from "@oc/contract/sharing";
import { parseShareRecipients } from "@/query/sharing-model";

function fields(draft: DraftRecord) {
  return { revision: draft.revision, subject: draft.subject, body: draft.body, to: draft.recipients.join("\n") };
}

/** Unsubmitted edits keep the revision originally read, never a later Agent revision. */
export function useDraftForm(draft: DraftRecord) {
  const [base, setBase] = useState(() => fields(draft));
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  const [to, setTo] = useState(draft.recipients.join("\n"));
  const recipients = parseShareRecipients(to);
  const dirty = subject !== base.subject || body !== base.body || recipients.join("\n") !== base.to;
  const adopt = (value: DraftRecord) => {
    setBase(fields(value)); setSubject(value.subject); setBody(value.body); setTo(value.recipients.join("\n"));
  };
  useEffect(() => {
    if (base.revision !== draft.revision && !dirty) {
      setBase(fields(draft)); setSubject(draft.subject); setBody(draft.body); setTo(draft.recipients.join("\n"));
    }
  }, [base.revision, dirty, draft]);
  return {
    subject, body, to, setSubject, setBody, setTo, recipients, dirty,
    stale: base.revision !== draft.revision, expectedRevision: base.revision,
    adopt, discard: () => adopt(draft),
  };
}
