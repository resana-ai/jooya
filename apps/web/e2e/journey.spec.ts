import { execFileSync } from "node:child_process";
import { expect, type Locator, type Page, test } from "@playwright/test";
import { CORE, faults, look, newPerson, submit } from "./support";

/**
 * A person finds work with Jooya on a real Core. Sending needs a verified employer: EMPLOYER_EMAIL, EMPLOYER_PASSWORD and
 * EMPLOYER_ORG name one that may publish. AI=1 also asks the model behind Core for a letter and an answer.
 * DAILY_HUNT is the command of the scheduled search (`python -m jooya_agent.hunt.daily_hunt` with the API's environment).
 */
const { EMPLOYER_EMAIL, EMPLOYER_PASSWORD, EMPLOYER_ORG, AI, DAILY_HUNT } = process.env;
const JOBS = [
  ["برنامه‌نویس پایتون", "hybrid", "پایتون، جنگو، داکر", "650000000", "850000000", "روی سرویس‌های سفارش و پرداخت یک فروشگاه اینترنتی کار می‌کنید. تیم شش نفره است و هر هفته نسخه می‌دهد."],
  ["توسعه‌دهندهٔ پایتون", "remote", "پایتون، PostgreSQL", "700000000", "900000000", "ساخت و نگهداری سامانهٔ گزارش‌گیری برای مشتریان. کار کاملاً دورکاری است و جلسهٔ روزانه کوتاه دارد."],
] as const;
const POSTING = `استخدام برنامه‌نویس پایتون در شرکت سرو دانش
محل کار: تهران، ترکیبی
حقوق: ۶۰ تا ۸۰ میلیون تومان
مهارت‌های لازم: پایتون، جنگو، PostgreSQL
رزومه را به jobs@sarvdanesh.example بفرستید.`;

let person: Page;
let employer: Page;
let opening = "";
let approval = "";
let application = "";
let run = "";

test.describe.configure({ mode: "serial" });
test.afterAll(async () => {
  await person?.context().close();
  await employer?.context().close();
});

/** Presses a button and, when it asks, confirms. */
async function press(page: Page, name: string | RegExp, scope: Page | Locator = page) {
  await scope.getByRole("button", { name }).first().click();
}
const confirm = (page: Page) => page.getByRole("alertdialog").getByRole("button").last().click();
const main = (page: Page) => page.locator("main");

test("an employer publishes openings on Resana and accepts applications from Jooya", async ({ browser }) => {
  test.skip(!EMPLOYER_EMAIL, "needs a verified employer");
  employer = await (await browser.newContext({ locale: "fa-IR" })).newPage();
  await employer.goto(`${CORE}/signin`);
  await employer.locator("#email").fill(EMPLOYER_EMAIL!);
  await employer.locator('input[type="password"]').first().fill(EMPLOYER_PASSWORD!);
  await employer.locator('form:has(input[type="password"]) button[type="submit"]').first().click();
  await employer.waitForURL((url) => !url.pathname.startsWith("/signin"));
  await employer.goto(`${CORE}/orgs/${EMPLOYER_ORG}/products`);
  const install = employer.locator(`form[action="/orgs/${EMPLOYER_ORG}/products/jooya"]`, { has: employer.locator('[value="install"]') });
  if (await install.count()) {
    await install.evaluate((node) => node.closest("details")?.setAttribute("open", ""));
    await install.locator("button").click();
    await expect(install).toHaveCount(0);
  }
  for (const [title, mode, skills, minimum, maximum, description] of JOBS) {
    await employer.goto(`${CORE}/orgs/${EMPLOYER_ORG}/jobs`);
    if (await employer.getByText(title, { exact: true }).count()) continue;
    const form = employer.locator("#vacancy");
    await form.evaluate((node) => node.closest("details")?.setAttribute("open", ""));
    await form.locator('[name="title"]').fill(title);
    await form.locator('[name="city"]').fill("تهران");
    await form.locator('[name="mode"]').selectOption(mode);
    await form.locator('[name="skills"]').fill(skills);
    await form.locator('[name="minimum"]').fill(minimum);
    await form.locator('[name="maximum"]').fill(maximum);
    await form.locator('[name="description"]').fill(description);
    await form.locator('button[type="submit"]').last().click();
    await employer.waitForURL(/job=/);
  }
});

