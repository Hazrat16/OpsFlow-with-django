"use client";

import { useActionState } from "react";

import { FormError, Input, SubmitButton, type FormState } from "@/components/ui/form";

import { login } from "../actions";

export function LoginForm({ next }: { next: string }) {
  const [state, action] = useActionState<FormState, FormData>(login, null);
  return (
    <form action={action} className="space-y-4">
      <input type="hidden" name="next" value={next} />
      <FormError state={state} />
      <Input label="Email" name="email" type="email" autoComplete="email" required state={state} />
      <Input
        label="Password"
        name="password"
        type="password"
        autoComplete="current-password"
        required
        state={state}
      />
      <SubmitButton className="w-full" pendingText="Signing in…">
        Sign in
      </SubmitButton>
    </form>
  );
}
