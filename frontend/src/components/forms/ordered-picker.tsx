"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";

type Option = { id: string; name: string };

/**
 * An ordered list of people (a rotation): add, remove, move up/down.
 * Submits as repeated hidden inputs `name=<id>` in order.
 */
export function OrderedPicker({
  name,
  label,
  options,
  initial,
  errors,
}: {
  name: string;
  label: string;
  options: Option[];
  initial: string[];
  errors?: string[];
}) {
  const [ids, setIds] = useState<string[]>(initial);
  const byId = new Map(options.map((o) => [o.id, o]));
  const available = options.filter((o) => !ids.includes(o.id));
  const move = (i: number, delta: number) =>
    setIds((current) => {
      const next = [...current];
      [next[i], next[i + delta]] = [next[i + delta], next[i]];
      return next;
    });
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-medium text-slate-700">{label}</legend>
      {ids.map((id) => (
        <input key={id} type="hidden" name={name} value={id} />
      ))}
      <ol className="divide-y divide-slate-100 rounded-md ring-1 ring-slate-200">
        {ids.map((id, i) => (
          <li key={id} className="flex items-center justify-between gap-2 px-3 py-2 text-sm">
            <span>
              <span className="mr-2 font-mono text-slate-400">{i + 1}.</span>
              {byId.get(id)?.name ?? "A former member"}
            </span>
            <span className="flex gap-1">
              <Button type="button" variant="ghost" size="sm" disabled={i === 0} onClick={() => move(i, -1)} aria-label="Move up">
                ↑
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={i === ids.length - 1}
                onClick={() => move(i, 1)}
                aria-label="Move down"
              >
                ↓
              </Button>
              <Button type="button" variant="ghost" size="sm" onClick={() => setIds(ids.filter((x) => x !== id))}>
                Remove
              </Button>
            </span>
          </li>
        ))}
        {!ids.length ? <li className="px-3 py-2 text-sm text-slate-500">Nobody yet.</li> : null}
      </ol>
      {available.length ? (
        <select
          aria-label={`Add to ${label.toLowerCase()}`}
          value=""
          onChange={(e) => e.target.value && setIds([...ids, e.target.value])}
          className="rounded-md border-0 bg-white py-1.5 pr-8 pl-3 text-sm ring-1 ring-slate-300 ring-inset"
        >
          <option value="">Add a person…</option>
          {available.map((o) => (
            <option key={o.id} value={o.id}>
              {o.name}
            </option>
          ))}
        </select>
      ) : null}
      {errors?.length ? <p className="text-xs text-red-700">{errors.join(" ")}</p> : null}
    </fieldset>
  );
}
