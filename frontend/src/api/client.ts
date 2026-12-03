export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly fields: Record<string, string> = {},
    readonly body: unknown = null,
  ) {
    super(message);
  }
}

function csrfToken() {
  return document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1] ?? '';
}

/** Adds the CSRF token, and turns failures into ApiError. Status 0 means no network. */
export async function send(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set('Accept', 'application/json');
  if (init.method && init.method !== 'GET') headers.set('X-CSRFToken', csrfToken());
  let response: Response;
  try {
    response = await fetch(path, { ...init, headers, credentials: 'same-origin' });
  } catch {
    throw new ApiError('', 0);
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { error?: string; fields?: Record<string, string> } | null;
    throw new ApiError(body?.error ?? '', response.status, body?.fields, body);
  }
  return response;
}

async function json<T>(path: string, method: string, data?: unknown): Promise<T> {
  const init: RequestInit = { method };
  if (data instanceof FormData) init.body = data;
  else if (data !== undefined) {
    init.body = JSON.stringify(data);
    init.headers = { 'Content-Type': 'application/json' };
  }
  return (await send(path, init)).json() as Promise<T>;
}

export const api = {
  get: <T>(path: string) => json<T>(path, 'GET'),
  post: <T>(path: string, data?: unknown) => json<T>(path, 'POST', data),
  patch: <T>(path: string, data: unknown) => json<T>(path, 'PATCH', data),
  delete: <T>(path: string) => json<T>(path, 'DELETE'),
};
