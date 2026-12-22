import { forward } from "./proxy-helper";

export async function POST(request: Request) {
  return forward(request, "auth/password-reset/", ["email"]);
}
