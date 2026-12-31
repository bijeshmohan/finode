// What the app sent to the stubbed API, for the tests.
import { waitFor } from "@testing-library/react";

import type { stubClient } from "./render";

type Fetch = ReturnType<typeof stubClient>["fetch"];

/** The requests of one kind to one path, in order. */
export function requests(fetch: Fetch, method: string, path: string): Request[] {
  return fetch.mock.calls.map(([r]) => r).filter((r) => r.method === method && new URL(r.url).pathname === path);
}

/** What the last one carried, once it was sent; nothing when it had no body. */
export async function sentTo(fetch: Fetch, method: string, path: string): Promise<unknown> {
  await waitFor(() => {
    if (requests(fetch, method, path).length === 0) throw new Error(`nothing sent: ${method} ${path}`);
  });
  const text = (await requests(fetch, method, path).at(-1)?.clone().text()) ?? "";
  return text ? JSON.parse(text) : undefined;
}
