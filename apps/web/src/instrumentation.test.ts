import { afterEach, beforeEach, expect, it, vi } from "vitest";

const trace = vi.hoisted(() => vi.fn());
vi.mock("@vercel/otel", () => ({ registerOTel: trace }));

beforeEach(() => {
  vi.resetModules();
  vi.stubEnv("NEXT_RUNTIME", "nodejs");
  vi.stubEnv("ENVIRONMENT", "production");
  vi.stubEnv("SESSION_SECRET", undefined);
  vi.stubEnv("APP_URL", "https://jooya.example.com");
  vi.stubEnv("OIDC_ISSUER", "https://core.example.com");
  vi.stubEnv("OIDC_PUBLIC_ISSUER", undefined);
  vi.stubEnv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4318");
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
  trace.mockClear();
});

it("does not import Node startup checks into the edge runtime", async () => {
  vi.stubEnv("NEXT_RUNTIME", "edge");
  await (await import("./instrumentation")).register();
  expect(trace).not.toHaveBeenCalled();
});

it("refuses unsafe production settings before enabling tracing", async () => {
  const error = vi.spyOn(console, "error").mockImplementation(() => {});
  const exit = vi.spyOn(process, "exit").mockImplementation(() => {
    throw new Error("shutdown");
  });
  await expect((await import("./instrumentation")).register()).rejects.toThrow("shutdown");
  expect(exit).toHaveBeenCalledWith(1);
  expect(error).toHaveBeenCalledWith(expect.any(String), expect.stringContaining("SESSION_SECRET"));
  expect(trace).not.toHaveBeenCalled();
});

it("registers tracing for a configured Node deployment", async () => {
  vi.stubEnv("SESSION_SECRET", "x".repeat(48));
  await (await import("./instrumentation")).register();
  expect(trace).toHaveBeenCalledWith({ serviceName: "jooya-web" });
});
