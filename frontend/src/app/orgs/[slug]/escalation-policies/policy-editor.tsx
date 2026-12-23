"use client";

import { useActionState, useState, useTransition } from "react";

import { Button } from "@/components/ui/button";
import { errorsFor, FormError, Input, SubmitButton, type FormState } from "@/components/ui/form";

import { createPolicy, deletePolicy, updatePolicy } from "./actions";

type Option = { id: string; name: string };
export type RuleDraft = { key: string; delay_minutes: number; target: string }; // target: "user:<id>" | "schedule:<id>"
type Initial = { id: string; name: string; repeat_count: number; rules: RuleDraft[] };

let counter = 0;
const newKey = () => `rule-${++counter}`;

export function toPayload(rules: RuleDraft[]) {
  return rules.map((r) => {
    const [kind, id] = r.target.split(":");
    return {
      delay_minutes: r.delay_minutes,
      target_user_id: kind === "user" ? id : null,
      target_schedule_id: kind === "schedule" ? id : null,
    };
  });
}

export function PolicyEditor({
  slug,
  people,
  schedules,
  initial,
}: {
  slug: string;
  people: Option[];
  schedules: Option[];
  initial?: Initial;
}) {
  const save = initial ? updatePolicy.bind(null, slug, initial.id) : createPolicy.bind(null, slug);
  const [state, action] = useActionState<FormState, FormData>(save, null);
  const firstTarget = schedules[0] ? `schedule:${schedules[0].id}` : people[0] ? `user:${people[0].id}` : "";
  const [rules, setRules] = useState<RuleDraft[]>(
    initial?.rules ?? [{ key: newKey(), delay_minutes: 15, target: firstTarget }],
  );
  const update = (i: number, patch: Partial<RuleDraft>) =>
    setRules(rules.map((r, j) => (j === i ? { ...r, ...patch } : r)));

  return (
    <form action={action} className="space-y-5">
      <FormError state={state} />
      <input type="hidden" name="rules" value={JSON.stringify(toPayload(rules))} />
      <Input label="Name" name="name" required defaultValue={initial?.name} state={state} />
      <fieldset className="space-y-3">
        <legend className="text-sm font-medium text-slate-700">Levels</legend>
        <p className="text-xs text-slate-500">
          Level 1 is paged when an incident is reported. If nobody acknowledges within its delay, the next level is
          paged.
        </p>
        <ol className="space-y-3">
          {rules.map((rule, i) => {
            const rowErrors = [
              ...errorsFor(state, `rules.${i}.non_field_errors`),
              ...errorsFor(state, `rules.${i}.delay_minutes`),
              ...errorsFor(state, `rules.${i}.target_user_id`),
              ...errorsFor(state, `rules.${i}.target_schedule_id`),
            ];
            return (
              <li key={rule.key} className="rounded-md p-3 ring-1 ring-slate-200" aria-label={`Level ${i + 1}`}>
                <div className="flex flex-wrap items-end gap-3">
                  <span className="pb-2 font-mono text-sm text-slate-400">{i + 1}.</span>
                  <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
                    Page
                    <select
                      value={rule.target}
                      onChange={(e) => update(i, { target: e.target.value })}
                      className="rounded-md border-0 bg-white py-1.5 pr-8 pl-3 text-sm ring-1 ring-slate-300 ring-inset"
                    >
                      {schedules.length ? (
                        <optgroup label="Whoever is on call in">
                          {schedules.map((s) => (
                            <option key={s.id} value={`schedule:${s.id}`}>
                              {s.name}
                            </option>
                          ))}
                        </optgroup>
                      ) : null}
                      <optgroup label="A person">
                        {people.map((p) => (
                          <option key={p.id} value={`user:${p.id}`}>
                            {p.name}
                          </option>
                        ))}
                      </optgroup>
                      {/* Keep a target we can't name (someone who left, or a
                          viewer) instead of silently switching to the first option. */}
                      {![...people.map((p) => `user:${p.id}`), ...schedules.map((s) => `schedule:${s.id}`)].includes(
                        rule.target,
                      ) ? (
                        <option value={rule.target}>Unknown target (pick another)</option>
                      ) : null}
                    </select>
                  </label>
                  <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
                    then wait (minutes)
                    <input
                      type="number"
                      min={1}
                      max={1440}
                      value={rule.delay_minutes}
                      onChange={(e) => update(i, { delay_minutes: Number(e.target.value) })}
                      className="w-24 rounded-md border-0 px-3 py-1.5 text-sm ring-1 ring-slate-300 ring-inset"
                    />
                  </label>
                  <span className="ml-auto flex gap-1">
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      aria-label="Move up"
                      disabled={i === 0}
                      onClick={() => setRules(swap(rules, i, i - 1))}
                    >
                      ↑
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      aria-label="Move down"
                      disabled={i === rules.length - 1}
                      onClick={() => setRules(swap(rules, i, i + 1))}
                    >
                      ↓
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      disabled={rules.length === 1}
                      onClick={() => setRules(rules.filter((_, j) => j !== i))}
                    >
                      Remove
                    </Button>
                  </span>
                </div>
                {rowErrors.length ? <p className="mt-2 text-xs text-red-700">{rowErrors.join(" ")}</p> : null}
              </li>
            );
          })}
        </ol>
        {errorsFor(state, "rules").length ? (
          <p className="text-xs text-red-700">{errorsFor(state, "rules").join(" ")}</p>
        ) : null}
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() => setRules([...rules, { key: newKey(), delay_minutes: 15, target: firstTarget }])}
        >
          Add level
        </Button>
      </fieldset>
      <Input
        label="Repeat the whole policy"
        name="repeat_count"
        type="number"
        min={0}
        max={9}
        defaultValue={initial?.repeat_count ?? 0}
        hint="More times after the last level, if still nobody acknowledges (0–9)."
        state={state}
        className="max-w-48"
      />
      <SubmitButton pendingText="Saving…">{initial ? "Save" : "Create policy"}</SubmitButton>
    </form>
  );
}

function swap<T>(list: T[], a: number, b: number) {
  const next = [...list];
  [next[a], next[b]] = [next[b], next[a]];
  return next;
}

export function DeletePolicy({ slug, id }: { slug: string; id: string }) {
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="space-y-2">
      <Button
        variant="danger"
        disabled={pending}
        onClick={() => {
          if (!confirm("Delete this escalation policy?")) return;
          start(async () => {
            const result = await deletePolicy(slug, id);
            if (!result.ok) setError(result.error.message);
          });
        }}
      >
        Delete policy
      </Button>
      {error ? <p role="alert" className="text-sm text-red-700">{error}</p> : null}
    </div>
  );
}