test("a visitor reads what Jooya does", async ({ page }) => {
  await page.goto("/");
  await look(page, "start");
  await page.goto("/docs");
  await look(page, "docs");
});

test("a person says what they look for", async ({ browser }) => {
  person = await newPerson(browser, "نیلوفر احمدی", "/start");
  await look(person, "setup");
  await person.locator('[name="target_roles"]').fill("برنامه‌نویس پایتون، توسعه‌دهندهٔ پایتون");
  await person.locator('[name="cities"]').fill("تهران");
  await person.locator('[name="min_salary"]').fill("۵۰٬۰۰۰٬۰۰۰");
  await person.locator('[name="skills"]').fill("پایتون، جنگو، PostgreSQL");
  await person.locator('[name="blocked"]').fill("داده‌پرداز البرز");
  await submit(person, "target_roles");
  await person.waitForURL("**/today");
  await look(person, "today-new");
  await person.goto("/settings/facts");
  const add = person.locator("form", { has: person.locator('[name="content"]') });
  for (const [kind, text] of [
    ["experience", "سه سال برنامه‌نویس پایتون در یک شرکت فروش آنلاین"],
    ["project", "بازنویسی سرویس پرداخت با جنگو و PostgreSQL"],
    ["education", "کارشناسی مهندسی کامپیوتر، دانشگاه شیراز"],
  ] as const) {
    await add.locator('[name="category"]').selectOption(kind);
    await add.locator('[name="content"]').fill(text);
    await add.locator('button[type="submit"]').click();
    await expect(main(person).getByText(text)).toBeVisible();
  }
  await person.reload(); // without the messages of the three savings
  await look(person, "facts");
});

test("the sign-in outlives the 15-minute session", async () => {
  const session = async () => (await person.context().cookies()).find((c) => c.name === "jooya_session")?.value;
  const first = await session();
  await person.context().clearCookies({ name: "jooya_session" });
  await person.goto("/applications");
  await expect(person).toHaveURL(/\/applications$/);
  expect(await session()).toBeTruthy();
  expect(await session()).not.toBe(first);
});

test("the scheduled search leaves a list with reasons quoted from the postings", async () => {
  test.skip(!DAILY_HUNT || !EMPLOYER_EMAIL, "needs the scheduled job and published openings");
  test.setTimeout(400_000);
  // every day from midnight, so the search is due whenever this runs
  await person.goto("/settings/searches");
  await main(person).locator("summary").first().click();
  const own = person.locator("form", { has: person.locator('[name="hour"]') }).first();
  for (const day of await own.locator('[name="days"]').all()) await day.check();
  await own.locator('[name="hour"]').selectOption("0");
  await own.locator('button[type="submit"]').last().click();
  await expect(person.getByText("ذخیره شد").first()).toBeVisible();
  execFileSync("bash", ["-c", DAILY_HUNT!], { stdio: "ignore", timeout: 330_000 });
  await person.goto("/opportunities/overnight");
  await expect(person.getByRole("link", { name: JOBS[0][0] }).first()).toBeVisible();
  await expect(main(person).locator("q").first()).toBeVisible();
  await look(person, "overnight");
  await person.getByRole("link", { name: /^جزئیات/ }).first().click();
  await person.waitForURL(/\/opportunities\/searches\/[0-9a-f-]{36}$/);
  run = new URL(person.url()).pathname;
  await expect(person.getByRole("button", { name: "پس بگیر" })).toBeVisible();
  await look(person, "search-run");
});

