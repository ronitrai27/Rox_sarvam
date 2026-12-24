/** Login in the browser. `authClient.token()` gives the token to send to the Rust gateway. */
import { anonymousClient, jwtClient } from "better-auth/client/plugins";
import { createAuthClient } from "better-auth/react";

export const authClient = createAuthClient({
  plugins: [anonymousClient(), jwtClient()],
});
