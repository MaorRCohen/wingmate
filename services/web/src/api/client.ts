// One place that talks to the API. Same origin: the session is an httpOnly cookie the browser sends
// by itself, so nothing here handles a token. Every error the API sends is the standard body
// {"error": {"code", "message", "request_id"}}; it becomes an ApiError.

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly serverMessage: string;

  constructor(status: number, code: string, serverMessage: string) {
    super(serverMessage || code);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.serverMessage = serverMessage;
  }
}

/** The code for a request that never reached the server. */
export const NETWORK_ERROR = "network";

type ErrorBody = { error?: { code?: unknown; message?: unknown } };

export async function request<T>(
  path: string,
  options: { method?: "GET" | "POST" | "PATCH" | "DELETE"; body?: unknown } = {},
): Promise<T> {
  const { method = "GET", body } = options;
  let response: Response;
  try {
    response = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, NETWORK_ERROR, "");
  }

  if (response.ok) {
    if (response.status === 204) {
      return undefined as T;
    }
    return (await response.json()) as T;
  }

  const payload = (await response.json().catch(() => undefined)) as ErrorBody | undefined;
  const code = typeof payload?.error?.code === "string" ? payload.error.code : "http_error";
  const message = typeof payload?.error?.message === "string" ? payload.error.message : "";
  throw new ApiError(response.status, code, message);
}
