"use client";

import { useActionState, useState, useTransition } from "react";

import { Button } from "@/components/ui/button";
import { FormError, Input, Select, SubmitButton, Textarea, type FormState } from "@/components/ui/form";

import { createService, deleteService, updateService } from "./actions";

type Initial = {
  id: string;
  name: string;
  description: string;
  escalation_policy: string | null;
  is_active: boolean;
};

export function ServiceForm({
  slug,
  policies,
  initial,
}: {
  slug: string;
  policies: { id: string; name: string }[];
  initial?: Initial;
}) {
  const save = initial ? updateService.bind(null, slug, initial.id) : createService.bind(null, slug);
  const [state, action] = useActionState<FormState, FormData>(save, null);
  return (
    <form action={action} className="space-y-4">
      <FormError state={state} />
      <Input label="Name" name="name" required maxLength={100} defaultValue={initial?.name} state={state} />
      <Textarea label="Description" name="description" rows={2} defaultValue={initial?.description} state={state} />
      <Select
        label="Escalation policy"
        name="escalation_policy"
        defaultValue={initial?.escalation_policy ?? ""}
        state={state}
        hint="Who gets paged when an incident is reported here."
      >
        <option value="">None (nobody is paged)</option>
        {policies.map((p) => (
          <option key={p.id} value={p.id}>
            {p.name}
          </option>
        ))}
      </Select>
      {initial ? (
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" name="is_active" defaultChecked={initial.is_active} className="rounded" />
          Active (inactive services take no new incidents)
        </label>
      ) : null}
      {state && !state.ok && state.error.fieldErrors.is_active ? (
        <p className="text-xs text-red-700">{state.error.fieldErrors.is_active.join(" ")}</p>
      ) : null}
      <SubmitButton pendingText="Saving…">{initial ? "Save" : "Create service"}</SubmitButton>
    </form>
  );
}

export function DeleteService({ slug, id }: { slug: string; id: string }) {
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="space-y-2">
      <Button
        variant="danger"
        disabled={pending}
        onClick={() => {
          if (!confirm("Delete this service? Only possible while it has no incidents; otherwise deactivate it.")) return;
          start(async () => {
            const result = await deleteService(slug, id);
            if (!result.ok) setError(result.error.message);
          });
        }}
      >
        Delete service
      </Button>
      {error ? <p role="alert" className="text-sm text-red-700">{error}</p> : null}
    </div>
  );
}
