// Django's error envelope (backend/apps/core/exceptions.py):
//   {"error": {"code": "validation_error", "message": "...", "details": {...}}}
// details holds field errors as lists, nested for nested serializers:
//   {"rules": {"0": {"delay_minutes": ["..."]}}}

export type FieldErrors = Record<string, string[]>;

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly fieldErrors: FieldErrors = {},
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** {"rules": {"0": {"delay_minutes": ["x"]}}} -> {"rules.0.delay_minutes": ["x"]} */
export function flattenDetails(details: unknown, prefix = ""): FieldErrors {
  const out: FieldErrors = {};
  if (Array.isArray(details)) {
    const messages = details.filter((d): d is string => typeof d === "string");
    if (messages.length) out[prefix || "non_field_errors"] = messages;
    details.forEach((item, i) => {
      if (item && typeof item === "object") {
        Object.assign(out, flattenDetails(item, prefix ? `${prefix}.${i}` : String(i)));
      }
    });
    return out;
  }
  if (details && typeof details === "object") {
    for (const [key, value] of Object.entries(details)) {
      Object.assign(out, flattenDetails(value, prefix ? `${prefix}.${key}` : key));
    }
    return out;
  }
  if (typeof details === "string") out[prefix || "non_field_errors"] = [details];
  return out;
}

export function toApiError(status: number, body: unknown): ApiError {
  const error =
    body && typeof body === "object" && "error" in body
      ? (body as { error: { code?: unknown; message?: unknown; details?: unknown } }).error
      : null;
  if (!error) {
    // Not Django's envelope: a proxy error page, a 500, the network.
    return new ApiError(status, "unexpected", "Something went wrong. Try again.");
  }
  return new ApiError(
    status,
    typeof error.code === "string" ? error.code : "unexpected",
    typeof error.message === "string" ? error.message : "Something went wrong.",
    flattenDetails(error.details ?? {}),
  );
}
