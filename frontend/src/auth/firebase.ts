import { initializeApp } from "firebase/app";
import { connectAuthEmulator, getAuth } from "firebase/auth";

const env = import.meta.env;
const emulator = env.DEV && env.VITE_USE_AUTH_EMULATOR === "true";
export const authConfigured =
  emulator ||
  Boolean(
    env.VITE_FIREBASE_API_KEY &&
    env.VITE_FIREBASE_PROJECT_ID &&
    env.VITE_FIREBASE_AUTH_DOMAIN,
  );
export const auth = authConfigured
  ? getAuth(
      initializeApp({
        apiKey: env.VITE_FIREBASE_API_KEY || "demo-key",
        projectId: env.VITE_FIREBASE_PROJECT_ID || "demo-scholarly-insight",
        authDomain:
          env.VITE_FIREBASE_AUTH_DOMAIN ||
          "demo-scholarly-insight.firebaseapp.com",
      }),
    )
  : null;
if (auth && emulator)
  connectAuthEmulator(auth, "http://127.0.0.1:9099", { disableWarnings: true });
