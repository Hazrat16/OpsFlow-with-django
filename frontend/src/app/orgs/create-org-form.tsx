"use client";

import { useActionState } from "react";

import { FormError, Input, SubmitButton, type FormState } from "@/components/ui/form";

import { createOrganization } from "./actions";

export function CreateOrgForm() {
  const [state, action] = useActionState<FormState, FormData>(createOrganization, null);
  return (
    <form action={action} className="flex flex-wrap items-end gap-3">
      <FormError state={state} />
      <Input label="Name" name="name" required maxLength={100} state={state} className="flex-1" />
      <SubmitButton pendingText="Creating…">Create</SubmitButton>
    </form>
  );
}
