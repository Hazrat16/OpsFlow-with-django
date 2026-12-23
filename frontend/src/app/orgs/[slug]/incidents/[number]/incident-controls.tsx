"use client";

import { useActionState, useEffect, useRef, useState, useTransition } from "react";

import { Button } from "@/components/ui/button";
import { FormError, Input, Select, SubmitButton, Textarea, type FormState } from "@/components/ui/form";
import { SEVERITIES, type IncidentStatus, type Severity } from "@/lib/api/types";

import { addComment, assignIncident, transitionIncident, updateIncident } from "../actions";

export function TransitionButtons({ slug, number, status }: { slug: string; number: number; status: IncidentStatus }) {
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const run = (transition: "acknowledge" | "resolve") =>
    start(async () => {
      const result = await transitionIncident(slug, number, transition);
      setError(result.ok ? null : result.error.message);
    });
  if (status === "resolved") return null;
  return (
    <div className="flex flex-col items-end gap-2">
      <div className="flex gap-2">
        {status === "triggered" ? (
          <Button onClick={() => run("acknowledge")} disabled={pending}>
            Acknowledge
          </Button>
        ) : null}
        <Button variant="secondary" onClick={() => run("resolve")} disabled={pending}>
          Resolve
        </Button>
      </div>
      {error ? (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      ) : null}
    </div>
  );
}

export function AssignForm({
  slug,
  number,
  current,
  responders,
}: {
  slug: string;
  number: number;
  current: string;
  responders: { id: string; name: string }[];
}) {
  const [state, action] = useActionState<FormState, FormData>(assignIncident.bind(null, slug, number), null);
  const form = useRef<HTMLFormElement>(null);
  return (
    <form action={action} ref={form}>
      <label className="sr-only" htmlFor="assignee">
        Assignee
      </label>
      <select
        id="assignee"
        name="assignee"
        defaultValue={current}
        key={current}
        onChange={() => form.current?.requestSubmit()}
        className="w-full rounded-md border-0 bg-white px-2 py-1.5 text-sm ring-1 ring-slate-300 ring-inset"
      >
        <option value="">Unassigned</option>
        {responders.map((r) => (
          <option key={r.id} value={r.id}>
            {r.name}
          </option>
        ))}
      </select>
      {state && !state.ok ? <p className="mt-1 text-xs text-red-700">{state.error.message}</p> : null}
    </form>
  );
}

export function CommentForm({ slug, number }: { slug: string; number: number }) {
  const [state, action] = useActionState<FormState, FormData>(addComment.bind(null, slug, number), null);
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => {
    if (state?.ok) form.current?.reset();
  }, [state]);
  return (
    <form action={action} ref={form} className="space-y-2">
      <Textarea label="Add a comment" name="body" required rows={3} state={state} />
      <FormError state={state} />
      <SubmitButton size="sm" pendingText="Posting…">
        Comment
      </SubmitButton>
    </form>
  );
}

export function EditIncident({
  slug,
  number,
  initial,
}: {
  slug: string;
  number: number;
  initial: { title: string; description: string; severity: Severity };
}) {
  const [open, setOpen] = useState(false);
  const [state, action] = useActionState<FormState, FormData>(async (prev: FormState, form: FormData) => {
    const result = await updateIncident(slug, number, prev, form);
    if (result.ok) setOpen(false);
    return result;
  }, null);
  if (!open) {
    return (
      <Button variant="ghost" size="sm" onClick={() => setOpen(true)}>
        Edit
      </Button>
    );
  }
  return (
    <dialog open className="fixed inset-0 z-10 m-auto w-full max-w-lg rounded-lg p-0 shadow-xl ring-1 ring-slate-200 backdrop:bg-slate-900/30">
      <form action={action} className="space-y-4 p-5">
        <h2 className="text-base font-semibold">Edit incident</h2>
        <FormError state={state} />
        <Input label="Title" name="title" defaultValue={initial.title} required state={state} />
        <Select label="Severity" name="severity" defaultValue={initial.severity} state={state}>
          {SEVERITIES.map((s) => (
            <option key={s} value={s}>
              {s.toUpperCase()}
            </option>
          ))}
        </Select>
        <Textarea label="Description" name="description" defaultValue={initial.description} state={state} />
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <SubmitButton pendingText="Saving…">Save</SubmitButton>
        </div>
      </form>
    </dialog>
  );
}
