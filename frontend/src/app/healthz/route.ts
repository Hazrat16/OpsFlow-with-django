// Liveness for the container / load balancer: the Node process answers.
// Doesn't call Django (that has its own /readyz).
export function GET() {
  return Response.json({ status: "ok" });
}
