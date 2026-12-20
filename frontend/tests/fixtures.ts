import { test as base, expect } from "@playwright/test"

export type { Page } from "@playwright/test"
export { expect }

export const test = base.extend({
  page: async ({ page }, use) => {
    await page.addInitScript(() => {
      localStorage.setItem("rooz-language", "en")
    })
    await use(page)
  },
})
