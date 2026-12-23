/** An unsigned JWT with the given exp: enough for code that only reads exp. */
export function fakeJwt(exp: number) {
  const part = (o: object) => Buffer.from(JSON.stringify(o)).toString("base64url");
  return `${part({ alg: "HS256" })}.${part({ exp, user_id: "u" })}.signature`;
}
