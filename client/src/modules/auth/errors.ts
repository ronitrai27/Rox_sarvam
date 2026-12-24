/** Turns Better Auth's error codes into words. */
const MESSAGES: Record<string, string> = {
  PROVIDER_NOT_FOUND:
    "Google sign in isn't set up yet. You can continue as a guest.",
  ACCESS_DENIED: "Google sign in was cancelled.",
  OFFLINE: "Can't reach ROX. Check your connection and try again.",
};

export const errorMessage = (code = "") =>
  MESSAGES[code.toUpperCase()] ?? "Something went wrong. Try again.";
