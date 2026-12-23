"use client";

import Link from "next/link";
import { useEffect, useState, useTransition } from "react";

import { Button } from "@/components/ui/button";
import type { FormState } from "@/components/ui/form";

import { acceptInvitation } from "../../orgs/actions";

// The email links to /invitations/accept#token=...: a fragment never reaches
// any server or log. We keep it in sessionStorage (this tab only) while the
// user signs in or registers, and remove it from the address bar.
const KEY = "opsflow.invitation";

function readToken(): string | null {
  const fromHash = new URLSearchParams(window.location.hash.slice(1)).get("token");
  if (fromHash) {
    sessionStorage.setItem(KEY, fromHash);
    history.replaceState(null, "", window.location.pathname);
    return fromHash;
  }
  return sessionStorage.getItem(KEY);
}

export function AcceptInvitation({ signedIn }: { signedIn: boolean }) {
  const [token, setToken] = useState<string | null | undefined>(undefined);
  const [result, setResult] = useState<FormState>(null);
  const [pending, startTransition] = useTransition();

  // eslint-disable-next-line react-hooks/set-state-in-effect -- reads browser-only state once
  useEffect(() => setToken(readToken()), []);

  if (token === undefined) return <p className="text-sm text-slate-500">Loading…</p>;
  if (!token) {
    return (
      <p className="text-sm text-slate-600">
        This link has no invitation in it. Open the link from your invitation email again.
      </p>
    );
  }
  if (!signedIn) {
    const next = encodeURIComponent("/invitations/accept");
    return (
      <div className="space-y-4 text-sm text-slate-600">
        <p>Sign in with the email address the invitation was sent to, or create an account with it.</p>
        <div className="flex gap-3">
          <Link href={`/login?next=${next}`} className="font-medium text-indigo-700 hover:underline">
            Sign in
          </Link>
          <Link href={`/register?next=${next}`} className="font-medium text-indigo-700 hover:underline">
            Create account
          </Link>
        </div>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      {result && !result.ok ? (
        <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
          {result.error.code === "gone"
            ? "This invitation has expired. Ask for a new one."
            : result.error.message}
        </p>
      ) : null}
      <Button
        disabled={pending}
        onClick={() =>
          startTransition(async () => {
            // Success redirects (nothing after the await runs), so forget the
            // token first and put it back only if trying again could work.
            sessionStorage.removeItem(KEY);
            const outcome = await acceptInvitation(token);
            setResult(outcome);
            if (!outcome.ok && outcome.error.code !== "gone") sessionStorage.setItem(KEY, token);
          })
        }
      >
        {pending ? "Joining…" : "Accept invitation"}
      </Button>
    </div>
  );
}
