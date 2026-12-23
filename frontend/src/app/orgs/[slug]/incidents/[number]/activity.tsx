import { LocalTime } from "@/components/ui/local-time";
import type { Comment, IncidentEvent } from "@/lib/api/types";
import { displayName } from "@/lib/people";

// The timeline (append-only events) with comment bodies shown inline.
// Event data refers to users by id; `names` maps ids from the member list
// (someone who has left shows as "a former member").

export function describe(event: IncidentEvent, names: Record<string, string>, comments: Map<string, Comment>) {
  const data = (event.data ?? {}) as Record<string, unknown>;
  const who = (id: unknown) => (typeof id === "string" ? (names[id] ?? "a former member") : "nobody");
  switch (event.kind) {
    case "triggered":
      return `triggered the incident (${String(data.severity ?? "").toUpperCase()})`;
    case "acknowledged":
      return "acknowledged";
    case "resolved":
      return "resolved";
    case "assigned":
      return data.to ? `assigned it to ${who(data.to)}` : "unassigned it";
    case "updated": {
      const changes = Object.keys((data.changes ?? {}) as object);
      return `edited the ${changes.join(", ") || "incident"}`;
    }
    case "commented":
      return comments.get(String(data.comment)) ? "commented" : "commented (deleted)";
    case "escalated":
      return data.notified
        ? `escalated to level ${String(data.level)}: paged ${who(data.notified)}`
        : `escalated to level ${String(data.level)}: nobody on call`;
    default:
      return event.kind;
  }
}

export function Activity({
  events,
  comments,
  names,
  truncated,
}: {
  events: IncidentEvent[];
  comments: Comment[];
  names: Record<string, string>;
  truncated: boolean;
}) {
  const byId = new Map(comments.map((c) => [c.id, c]));
  return (
    <ol className="space-y-3 px-4 py-3" aria-label="Activity">
      {events.map((event) => {
        const data = (event.data ?? {}) as Record<string, unknown>;
        const comment = event.kind === "commented" ? byId.get(String(data.comment)) : undefined;
        return (
          <li key={event.id} className="text-sm">
            <p className="text-slate-600">
              <span className="font-medium text-slate-900">{event.actor ? displayName(event.actor) : "OpsFlow"}</span>{" "}
              {describe(event, names, byId)} ·{" "}
              <span className="text-slate-500">
                <LocalTime iso={event.created_at} />
              </span>
            </p>
            {comment ? (
              <p className="mt-1 rounded-md bg-slate-50 px-3 py-2 whitespace-pre-wrap text-slate-800 ring-1 ring-slate-200">
                {comment.body}
              </p>
            ) : null}
          </li>
        );
      })}
      {truncated ? <li className="text-xs text-slate-500">Showing the first 100 events.</li> : null}
    </ol>
  );
}
