"use client";

import { useActionState, useEffect, useRef, useState, useTransition } from "react";

import { Button } from "@/components/ui/button";
import { FormError, Input, Select, SubmitButton, type FormState } from "@/components/ui/form";
import type { Role } from "@/lib/api/types";

import { changeRole, invite, removeMember, revokeInvitation } from "./actions";

export function InviteForm({ slug }: { slug: string }) {
  const [state, action] = useActionState<FormState, FormData>(invite.bind(null, slug), null);
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => {
    if (state?.ok) form.current?.reset();
  }, [state]);
  return (
    <form action={action} ref={form} className="space-y-3">
      <FormError state={state} />
      <div className="flex flex-wrap items-end gap-3">
        <Input label="Email" name="email" type="email" required state={state} className="flex-1" />
        <Select label="Role" name="role" defaultValue="responder" state={state}>
          <option value="viewer">Viewer</option>
          <option value="responder">Responder</option>
          <option value="admin">Admin</option>
        </Select>
        <SubmitButton pendingText="Sending…">Invite</SubmitButton>
      </div>
      {state?.ok ? <p className="text-sm text-emerald-700">Invitation sent.</p> : null}
    </form>
  );
}

function useRun() {
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const run = (fn: () => Promise<{ ok: boolean; error?: { message: string } }>) =>
    start(async () => {
      const result = await fn();
      setError(result.ok ? null : (result.error?.message ?? "Failed."));
    });
  return { pending, error, run };
}

export function MemberControls({
  slug,
  id,
  role,
  canGrantOwner,
}: {
  slug: string;
  id: string;
  role: Role;
  canGrantOwner: boolean;
}) {
  const { pending, error, run } = useRun();
  return (
    <div className="flex flex-col items-end gap-1">
      <div className="flex items-center gap-2">
        <label className="sr-only" htmlFor={`role-${id}`}>
          Role
        </label>
        <select
          id={`role-${id}`}
          defaultValue={role}
          disabled={pending}
          onChange={(e) => run(() => changeRole(slug, id, e.target.value as Role))}
          className="rounded-md border-0 bg-white py-1 pr-8 pl-2 text-sm ring-1 ring-slate-300 ring-inset"
        >
          {canGrantOwner || role === "owner" ? <option value="owner">Owner</option> : null}
          <option value="admin">Admin</option>
          <option value="responder">Responder</option>
          <option value="viewer">Viewer</option>
        </select>
        <Button
          variant="ghost"
          size="sm"
          disabled={pending}
          onClick={() => {
            if (confirm("Remove this member from the organization?")) run(() => removeMember(slug, id));
          }}
        >
          Remove
        </Button>
      </div>
      {error ? <p role="alert" className="text-xs text-red-700">{error}</p> : null}
    </div>
  );
}

export function RevokeInvitation({ slug, id }: { slug: string; id: string }) {
  const { pending, error, run } = useRun();
  return (
    <div className="text-right">
      <Button variant="ghost" size="sm" disabled={pending} onClick={() => run(() => revokeInvitation(slug, id))}>
        Revoke
      </Button>
      {error ? <p className="text-xs text-red-700">{error}</p> : null}
    </div>
  );
}
