// Base URL for the backend API.
// - Empty (default): requests go to the same origin, e.g. "/api/health".
//   In development the Vite proxy forwards them to FastAPI; in production a
//   reverse proxy (e.g. Nginx) should route /api to the backend.
// - Set VITE_API_BASE_URL when the API lives on a different host,
//   e.g. "https://api.example.com".
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

export type HealthResponse = {
  status: string
  service: string
  version: string
  environment: string
}

export async function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch(`${API_BASE_URL}/api/health`, { signal })
  if (!response.ok) {
    throw new Error(`Health check failed with HTTP ${response.status}`)
  }
  return response.json() as Promise<HealthResponse>
}
