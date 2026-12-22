const apiBase = import.meta.env.VITE_API_URL ?? ""

export class ApiRequestError extends Error {
  constructor(public readonly status: number) {
    super(`Request failed with status ${status}`)
    this.name = "ApiRequestError"
  }
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const token = localStorage.getItem("access_token")
  const response = await fetch(`${apiBase}/api/v1${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init.headers,
    },
  })

  if (!response.ok) {
    if (response.status === 401) {
      localStorage.removeItem("access_token")
      window.location.assign("/login")
    }
    throw new ApiRequestError(response.status)
  }
  return response.json() as Promise<T>
}

export interface AccountSummary {
  id: string
  name: string
  plan_id: string
  role: "owner" | "member"
  created_at: string
}

export interface StoreSummary {
  id: string
  account_id: string
  name: string
  domain: string
  platform: string
  crawl_approved_at: string | null
  created_at: string
}

export interface Collection<T> {
  data: T[]
  count: number
}
