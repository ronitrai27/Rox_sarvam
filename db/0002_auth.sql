-- Login tables, owned by Better Auth. Only auth_user can open them, and every new login gets a row in public.users.

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'auth_user') THEN
    CREATE ROLE auth_user NOLOGIN;
  END IF;
END $$;

CREATE SCHEMA auth;

CREATE TABLE auth."user" (
  "id"            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  "name"          text NOT NULL,
  "email"         text NOT NULL UNIQUE,
  "emailVerified" boolean NOT NULL,
  "image"         text,
  "createdAt"     timestamptz NOT NULL DEFAULT now(),
  "updatedAt"     timestamptz NOT NULL DEFAULT now(),
  "isAnonymous"   boolean,
  "appUserId"     uuid NOT NULL REFERENCES public.users (id)
);

CREATE TABLE auth."session" (
  "id"        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  "expiresAt" timestamptz NOT NULL,
  "token"     text NOT NULL UNIQUE,
  "createdAt" timestamptz NOT NULL DEFAULT now(),
  "updatedAt" timestamptz NOT NULL,
  "ipAddress" text,
  "userAgent" text,
  "userId"    uuid NOT NULL REFERENCES auth."user" ("id") ON DELETE CASCADE
);
CREATE INDEX ON auth."session" ("userId");

CREATE TABLE auth."account" (
  "id"                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  "accountId"             text NOT NULL,
  "providerId"            text NOT NULL,
  "userId"                uuid NOT NULL REFERENCES auth."user" ("id") ON DELETE CASCADE,
  "accessToken"           text,
  "refreshToken"          text,
  "idToken"               text,
  "accessTokenExpiresAt"  timestamptz,
  "refreshTokenExpiresAt" timestamptz,
  "scope"                 text,
  "password"              text,
  "createdAt"             timestamptz NOT NULL DEFAULT now(),
  "updatedAt"             timestamptz NOT NULL
);
CREATE INDEX ON auth."account" ("userId");

CREATE TABLE auth."verification" (
  "id"         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  "identifier" text NOT NULL,
  "value"      text NOT NULL,
  "expiresAt"  timestamptz NOT NULL,
  "createdAt"  timestamptz NOT NULL DEFAULT now(),
  "updatedAt"  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON auth."verification" ("identifier");

CREATE TABLE auth."jwks" (
  "id"         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  "publicKey"  text NOT NULL,
  "privateKey" text NOT NULL,
  "createdAt"  timestamptz NOT NULL,
  "expiresAt"  timestamptz,
  "alg"        text,
  "crv"        text
);

CREATE FUNCTION auth.create_app_user() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
BEGIN
  NEW."appUserId" := uuidv7();
  PERFORM set_config('app.user_id', NEW."appUserId"::text, true);
  INSERT INTO public.users (id, name, email)
  VALUES (NEW."appUserId", NEW."name", CASE WHEN NEW."isAnonymous" THEN NULL ELSE NEW."email" END);
  RETURN NEW;
END $$;

CREATE TRIGGER create_app_user BEFORE INSERT ON auth."user"
  FOR EACH ROW EXECUTE FUNCTION auth.create_app_user();

CREATE FUNCTION auth.keep_guest_work(guest_id uuid, account_id uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
  guest   auth."user";
  account auth."user";
BEGIN
  SELECT * INTO guest FROM auth."user" WHERE id = guest_id AND "isAnonymous" FOR UPDATE;
  SELECT * INTO account FROM auth."user" WHERE id = account_id AND "isAnonymous" IS NOT TRUE FOR UPDATE;
  IF guest.id IS NULL OR account.id IS NULL THEN
    RETURN;
  END IF;

  UPDATE auth."user" SET "appUserId" = guest."appUserId" WHERE id = account.id;

  PERFORM set_config('app.user_id', account."appUserId"::text, true);
  DELETE FROM public.users WHERE id = account."appUserId";

  PERFORM set_config('app.user_id', guest."appUserId"::text, true);
  UPDATE public.users SET name = account."name", email = account."email" WHERE id = guest."appUserId";
EXCEPTION WHEN foreign_key_violation THEN
  RAISE NOTICE 'the account already has work of its own, so it keeps that';
END $$;

REVOKE EXECUTE ON FUNCTION auth.create_app_user(), auth.keep_guest_work(uuid, uuid) FROM PUBLIC;

GRANT USAGE ON SCHEMA auth TO auth_user;
GRANT EXECUTE ON FUNCTION auth.keep_guest_work(uuid, uuid) TO auth_user;
GRANT SELECT, INSERT, UPDATE, DELETE ON auth."session", auth."account", auth."verification", auth."jwks" TO auth_user;
GRANT SELECT, INSERT, DELETE ON auth."user" TO auth_user;
GRANT UPDATE ("name", "email", "emailVerified", "image", "updatedAt", "isAnonymous") ON auth."user" TO auth_user;
