// The data access layer: the only place that talks to Django. Server-only,
// so the token in the cookie can't end up in a client bundle.

import "server-only";

import { cookies, headers } from "next/headers";
import { notFound, redirect } from "next/navigation";
import createClient from "openapi-fetch";

import { ACCESS_COOKIE } from "@/lib/auth/tokens";
import { API_URL } from "@/lib/config";
import { forwardedHeaders } from "@/lib/forwarding";

import { ApiError, toApiError } from "./errors";
import type { paths } from "./schema";

/** A typed client carrying the signed-in user's token (if any). */
export async function api() {
  const token = (await cookies()).get(ACCESS_COOKIE)?.value;
  return createClient<paths>({
    baseUrl: API_URL,
    headers: {
      ...forwardedHeaders(await headers()),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    cache: "no-store",
    fetch: unwrapRequest,
  });
}

/**
 * openapi-fetch calls fetch(request). In a production build, Next.js's
 * patched fetch rebuilds that Request from its body *stream*, and the body
 * never reaches Django (every POST arrived empty; dev mode was fine). So
 * pass Next a URL plus options with the body already read (F-006).
 */
export async function unwrapRequest(request: Request): Promise<Response> {
  const body = request.body ? await request.arrayBuffer() : undefined;
  return fetch(request.url, {
    method: request.method,
    headers: request.headers,
    body,
    signal: request.signal,
    cache: "no-store",
  });
}

type FetchResult<T> = { data?: T; error?: unknown; response: Response };

/**
 * For rendering: data or a navigation. 401 -> /login (session revoked),
 * 404 -> the not-found page (Django answers 404 for other tenants' data
 * too, ADR 028), anything else -> the error boundary.
 */
export async function read<T>(request: Promise<FetchResult<T>>): Promise<T> {
  const { data, error, response } = await request;
  if (response.ok) return data as T;
  if (response.status === 401) redirect("/login");
  if (response.status === 404) notFound();
  throw toApiError(response.status, error);
}

export type ActionResult<T = undefined> =
  | { ok: true; data: T }
  | { ok: false; error: { message: string; code: string; fieldErrors: Record<string, string[]> } };

/** For Server Actions: errors become a serialisable result for the form. */
export async function write<T>(request: Promise<FetchResult<T>>): Promise<ActionResult<T>> {
  let result: FetchResult<T>;
  try {
    result = await request;
  } catch {
    return failure(new ApiError(503, "unavailable", "The server can't be reached. Try again."));
  }
  const { data, error, response } = result;
  if (response.ok) return { ok: true, data: data as T };
  if (response.status === 401) redirect("/login");
  return failure(toApiError(response.status, error));
}

export function failure(error: ApiError): ActionResult<never> {
  return {
    ok: false,
    error: { message: error.message, code: error.code, fieldErrors: error.fieldErrors },
  };
}
