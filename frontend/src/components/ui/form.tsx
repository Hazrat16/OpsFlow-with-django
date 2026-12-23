"use client";

import { useFormStatus } from "react-dom";
import type { ComponentProps, ReactNode } from "react";

import type { ActionResult } from "@/lib/api/server";
import { cn } from "@/lib/cn";

import { Button } from "./button";

export type FormState = ActionResult<unknown> | null;

export function errorsFor(state: FormState, name: string): string[] {
  return state && !state.ok ? (state.error.fieldErrors[name] ?? []) : [];
}

/** The message for the whole form: a non-field error, or the summary. */
export function FormError({ state }: { state: FormState }) {
  if (!state || state.ok) return null;
  const general = state.error.fieldErrors.non_field_errors ?? [];
  const hasFieldErrors = Object.keys(state.error.fieldErrors).some((k) => k !== "non_field_errors");
  const messages = general.length ? general : hasFieldErrors ? [] : [state.error.message];
  if (!messages.length) return null;
  return (
    <div role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800 ring-1 ring-red-200">
      {messages.join(" ")}
    </div>
  );
}

const control =
  "block w-full rounded-md border-0 bg-white px-3 py-2 text-sm text-slate-900 ring-1 ring-slate-300 ring-inset placeholder:text-slate-400 focus:ring-2 focus:ring-indigo-600 aria-invalid:ring-red-400";

type FieldProps = {
  label: string;
  name: string;
  state?: FormState;
  hint?: ReactNode;
  className?: string;
};

function FieldShell({
  label,
  name,
  state = null,
  hint,
  className,
  children,
}: FieldProps & { children: (props: { id: string; invalid: boolean; describedBy?: string }) => ReactNode }) {
  const errors = errorsFor(state, name);
  const id = `field-${name}`;
  const describedBy = errors.length ? `${id}-error` : hint ? `${id}-hint` : undefined;
  return (
    <div className={cn("space-y-1", className)}>
      <label htmlFor={id} className="block text-sm font-medium text-slate-700">
        {label}
      </label>
      {children({ id, invalid: errors.length > 0, describedBy })}
      {errors.length > 0 ? (
        <p id={`${id}-error`} className="text-xs text-red-700">
          {errors.join(" ")}
        </p>
      ) : hint ? (
        <p id={`${id}-hint`} className="text-xs text-slate-500">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

export function Input({
  label,
  name,
  state,
  hint,
  className,
  ...props
}: FieldProps & Omit<ComponentProps<"input">, "name">) {
  return (
    <FieldShell label={label} name={name} state={state} hint={hint} className={className}>
      {({ id, invalid, describedBy }) => (
        <input
          id={id}
          name={name}
          aria-invalid={invalid || undefined}
          aria-describedby={describedBy}
          className={control}
          {...props}
        />
      )}
    </FieldShell>
  );
}

export function Textarea({
  label,
  name,
  state,
  hint,
  className,
  ...props
}: FieldProps & Omit<ComponentProps<"textarea">, "name">) {
  return (
    <FieldShell label={label} name={name} state={state} hint={hint} className={className}>
      {({ id, invalid, describedBy }) => (
        <textarea
          id={id}
          name={name}
          aria-invalid={invalid || undefined}
          aria-describedby={describedBy}
          className={control}
          rows={4}
          {...props}
        />
      )}
    </FieldShell>
  );
}

export function Select({
  label,
  name,
  state,
  hint,
  className,
  children,
  ...props
}: FieldProps & Omit<ComponentProps<"select">, "name">) {
  return (
    <FieldShell label={label} name={name} state={state} hint={hint} className={className}>
      {({ id, invalid, describedBy }) => (
        <select
          id={id}
          name={name}
          aria-invalid={invalid || undefined}
          aria-describedby={describedBy}
          className={control}
          {...props}
        >
          {children}
        </select>
      )}
    </FieldShell>
  );
}

/** Disabled while its form's action runs. */
export function SubmitButton({
  children,
  pendingText,
  ...props
}: ComponentProps<typeof Button> & { pendingText?: string }) {
  const { pending } = useFormStatus();
  return (
    <Button type="submit" disabled={pending || props.disabled} aria-disabled={pending} {...props}>
      {pending && pendingText ? pendingText : children}
    </Button>
  );
}
