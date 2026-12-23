import { describe, expect, it } from "vitest";

import { flattenDetails, toApiError } from "../errors";

describe("flattenDetails", () => {
  it("keeps flat field errors", () => {
    expect(flattenDetails({ email: ["Taken."] })).toEqual({ email: ["Taken."] });
  });

  it("names nested errors by path (escalation rules)", () => {
    expect(
      flattenDetails({ rules: { "0": { delay_minutes: ["Too long."] } }, name: ["Required."] }),
    ).toEqual({ "rules.0.delay_minutes": ["Too long."], name: ["Required."] });
  });

  it("handles lists of objects", () => {
    expect(flattenDetails({ rules: [{}, { target_user_id: ["Not a member."] }] })).toEqual({
      "rules.1.target_user_id": ["Not a member."],
    });
  });
});

describe("toApiError", () => {
  it("reads Django's envelope", () => {
    const error = toApiError(409, {
      error: { code: "conflict", message: "Already resolved.", details: {} },
    });
    expect([error.status, error.code, error.message]).toEqual([409, "conflict", "Already resolved."]);
  });

  it("never shows a non-envelope body (an HTML error page, a stack trace)", () => {
    const error = toApiError(502, "<html>Bad gateway at 10.0.3.7</html>");
    expect(error.message).toBe("Something went wrong. Try again.");
    expect(error.code).toBe("unexpected");
  });
});
