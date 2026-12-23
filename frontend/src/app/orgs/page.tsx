import type { Metadata } from "next";
import Link from "next/link";

import { Card, CardHeader, EmptyState } from "@/components/ui/misc";
import { UserMenu } from "@/components/shell/user-menu";
import { getMe } from "@/lib/session";

import { CreateOrgForm } from "./create-org-form";

export const metadata: Metadata = { title: "Organizations" };

export default async function OrgsPage() {
  const me = await getMe();
  return (
    <main className="mx-auto max-w-2xl px-4 py-10">
      <div className="mb-8 flex items-center justify-between">
        <p className="text-xl font-bold tracking-tight text-indigo-700">OpsFlow</p>
        <UserMenu email={me.email} />
      </div>
      <Card className="mb-6">
        <CardHeader title="Your organizations" />
        {me.organizations.length ? (
          <ul className="divide-y divide-slate-200">
            {me.organizations.map((org) => (
              <li key={org.id}>
                <Link
                  href={`/orgs/${org.slug}/incidents`}
                  className="flex items-center justify-between px-4 py-3 hover:bg-slate-50"
                >
                  <span className="font-medium text-slate-900">{org.name}</span>
                  <span className="text-xs text-slate-500 capitalize">{org.role}</span>
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState title="You're not in an organization yet.">
            Create one below, or open the invitation link a teammate sent you.
          </EmptyState>
        )}
      </Card>
      <Card>
        <CardHeader title="Create an organization" />
        <div className="p-4">
          <CreateOrgForm />
        </div>
      </Card>
    </main>
  );
}
