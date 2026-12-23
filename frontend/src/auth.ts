import Keycloak from "keycloak-js";

export type AuthUser = {
  subject: string;
  username: string;
  roles: string[];
  company_codes: string[];
};

type ViteEnvironment = {
  VITE_API_URL?: string;
  VITE_KEYCLOAK_URL?: string;
  VITE_KEYCLOAK_REALM?: string;
  VITE_KEYCLOAK_CLIENT_ID?: string;
};

const env = (import.meta as ImportMeta & { env: ViteEnvironment }).env;
const apiUrl = env.VITE_API_URL ?? "http://localhost:8000";
const keycloak = new Keycloak({
  url: env.VITE_KEYCLOAK_URL ?? "http://localhost:8080",
  realm: env.VITE_KEYCLOAK_REALM ?? "sap-poc",
  clientId: env.VITE_KEYCLOAK_CLIENT_ID ?? "sap-poc-ui",
});

let initialization: Promise<boolean> | undefined;

export function initializeAuth(): Promise<boolean> {
  if (!initialization) {
    initialization = keycloak.init({
      onLoad: "check-sso",
      pkceMethod: "S256",
      checkLoginIframe: false,
    });
  }
  return initialization;
}

export function signIn(): Promise<void> {
  return keycloak.login({ redirectUri: window.location.origin });
}

export function signOut(): Promise<void> {
  return keycloak.logout({ redirectUri: window.location.origin });
}

export async function authenticatedFetch(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
  if (!keycloak.authenticated) {
    throw new Error("Your session has expired. Sign in again.");
  }
  await keycloak.updateToken(30);
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${keycloak.token}`);
  return fetch(`${apiUrl}${path}`, {
    ...init,
    headers,
  });
}

export async function fetchCurrentUser(): Promise<AuthUser> {
  const response = await authenticatedFetch("/api/v1/auth/me");
  if (!response.ok) throw new Error(`Could not load your profile (${response.status})`);
  return (await response.json()) as AuthUser;
}
