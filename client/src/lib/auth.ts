/** Login on the server: Google or guest, and the 10-minute token the Rust gateway checks. */
import { betterAuth } from "better-auth";
import { anonymous, jwt } from "better-auth/plugins";
import { Pool } from "pg";

const pool = new Pool({
  connectionString: process.env.AUTH_DATABASE_URL,
  options: "-c search_path=auth",
});

const { GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET } = process.env;

const google =
  GOOGLE_CLIENT_ID && GOOGLE_CLIENT_SECRET
    ? { clientId: GOOGLE_CLIENT_ID, clientSecret: GOOGLE_CLIENT_SECRET }
    : undefined;

export const auth = betterAuth({
  database: pool,
  advanced: { database: { generateId: "uuid" } },
  account: { encryptOAuthTokens: true },
  socialProviders: google
    ? { google: { ...google, prompt: "select_account" } }
    : {},
  user: {
    additionalFields: {
      appUserId: { type: "string", required: false, input: false },
    },
  },
  plugins: [
    anonymous({
      generateName: () => "Guest",
      onLinkAccount: async ({ anonymousUser, newUser }) => {
        await pool.query("SELECT auth.keep_guest_work($1, $2)", [
          anonymousUser.user.id,
          newUser.user.id,
        ]);
      },
    }),
    jwt({
      jwt: {
        audience: "rox-gateway",
        expirationTime: "10m",
        getSubject: ({ user }) => user.appUserId,
        definePayload: ({ user }) => ({ guest: Boolean(user.isAnonymous) }),
      },
    }),
  ],
});

export type User = typeof auth.$Infer.Session.user;
