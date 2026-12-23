import type { Metadata } from "next";
import Link from "next/link";

import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Sign in" };

export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  const { next } = await searchParams;
  const nextPath = typeof next === "string" ? next : "";
  return (
    <>
      <h1 className="mb-6 text-lg font-semibold">Sign in</h1>
      <LoginForm next={nextPath} />
      <p className="mt-6 text-center text-sm text-slate-600">
        No account?{" "}
        <Link
          href={nextPath ? `/register?next=${encodeURIComponent(nextPath)}` : "/register"}
          className="font-medium text-indigo-700 hover:underline"
        >
          Create one
        </Link>
      </p>
    </>
  );
}
