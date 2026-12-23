import { type NextRequest, NextResponse } from "next/server";
import { call } from "@/lib/api/raw";

/** A résumé file: the current one, or the version that went with one application. Core's signed link
 * is made at the moment of the click. */
export async function GET(request: NextRequest) {
  const application = request.nextUrl.searchParams.get("application");
  if (application && !/^[0-9a-f-]{36}$/i.test(application)) return NextResponse.json({ title: "Not found", status: 404 }, { status: 404 });
  const { data, response } = await call<{ url: string }>("GET", application ? `/v1/submissions/${application}/resume` : "/v1/resume/file");
  if (!data) return NextResponse.json({ title: "Download failed", status: response.status }, { status: response.status });
  return NextResponse.redirect(data.url, { headers: { "Cache-Control": "no-store" } });
}
