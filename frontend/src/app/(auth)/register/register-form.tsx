"use client";

import { useActionState } from "react";

import { FormError, Input, SubmitButton, type FormState } from "@/components/ui/form";

import { register } from "../actions";

export function RegisterForm({ next }: { next: string }) {
  const [state, action] = useActionState<FormState, FormData>(register, null);
  return (
    <form action={action} className="space-y-4">
      <input type="hidden" name="next" value={next} />
      <FormError state={state} />
      <div className="grid grid-cols-2 gap-3">
        <Input label="First name" name="first_name" autoComplete="given-name" state={state} />
        <Input label="Last name" name="last_name" autoComplete="family-name" state={state} />
      </div>
      <Input label="Email" name="email" type="email" autoComplete="email" required state={state} />
      <Input
        label="Password"
        name="password"
        type="password"
        autoComplete="new-password"
        required
        minLength={8}
        hint="At least 8 characters; not a common password."
        state={state}
      />
      <SubmitButton className="w-full" pendingText="Creating account…">
        Create account
      </SubmitButton>
    </form>
  );
}
