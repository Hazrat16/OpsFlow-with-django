"use server";

import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";

import { toApiError } from "@/lib/api/errors";
import { failure, type ActionResult } from "@/lib/api/server";
import { ACCESS_COOKIE, REFRESH_COOKIE, cookieOptions, safeNextPath, type TokenPair } from "@/lib/auth/tokens";
import { API_URL } from "@/lib/config";
import { forwardedHeaders } from "@/lib/forwarding";

// Login and register call Django with plain fetch: there's no token yet.

async function post(path: string, body: unknown) {
  return fetch(`${API_URL}${path}`, {
    method: "POST",
    // The client's IP, so Django's login throttle counts per person (F-005).
    headers: { "Content-Type": "application/json", ...forwardedHeaders(await headers()) },
    body: JSON.stringify(body),
    cache: "no-store",
  });
}

async function startSession(email: string, password: string): Promise<ActionResult> {
  let response: Response;
  try {
    response = await post("/api/v1/auth/token/", { email, password });
  } catch {
    return failure(toApiError(503, null));
  }
  if (!response.ok) {
    const error = toApiError(response.status, await response.json().catch(() => null));
    // Same message whether the email exists or not (no account probing).
    if (response.status === 401) error.message = "Email or password is incorrect.";
    return failure(error);
  }
  const tokens = (await response.json()) as TokenPair;
  const jar = await cookies();
  jar.set(ACCESS_COOKIE, tokens.access, cookieOptions(tokens.access));
  jar.set(REFRESH_COOKIE, tokens.refresh, cookieOptions(tokens.refresh));
  return { ok: true, data: undefined };
}

export async function login(_: unknown, form: FormData): Promise<ActionResult> {
  const email = String(form.get("email") ?? "");
  const password = String(form.get("password") ?? "");
  const result = await startSession(email, password);
  if (!result.ok) return result;
  redirect(safeNextPath(String(form.get("next") ?? "")));
}

export async function register(_: unknown, form: FormData): Promise<ActionResult> {
  const body = {
    email: String(form.get("email") ?? ""),
    password: String(form.get("password") ?? ""),
    first_name: String(form.get("first_name") ?? ""),
    last_name: String(form.get("last_name") ?? ""),
  };
  let response: Response;
  try {
    response = await post("/api/v1/auth/register/", body);
  } catch {
    return failure(toApiError(503, null));
  }
  if (!response.ok) {
    return failure(toApiError(response.status, await response.json().catch(() => null)));
  }
  const result = await startSession(body.email, body.password);
  if (!result.ok) return result;
  redirect(safeNextPath(String(form.get("next") ?? "")));
}

export async function logout() {
  const jar = await cookies();
  const refresh = jar.get(REFRESH_COOKIE)?.value;
  const access = jar.get(ACCESS_COOKIE)?.value;
  if (refresh && access) {
    // Blacklist the refresh token, so a copy of the cookie is worthless too.
    await fetch(`${API_URL}/api/v1/auth/logout/`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${access}`,
        ...forwardedHeaders(await headers()),
      },
      body: JSON.stringify({ refresh }),
      cache: "no-store",
    }).catch(() => undefined); // logging out locally still works if Django is down
  }
  jar.delete(ACCESS_COOKIE);
  jar.delete(REFRESH_COOKIE);
  redirect("/login");
}
