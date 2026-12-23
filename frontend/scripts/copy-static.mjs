// After `next build`: the standalone server (what the Docker image and CI
// run) serves .next/static only from inside .next/standalone, and Next.js
// leaves that copy to us.
import { cpSync } from "node:fs";

cpSync(".next/static", ".next/standalone/.next/static", { recursive: true });