test("a search and a rule are tried on last week before they are saved", async () => {
  await person.goto("/settings/searches");
  const search = person.locator("form", { has: person.locator('[name="target_roles"]') }).last();
  await search.locator('[name="name"]').fill("فقط دورکاری");
  await search.locator('[name="target_roles"]').fill("توسعه‌دهندهٔ پایتون");
  await search.locator('[name="hour"]').selectOption("21");
  await search.locator('[name="daily_limit"]').fill("5");
  await search.locator("details summary").click();
  await search.locator('[name="contract_types"][value="full_time"]').check();
  for (const level of ["mid", "senior"]) await search.locator(`[name="levels"][value="${level}"]`).check();
  await search.locator('[name="max_age_days"]').fill("30");
  await press(person, "امتحان روی آگهی‌های هفتهٔ گذشته", search);
  await expect(search.getByText("این فقط یک امتحان بود", { exact: false })).toBeVisible({ timeout: 60_000 });
  await look(person, "my-searches");
  await search.locator('button[type="submit"]').click();
  await expect(person.getByRole("heading", { name: "فقط دورکاری" })).toBeVisible();

  await person.goto("/settings/rules");
  const rule = person.locator("form", { has: person.locator('[name="kind"]') }).last();
  await rule.locator('[name="value"]').fill("شیفت شب");
  await press(person, "امتحان روی آگهی‌های هفتهٔ گذشته", rule);
  await expect(rule.getByText("این فقط یک امتحان بود", { exact: false })).toBeVisible({ timeout: 60_000 });
  await rule.locator('button[type="submit"]').click();
  await expect(main(person).getByText("خودتان نوشته‌اید", { exact: false })).toBeVisible();
  await look(person, "own-rules");
});

test("Jooya searches and says why an opening fits", async () => {
  await person.goto("/opportunities");
  await look(person, "opportunities-empty");
  await press(person, "جست‌وجوی جدید", main(person));
  await expect(person.getByText(/آگهی بررسی شد/).first()).toBeVisible({ timeout: 60_000 });
  // what the search did, step by step
  await person.goto("/opportunities/searches");
  await expect(person.getByText(/در فرصت‌های رسانا دنبال «.+» گشت/).first()).toBeVisible();
  await look(person, "searches");
  await person.goto("/opportunities");
  test.skip(!EMPLOYER_EMAIL, "needs published openings");
  await expect(person.getByRole("link", { name: JOBS[0][0] }).first()).toBeVisible();
  await look(person, "opportunities");
  await person.getByRole("link", { name: JOBS[0][0] }).first().click();
  await person.waitForURL(/\/opportunities\/[0-9a-f-]{36}$/);
  opening = new URL(person.url()).pathname;
  await expect(person.getByRole("list", { name: "چرا به شما می‌خورد" })).toContainText("داکر");
  await look(person, "opportunity");
});

test("the list is searched, filtered and changed several at a time, with a way back", async () => {
  test.skip(!EMPLOYER_EMAIL, "needs published openings");
  await person.goto("/opportunities");
  const row = (title: string) => main(person).getByRole("link", { name: title });
  await main(person).getByRole("searchbox").fill("پايتون"); // with the Arabic letter
  await person.waitForURL(/q=/);
  await expect(row(JOBS[1][0]).first()).toBeVisible();
  await main(person).getByLabel("هر شیوهٔ کار").selectOption("remote");
  await person.waitForURL(/mode=remote/);
  await expect(row(JOBS[0][0])).toHaveCount(0);
  await expect(row(JOBS[1][0]).first()).toBeVisible();
  await look(person, "opportunities-filtered");
  await press(person, "پاک کردن همه", main(person));
  await expect(row(JOBS[0][0]).first()).toBeVisible();
  await expect(person).toHaveURL(/\/opportunities$/);
  for (const [title] of JOBS) await main(person).getByRole("checkbox", { name: `انتخاب ${title}` }).first().check();
  await look(person, "opportunities-several");
  await press(person, "انجام بده", main(person));
  await expect(row(JOBS[0][0])).toHaveCount(0);
  await press(person, "برگرداندن");
  await expect(row(JOBS[0][0]).first()).toBeVisible();
  await expect(row(JOBS[1][0]).first()).toBeVisible();
});

