import { afterEach, expect, it, vi } from "vitest";
import { call } from "./api/raw";
import { addQuestions, askQuestions, draftLetter } from "./mutations";

vi.mock("./api/raw", () => ({ call: vi.fn() }));
vi.mock("next-intl/server", () => ({ getTranslations: async () => (key: string) => key }));
vi.mock("@/i18n/navigation", () => ({ getPathname: vi.fn() }));
vi.mock("./actions", () => ({ settle: (value: unknown) => value }));

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetAllMocks();
});

const q = ["How many years of Python?"];

it("saves manual questions only on the applicant's dedicated route, including when it is unavailable", async () => {
  vi.stubEnv("JOOYA_AI_ENABLED", "true");
  vi.mocked(call).mockResolvedValueOnce({ response: new Response(null, { status: 404 }) });
  await addQuestions("review", q);
  expect(call).toHaveBeenCalledOnce();
  expect(call).toHaveBeenCalledWith("POST", "/v1/approvals/review/questions", { body: { questions: q }, timeout: undefined });
});

it("prevents a stale web button from starting model work when disabled", async () => {
  vi.stubEnv("JOOYA_AI_ENABLED", "false");
  await askQuestions("review", q, "en");
  await expect(draftLetter(new FormData())).resolves.toMatchObject({ ok: false, error: { status: 503 } });
  expect(call).toHaveBeenCalledOnce();
  expect(call).toHaveBeenCalledWith("POST", "/v1/approvals/review/questions", { body: { questions: q }, timeout: undefined });
});

it("keeps the selected language on an explicit suggestion", async () => {
  vi.stubEnv("JOOYA_AI_ENABLED", "true");
  await askQuestions("review", q, "fa");
  expect(call).toHaveBeenCalledOnce();
  expect(call).toHaveBeenCalledWith("POST", "/v1/approvals/review/answers", {
    body: { questions: q, language: "fa" }, timeout: expect.any(Number),
  });
});
