"use client";

// Rendering failed (Django down, a 5xx, a bug). The message stays generic:
// in production Next.js replaces server error messages with a digest anyway.
export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <main className="flex min-h-[60vh] flex-col items-center justify-center gap-3 text-center">
      <h1 className="text-xl font-semibold">Something went wrong</h1>
      <p className="text-sm text-slate-600">Try again in a moment.</p>
      {error.digest ? <p className="font-mono text-xs text-slate-400">Reference: {error.digest}</p> : null}
      <button
        onClick={reset}
        className="rounded-md bg-indigo-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-indigo-700"
      >
        Try again
      </button>
    </main>
  );
}
