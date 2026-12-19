import { forward } from "../proxy-helper";

export async function POST(request: Request) {
  return forward(request, "auth/password-reset/confirm/", ["uid", "token", "new_password"]);
}
