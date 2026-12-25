import { expect, test } from "@playwright/test";

for (const width of [375, 1440]) {
  test(`theme applies before visible content without application scripts at ${width}px`, async ({ page, baseURL }) => {
    if (!baseURL) throw new Error("Set the product base URL");
    const origin = new URL(baseURL).origin;
    let blocked = 0;
    await page.setViewportSize({ width, height: 850 });
    await page.route("**/*", (route) => {
      const request = route.request();
      if (new URL(request.url()).origin !== origin) return route.abort();
      if (request.resourceType() === "script") {
        blocked++;
        return route.abort("blockedbyclient");
      }
      return route.continue();
    });
    for (const [choice, system, expected] of [
      ["dark", "light", "dark"],
      ["light", "dark", "light"],
      ["system", "dark", "dark"],
      ["system", "light", "light"],
    ] as const) {
      const previous = blocked;
      await page.emulateMedia({ colorScheme: system });
      await page.context().addCookies([{ name: "resana_theme", value: choice, url: origin }]);
      const response = await page.goto(expected === "light" ? "/en" : "/", { waitUntil: "domcontentloaded" });
      expect(response?.status()).toBe(200);
      await expect(page.locator("html")).toHaveAttribute("data-theme", expected);
      expect(await page.evaluate(() => {
        // Let Next stream the head without waiting on an imported client module.
        for (const child of document.body.children) {
          if (child.tagName === "SCRIPT" && child.textContent?.includes("resana_theme")) return true;
          if (child.getClientRects().length) return false;
        }
        return false;
      })).toBe(true);
      expect(blocked).toBeGreaterThan(previous);
    }
  });
}
