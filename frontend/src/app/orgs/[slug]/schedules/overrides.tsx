"use client";

import { useActionState, useTransition } from "react";

import { Button } from "@/components/ui/button";
import { FormError, Input, Select, SubmitButton, type FormState } from "@/components/ui/form";

import { addOverride, deleteOverride } from "./actions";

/**
 * <input type="datetime-local"> has no time zone, and the Server Action runs
 * on a server in UTC. So the browser converts to ISO (with its own offset)
 * before the action gets the form.
 */
export function OverrideForm({
  slug,
  scheduleId,
  people,
}: {
  slug: string;
  scheduleId: string;
  people: { id: string; name: string }[];
}) {
  const [state, action] = useActionState<FormState, FormData>(addOverride.bind(null, slug, scheduleId), null);
  const submit = (form: FormData) => {
    for (const key of ["start", "end"]) {
      const local = String(form.get(`${key}_local`) ?? "");
      if (local) form.set(key, new Date(local).toISOString());
    }
    return action(form);
  };
  return (
    <form action={submit} className="space-y-3">
      <FormError state={state} />
      <div className="grid grid-cols-3 items-end gap-3">
        <Select label="Who" name="user_id" state={state}>
          {people.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </Select>
        <Input label="From" name="start_local" type="datetime-local" required state={state} />
        <Input label="Until" name="end_local" type="datetime-local" required state={state} />
      </div>
      {state && !state.ok
        ? (["start", "end", "user_id"] as const).flatMap((k) => state.error.fieldErrors[k] ?? []).map((m) => (
            <p key={m} className="text-xs text-red-700">
              {m}
            </p>
          ))
        : null}
      <SubmitButton size="sm" pendingText="Adding…">
        Add override
      </SubmitButton>
    </form>
  );
}

export function RemoveOverride({ slug, scheduleId, id }: { slug: string; scheduleId: string; id: string }) {
  const [pending, start] = useTransition();
  return (
    <Button variant="ghost" size="sm" disabled={pending} onClick={() => start(async () => void (await deleteOverride(slug, scheduleId, id)))}>
      Remove
    </Button>
  );
}
