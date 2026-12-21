import Keycloak from "keycloak-js";

export type AuthUser = {
  subject: string;
  username: string;
  roles: string[];
  company_codes: string[];
};

const apiUrl = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const keycloak = new Keycloak({
  url: import.meta.env.VITE_KEYCLOAK_URL ?? "http://localhost:8080",
  realm: import.meta.env.VITE_KEYCLOAK_REALM ?? "sap-poc",
  clientId: import.meta.env.VITE_KEYCLOAK_CLIENT_ID ?? "sap-poc-ui",
});

export function initializeAuth(): Promise<boolean> {
  return keycloak.init({
    onLoad: "check-sso",
    pkceMethod: "S256",
    checkLoginIframe: false,
  });
}

export function signIn(): Promise<void> {
  return keycloak.login({ redirectUri: window.location.origin });
}

export function signOut(): Promise<void> {
  return keycloak.logout({ redirectUri: window.location.origin });
}

export async function authenticatedFetch(path: string): Promise<Response> {
  if (!keycloak.authenticated) {
    throw new Error("Your session has expired. Sign in again.");
  }
  await keycloak.updateToken(30);
  return fetch(`${apiUrl}${path}`, {
    headers: { Authorization: `Bearer ${keycloak.token}` },
  });
}

export async function fetchCurrentUser(): Promise<AuthUser> {
  const response = await authenticatedFetch("/api/v1/auth/me");
  if (!response.ok) throw new Error(`Could not load your profile (${response.status})`);
  return (await response.json()) as AuthUser;
}
