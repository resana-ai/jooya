import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { POST } from "./route";

describe("voice input", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("does not read or forward audio while AI is disabled", async () => {
    vi.stubEnv("JOOYA_AI_ENABLED", "false");
    const request = new NextRequest("https://app.example.com/api/voice", { method: "POST" });
    const read = vi.spyOn(request, "formData");
    const fetcher = vi.fn();
    vi.stubGlobal("fetch", fetcher);
    const response = await POST(request);
    expect(response.status).toBe(503);
    expect((await response.json()).code).toBe("ai-disabled");
    expect(read).not.toHaveBeenCalled();
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("rejects an invalid Origin safely", async () => {
    const request = new NextRequest("https://app.example.com/api/voice", {
      method: "POST", headers: { origin: "null", host: "app.example.com" },
    });
    expect((await POST(request)).status).toBe(403);
  });
});
