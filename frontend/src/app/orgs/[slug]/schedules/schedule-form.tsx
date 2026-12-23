"use client";

import { useActionState, useEffect, useRef, useState, useTransition } from "react";

import { OrderedPicker } from "@/components/forms/ordered-picker";
import { Button } from "@/components/ui/button";
import { errorsFor, FormError, Input, Select, SubmitButton, type FormState } from "@/components/ui/form";

import { createSchedule, deleteSchedule, updateSchedule } from "./actions";

type Option = { id: string; name: string };
type Initial = {
  id: string;
  name: string;
  timezone: string;
  rotation_start: string;
  handoff_time: string;
  shift_days: number;
  rotation: string[];
};

export function ScheduleForm({
  slug,
  people,
  zones,
  initial,
}: {
  slug: string;
  people: Option[];
  zones: string[]; // from the server, so server and browser render the same list
  initial?: Initial;
}) {
  const save = initial ? updateSchedule.bind(null, slug, initial.id) : createSchedule.bind(null, slug);
  const [state, action] = useActionState<FormState, FormData>(save, null);
  const zoneSelect = useRef<HTMLSelectElement>(null);
  // A new schedule starts in the viewer's zone, known only in the browser.
  useEffect(() => {
    const browserZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    if (!initial && zoneSelect.current && zones.includes(browserZone)) zoneSelect.current.value = browserZone;
  }, [initial, zones]);
  return (
    <form action={action} className="space-y-4">
      <FormError state={state} />
      {state?.ok ? <p className="text-sm text-emerald-700">Saved.</p> : null}
      <Input label="Name" name="name" required defaultValue={initial?.name} state={state} />
      <Select ref={zoneSelect} label="Time zone" name="timezone" defaultValue={initial?.timezone ?? "UTC"} state={state} hint="Handoffs happen at this local time, through DST changes.">
        {zones.map((z) => (
          <option key={z} value={z}>
            {z}
          </option>
        ))}
      </Select>
      <div className="grid grid-cols-3 gap-4">
        <Input
          label="Rotation starts"
          name="rotation_start"
          type="date"
          required
          defaultValue={initial?.rotation_start ?? new Date().toISOString().slice(0, 10)}
          state={state}
        />
        <Input
          label="Handoff time"
          name="handoff_time"
          type="time"
          defaultValue={initial?.handoff_time?.slice(0, 5) ?? "09:00"}
          state={state}
        />
        <Input
          label="Shift length (days)"
          name="shift_days"
          type="number"
          min={1}
          max={365}
          defaultValue={initial?.shift_days ?? 7}
          state={state}
        />
      </div>
      <OrderedPicker
        name="rotation_user_ids"
        label="Rotation"
        options={people}
        initial={initial?.rotation ?? []}
        errors={errorsFor(state, "rotation_user_ids")}
      />
      <SubmitButton pendingText="Saving…">{initial ? "Save" : "Create schedule"}</SubmitButton>
    </form>
  );
}

export function DeleteSchedule({ slug, id }: { slug: string; id: string }) {
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="space-y-2">
      <Button
        variant="danger"
        disabled={pending}
        onClick={() => {
          if (!confirm("Delete this schedule?")) return;
          start(async () => {
            const result = await deleteSchedule(slug, id);
            if (!result.ok) setError(result.error.message);
          });
        }}
      >
        Delete schedule
      </Button>
      {error ? <p role="alert" className="text-sm text-red-700">{error}</p> : null}
    </div>
  );
}
