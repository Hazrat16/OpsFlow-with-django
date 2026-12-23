"use client";

import { useTransition } from "react";

import { Button } from "@/components/ui/button";

import { markAllRead, markRead } from "./actions";

export function MarkRead({ slug, id }: { slug: string; id: string }) {
  const [pending, start] = useTransition();
  return (
    <Button variant="ghost" size="sm" disabled={pending} onClick={() => start(async () => void (await markRead(slug, id)))}>
      Mark read
    </Button>
  );
}

export function MarkAllRead({ slug }: { slug: string }) {
  const [pending, start] = useTransition();
  return (
    <Button variant="secondary" disabled={pending} onClick={() => start(async () => void (await markAllRead(slug)))}>
      Mark all read
    </Button>
  );
}