test("the person says how letters are written", async () => {
  await person.goto("/settings/letters");
  await person.locator('[name="tone"]').selectOption("plain");
  await person.locator('[name="closing"]').fill("از ابتدای بهمن می‌توانم شروع کنم.");
  await look(person, "letters");
  await submit(person, "closing");
  await expect(person.getByText("ذخیره شد").first()).toBeVisible();
  await person.reload();
  await expect(person.locator('[name="tone"]')).toHaveValue("plain");
});

test("a letter waits for approval and nothing is sent before it", async () => {
  test.skip(!EMPLOYER_EMAIL, "needs published openings");
  await person.goto("/opportunities");
  await person.getByRole("link", { name: JOBS[0][0] }).first().click();
  await press(person, "آماده کردن نامه");
  await person.waitForURL(/\/approvals\/[0-9a-f-]{36}$/);
  approval = new URL(person.url()).pathname;
  await expect(person.locator('[name="letter"]')).toHaveValue(/از ابتدای بهمن می‌توانم شروع کنم/);
  await look(person, "approval");
  await person.goto("/approvals");
  await look(person, "approvals");
  await person.goto("/applications");
  await expect(person.getByText("هنوز درخواستی نیست")).toBeVisible();
  await person.goto("/today");
  await look(person, "today");
});

test("AI rewrites the letter from the person's own facts", async () => {
  test.skip(!AI || !EMPLOYER_EMAIL, "asks a real model");
  test.setTimeout(420_000);
  await person.goto(approval);
  const box = person.locator('[name="letter"]');
  const before = await box.inputValue();
  for (let attempt = 0; attempt < 3; attempt++) {
    await press(person, "بازنویسی با هوش مصنوعی");
    await expect(person.getByRole("button", { name: "بازنویسی با هوش مصنوعی" })).toBeEnabled({ timeout: 125_000 });
    if ((await box.inputValue()) !== before) break;
  }
  expect(await box.inputValue()).not.toBe(before);
  await look(person, "approval-ai");
});

test("an approved letter can be called back until its time runs out", async () => {
  test.skip(!EMPLOYER_EMAIL, "needs published openings");
  await person.goto(approval);
  await person.locator('[name="hours"]').selectOption("6");
  await press(person, "تأیید و ارسال");
  await expect(person.getByRole("alertdialog")).toContainText("نوین‌راه پارس");
  await confirm(person);
  await person.waitForURL(/\/applications\/[0-9a-f-]{36}$/);
  await expect(main(person).getByText(/ساعت مانده/)).toBeVisible();
  await look(person, "application-window");
  await person.goto("/applications");
  await look(person, "applications");
  await person.goBack();
  await press(person, "لغو درخواست");
  await confirm(person);
  await expect(person.getByText("لغو شد و فرستاده نشد")).toBeVisible();
  await look(person, "application-cancelled");
});

