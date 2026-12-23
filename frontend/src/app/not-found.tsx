import Link from "next/link";

export default function NotFound() {
  return (
    <main className="flex min-h-[60vh] flex-col items-center justify-center gap-2 text-center">
      <p className="text-sm font-semibold text-indigo-700">404</p>
      <h1 className="text-xl font-semibold">Not found</h1>
      <p className="text-sm text-slate-600">It doesn&apos;t exist, or you don&apos;t have access to it.</p>
      <Link href="/orgs" className="mt-2 text-sm font-medium text-indigo-700 hover:underline">
        Your organizations
      </Link>
    </main>
  );
}
