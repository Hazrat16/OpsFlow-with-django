"use client";

import { useActionState } from "react";

import { FormError, Input, Select, SubmitButton, Textarea, type FormState } from "@/components/ui/form";
import { SEVERITIES } from "@/lib/api/types";

import { createIncident } from "../actions";

type Option = { id: string; name: string };

export function NewIncidentForm({
  slug,
  services,
  responders,
}: {
  slug: string;
  services: Option[];
  responders: Option[];
}) {
  const [state, action] = useActionState<FormState, FormData>(createIncident.bind(null, slug), null);
  return (
    <form action={action} className="space-y-4">
      <FormError state={state} />
      <Input label="Title" name="title" required maxLength={200} state={state} placeholder="Checkout returns 500s" />
      <div className="grid grid-cols-2 gap-4">
        <Select label="Service" name="service" required state={state}>
          {services.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </Select>
        <Select label="Severity" name="severity" defaultValue="sev3" state={state}>
          {SEVERITIES.map((s) => (
            <option key={s} value={s}>
              {s.toUpperCase()}
            </option>
          ))}
        </Select>
      </div>
      <Select label="Assignee" name="assignee" defaultValue="" state={state} hint="Optional; escalation pages people either way.">
        <option value="">Unassigned</option>
        {responders.map((r) => (
          <option key={r.id} value={r.id}>
            {r.name}
          </option>
        ))}
      </Select>
      <Textarea label="Description" name="description" state={state} />
      <SubmitButton pendingText="Creating…">Create incident</SubmitButton>
    </form>
  );
}