test("an approved application reaches the employer", async () => {
  test.skip(!EMPLOYER_EMAIL, "needs published openings");
  test.setTimeout(240_000);
  await person.goto("/opportunities");
  await person.getByRole("link", { name: JOBS[1][0] }).first().click();
  await press(person, "آماده کردن نامه");
  await person.waitForURL(/\/approvals\/[0-9a-f-]{36}$/);
  // a question of the employer's form: the person's own answer goes with the letter
  await person.locator('[name="questions"]').fill("از چه زمانی می‌توانید شروع کنید؟");
  await press(person, "پیشنهاد پاسخ");
  const answer = person.getByLabel("از چه زمانی می‌توانید شروع کنید؟");
  await expect(answer).toBeVisible({ timeout: 125_000 });
  await answer.fill("از ابتدای بهمن.");
  await person.getByLabel("همراه نامه فرستاده شود").check();
  await look(person, "approval-answers");
  await press(person, "تأیید و ارسال");
  await expect(person.getByRole("alertdialog")).toContainText("۱ پاسخ");
  await confirm(person);
  await person.waitForURL(/\/applications\/[0-9a-f-]{36}$/);
  application = new URL(person.url()).pathname;
  await expect(person.getByRole("paragraph").filter({ hasText: "از ابتدای بهمن." }).first()).toBeAttached();
  await expect(person.getByText(/به دست .* رسید/)).toBeVisible({ timeout: 40_000 });
  await look(person, "application-sent");
  await employer.goto(`${CORE}/orgs/${EMPLOYER_ORG}/jobs`);
  await employer.getByRole("link", { name: JOBS[1][0] }).first().click();
  await expect(employer.getByText("نیلوفر احمدی").first()).toBeAttached();
});

test("a résumé link that is not theirs opens no file", async () => {
  await person.goto("/import/hof_00000000000000000000000000");
  await expect(person.getByText(/این رزومه دیگر در دسترس نیست|دریافت رزومه هنوز فعال نیست/)).toBeVisible();
  await look(person, "import");
});

test("an employer who is not on Resana: the person sends the letter", async () => {
  await person.goto("/opportunities");
  await person.getByText("بررسی آگهی از سایت‌های دیگر").click();
  await person.locator('[name="posting"]').fill(POSTING);
  await submit(person, "posting");
  await person.waitForURL(/\/opportunities\/[0-9a-f-]{36}$/, { timeout: 60_000 });
  await expect(person.getByText("این کارفرما در رسانا نیست")).toBeVisible();
  await look(person, "opportunity-outside");
  await press(person, "آماده کردن نامه");
  await person.waitForURL(/\/approvals\/[0-9a-f-]{36}$/);
  await press(person, "تأیید");
  await expect(person.getByRole("alertdialog")).toContainText("جویا چیزی نمی‌فرستد");
  await confirm(person);
  await person.waitForURL(/\/applications\/[0-9a-f-]{36}$/);
  await expect(person.getByText("jobs@sarvdanesh.example").first()).toBeVisible();
  await look(person, "application-yourself");
  await press(person, "فرستادم");
  await confirm(person);
  await expect(person.getByText("خودتان فرستادید")).toBeVisible();
});

test("the chat takes orders and answers questions", async () => {
  test.setTimeout(240_000);
  await person.goto("/chat");
  const log = person.getByRole("log");
  await press(person, "جست‌وجوی جدید");
  await expect(log.getByText("جویا:", { exact: true })).toHaveCount(1, { timeout: 60_000 });
  if (AI) {
    await press(person, "کدام فرصت بیشتر به من می‌خورد؟");
    await expect(log.getByText("هوش مصنوعی نوشته است").first()).toBeVisible({ timeout: 125_000 });
  }
  await look(person, "chat");
});

test("one button stops everything and only the person starts it again", async () => {
  await person.goto("/today");
  await press(person, "توقف جویا");
  await expect(person.getByRole("dialog")).toBeVisible();
  await look(person, "stop");
  await person.getByRole("dialog").getByRole("button", { name: "همین حالا متوقف کن" }).click();
  await expect(person.getByText("جویا متوقف است").first()).toBeVisible();
  await expect(main(person).getByRole("button", { name: "جست‌وجوی جدید" })).toBeDisabled();
  await look(person, "stopped");
  await press(person, "راه‌اندازی دوباره");
  await confirm(person);
  await expect(person.getByText("جویا متوقف است")).toHaveCount(0);
});

