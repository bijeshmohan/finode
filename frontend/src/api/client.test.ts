import { afterEach, describe, expect, it, vi } from "vitest";

import { leaveTo } from "../hooks/leave";
import { ApiError, data, goToSignIn, makeClient } from "./client";
import { messageOf } from "./messages";
import { queryClient, retry } from "./queryClient";

vi.mock("../hooks/leave", () => ({ leaveTo: vi.fn(), reload: vi.fn() }));

function stubFetch(status: number, body: unknown) {
  const seen: Request[] = [];
  const fetch = vi.fn((input: Request) => {
    seen.push(input);
    return Promise.resolve(
      new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }),
    );
  });
  return { fetch: fetch as unknown as typeof globalThis.fetch, seen };
}

describe("the API client", () => {
  it("sends the cookie and the app header", async () => {
    const { fetch, seen } = stubFetch(200, {});
    const client = makeClient({ baseUrl: "https://api.example.com", fetch, onUnauthorized: vi.fn() });
    await client.GET("/api/profile/");
    expect(seen[0]?.credentials).toBe("include");
    expect(seen[0]?.headers.get("X-Finode")).toBe("1");
    expect(seen[0]?.url).toBe("https://api.example.com/api/profile/");
  });

  it("says which app and version asks, in the shape the server's log takes", async () => {
    const built = document.createElement("script");
    built.type = "module";
    built.setAttribute("src", "/assets/index-B1x_2y3.js");
    document.head.append(built);
    const { fetch, seen } = stubFetch(200, {});
    await makeClient({ baseUrl: "http://localhost", fetch, onUnauthorized: vi.fn() }).GET("/api/profile/");
    built.remove();
    expect(seen[0]?.headers.get("X-Finode-Client")).toBe("web/index-B1x_2y3");
  });

  it("a 401 calls onUnauthorized", async () => {
    const { fetch } = stubFetch(401, { detail: "missing authentication token" });
    const onUnauthorized = vi.fn();
    const client = makeClient({ baseUrl: "http://localhost", fetch, onUnauthorized });
    await client.GET("/api/profile/");
    expect(onUnauthorized).toHaveBeenCalledOnce();
  });

  it("a 401 from sign-in itself (a wrong password) does not leave the page", async () => {
    const { fetch } = stubFetch(401, { detail: { message: "Invalid email or password." } });
    const onUnauthorized = vi.fn();
    const client = makeClient({ baseUrl: "http://localhost", fetch, onUnauthorized });
    await client.POST("/api/auth/sign-in", { body: { email: "a@b.co", password: "x" } });
    await client.GET("/api/auth/session");
    expect(onUnauthorized).not.toHaveBeenCalled();
  });

  it("data() throws ApiError with the status and detail", async () => {
    const { fetch } = stubFetch(400, { detail: "nope" });
    const client = makeClient({ baseUrl: "http://localhost", fetch, onUnauthorized: vi.fn() });
    const failed = data(client.GET("/api/profile/"));
    await expect(failed).rejects.toBeInstanceOf(ApiError);
    await expect(failed).rejects.toMatchObject({ status: 400, detail: "nope" });
  });

  it("data() never takes a body that is not the API's own JSON as the detail (a proxy's page, a bare 500)", async () => {
    for (const [body, type] of [
      ["Internal Server Error", "text/plain"],
      ["<html><body>502 Bad Gateway</body></html>", "text/html"],
    ] as const) {
      const fetch = vi.fn(() =>
        Promise.resolve(new Response(body, { status: 502, headers: { "Content-Type": type } })),
      );
      const client = makeClient({
        baseUrl: "http://localhost",
        fetch: fetch,
        onUnauthorized: vi.fn(),
      });
      const failed = await data(client.GET("/api/profile/")).catch((e: unknown) => e);
      expect(failed).toBeInstanceOf(ApiError);
      expect((failed as ApiError).detail).toBeNull();
      expect(messageOf(failed)).toBe("Something went wrong. Please try again.");
    }
  });

  it("data() returns the body of a success", async () => {
    const { fetch } = stubFetch(200, { first_name: "Ada" });
    const client = makeClient({ baseUrl: "http://localhost", fetch, onUnauthorized: vi.fn() });
    await expect(data(client.GET("/api/profile/"))).resolves.toMatchObject({ first_name: "Ada" });
  });
});

describe("the query client", () => {
  it("is the one the app uses", () => {
    expect(queryClient.getDefaultOptions().queries?.retry).toBe(retry);
  });

  it("does not retry what the server refused", () => {
    expect(retry(0, new ApiError(404, "not found"))).toBe(false);
  });

  it("retries a server failure or a lost connection, twice", () => {
    expect(retry(0, new ApiError(503, "down"))).toBe(true);
    expect(retry(0, new TypeError("Failed to fetch"))).toBe(true);
    expect(retry(2, new TypeError("Failed to fetch"))).toBe(false);
  });
});

describe("a session that ended", () => {
  afterEach(() => {
    window.history.replaceState(null, "", "/");
    vi.mocked(leaveTo).mockClear();
  });

  it("goes to sign in, and comes back to the same place after", () => {
    window.history.replaceState(null, "", "/accounts/a1?month=2026-11#bill");
    goToSignIn();
    expect(leaveTo).toHaveBeenCalledExactlyOnceWith("/sign-in?next=%2Faccounts%2Fa1%3Fmonth%3D2026-11%23bill");
  });

  it("stays on the sign-in page when it is already there", () => {
    window.history.replaceState(null, "", "/sign-in?next=%2Ftags");
    goToSignIn();
    expect(leaveTo).not.toHaveBeenCalled();
  });
});
