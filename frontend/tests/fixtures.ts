import { expect, test as base } from "@playwright/test"

export { expect }
export type { Page } from "@playwright/test"

export const test = base.extend({
  page: async ({ page }, use) => {
    await page.addInitScript(() => {
      localStorage.setItem("rooz-language", "en")
    })
    await use(page)
  },
})