test("the rules can be changed", async () => {
  await person.goto("/settings");
  await look(person, "criteria");
  await person.locator('[name="min_match_score"]').fill("60");
  await submit(person, "min_match_score");
  await expect(person.getByText("ذخیره شد").first()).toBeVisible();
  await person.goto("/settings/permission");
  await person.locator('[name="autonomy_level"][value="autonomous_within_limits"]').check();
  await person.locator('[name="daily_cap"]').fill("5");
  await submit(person, "daily_cap");
  await expect(person.getByText("ذخیره شد").first()).toBeVisible();
  await person.reload();
  await expect(person.locator('[name="daily_cap"]')).toHaveValue("۵");
  await look(person, "permission");
  await person.goto("/settings/employers");
  await person.locator('[name="employer_name"]').fill("راهکار سپهر");
  await person.locator('[name="domains"]').fill("sepehr.example");
  await person.locator('[name="is_current_employer"]').check();
  await submit(person, "employer_name");
  await expect(main(person).getByText("راهکار سپهر")).toBeVisible();
  await look(person, "employers");
  await press(person, "رفع مسدودی داده‌پرداز البرز");
  await confirm(person);
  await expect(main(person).getByText("داده‌پرداز البرز")).toHaveCount(0);
  await person.goto("/reports");
  await look(person, "reports");
});

test("every page works in English, on a phone and in light mode", async ({ browser }) => {
  test.setTimeout(480_000);
  const storageState = await person.context().storageState();
  const pages: [string, string][] = [
    ["start", "/"],
    ["docs", "/docs"],
    ["today", "/today"],
    ["opportunities", "/opportunities"],
    ["searches", "/opportunities/searches"],
    ["approvals", "/approvals"],
    ["applications", "/applications"],
    ["chat", "/chat"],
    ["reports", "/reports"],
    ["criteria", "/settings"],
    ["facts", "/settings/facts"],
    ["letters", "/settings/letters"],
    ["my-searches", "/settings/searches"],
    ["own-rules", "/settings/rules"],
    ["overnight", "/opportunities/overnight"],
    ["permission", "/settings/permission"],
    ["employers", "/settings/employers"],
    ["account", "/account"],
  ];
  if (opening) pages.push(["opportunity", opening]);
  if (run) pages.push(["search-run", run]);
  if (application) pages.push(["application-sent", application]);
  for (const mode of ["en", "mobile", "light"] as const) {
    const context = await browser.newContext({
      storageState,
      viewport: mode === "mobile" ? { width: 390, height: 844 } : { width: 1440, height: 900 },
      locale: mode === "en" ? "en-US" : "fa-IR",
      timezoneId: "Asia/Tehran",
    });
    const page = await context.newPage();
    page.on("pageerror", (error) => faults.push(`${mode}: script error ${error.message}`));
    if (mode === "light") {
      await page.goto("/today");
      await page.locator("header button[aria-haspopup=menu]:has(.lucide-moon)").first().click();
      await page.getByRole("menuitemradio").first().click();
      await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
    }
    for (const [name, path] of pages) {
      await page.goto(mode === "en" ? `/en${path === "/" ? "" : path}` : path);
      await look(page, `${mode}-${name}`);
    }
    await context.close();
  }
});

test("a new person can answer the first questions in the chat", async ({ browser }) => {
  const newcomer = await newPerson(browser, "کاوه مرادی", "/chat");
  await press(newcomer, "شروع کنیم");
  await expect(newcomer.getByRole("log").getByText("جویا:", { exact: true })).toHaveCount(1, { timeout: 30_000 });
  await look(newcomer, "chat-new");
  await newcomer.context().close();
});

test("the person takes their data out and deletes it", async () => {
  await person.goto("/account");
  await look(person, "account");
  const file = await person.request.get("/api/export");
  expect(file.status()).toBe(200);
  expect(await file.text()).toContain("کارشناسی مهندسی کامپیوتر");
  await press(person, "پاک کردن اطلاعات من");
  await confirm(person);
  await expect(person.getByText("اطلاعات شما پاک شد")).toBeVisible();
  await person.goto("/today");
  await person.waitForURL("**/start");
});

test("no page seen above has an accessibility fault, a script error or sideways scrolling", () => {
  expect(faults).toEqual([]);
});
