import { env } from "./lib/env";

/** Validate configuration before accepting requests or exporting telemetry. */
export async function registerNode() {
  try {
    env();
  } catch (error) {
    const issues = (error as { issues?: { path: PropertyKey[]; message: string }[] }).issues ?? [];
    console.error("Jooya's web does not start:", issues.map((issue) => `${issue.path.join(".")} ${issue.message}`).join("; "));
    process.exit(1);
  }
  if (process.env.OTEL_EXPORTER_OTLP_ENDPOINT) {
    const { registerOTel } = await import("@vercel/otel");
    registerOTel({ serviceName: "jooya-web" });
  }
}
