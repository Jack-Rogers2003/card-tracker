import { ApiError, api } from "./client";

describe("api error parsing", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("extracts structured detail strings from FastAPI error responses", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "Rate limit exceeded. Please try again shortly." }), {
          status: 429,
          statusText: "Too Many Requests",
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(api.listCards("en", null, 10, "")).rejects.toMatchObject({
      status: 429,
      message: "Rate limit exceeded. Please try again shortly.",
    });
  });

  it("joins validation error messages from FastAPI detail arrays", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(() =>
        Promise.resolve(
          new Response(
            JSON.stringify({
              detail: [{ msg: "value is not a valid email address" }, { msg: "too short" }],
            }),
            {
              status: 422,
              statusText: "Unprocessable Entity",
              headers: { "Content-Type": "application/json" },
            },
          ),
        ),
      ),
    );

    await expect(api.auth("login", "bad", "pw")).rejects.toBeInstanceOf(ApiError);
    await expect(api.auth("login", "bad", "pw")).rejects.toMatchObject({
      status: 422,
      message: "value is not a valid email address; too short",
    });
  });
});
