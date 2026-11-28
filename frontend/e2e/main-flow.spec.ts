/**
 * The main buyer flow in a real browser, against the seeded e2e database (see playwright.config.ts):
 * sign in, compare the two quotations, award one, see a second award refused with the server's reason, take the
 * order through approval and delivery with one line left uninspected, and confirm a supplier's arithmetic error.
 * The steps depend on each other, so they run in order on one page.
 */
import { expect, test, type Page } from "@playwright/test"

const EMAIL = process.env.E2E_EMAIL ?? "buyer@e2e-demo-works.com"
const PASSWORD = process.env.E2E_PASSWORD ?? "E2e-Test-Passw0rd"

test.describe.configure({ mode: "serial" })

let page: Page

test.beforeAll(async ({ browser }) => {
  page = await browser.newPage()
  page.on("dialog", (dialog) => dialog.accept())  // "needs review, award anyway?" prompts
})

test.afterAll(async () => {
  await page.close()
})

test("signs in", async () => {
  await page.goto("/login")
  await page.getByLabel("Work email").fill(EMAIL)
  await page.getByLabel("Password").fill(PASSWORD)
  await page.getByRole("button", { name: "Sign in" }).click()
  await expect(page).not.toHaveURL(/\/login/)
})

test("compares the two quotations", async () => {
  await page.goto("/comparison")
  await page.getByRole("button", { name: "Compare suppliers" }).first().click()
  await expect(page.getByRole("heading", { name: "MS plates for press line" })).toBeVisible()
  await expect(page.getByRole("row", { name: /Shree Steel/ })).toBeVisible()
  await expect(page.getByRole("row", { name: /Apex Metals/ })).toBeVisible()
})

test("awards one quotation and creates a draft purchase order", async () => {
  await page.getByRole("row", { name: /Shree Steel/ }).getByRole("button", { name: "Award" }).click()
  await expect(page).toHaveURL(/\/purchase-orders/)
  await expect(page.getByRole("button", { name: /PO-\d{4}-0001/ })).toBeVisible()
  await expect(page.getByText("Draft").first()).toBeVisible()
})

test("refuses a second award on the same request and says why", async () => {
  await page.goto("/comparison")
  await page.getByRole("button", { name: "Compare suppliers" }).first().click()
  await page.getByRole("row", { name: /Apex Metals/ }).getByRole("button", { name: "Award" }).click()
  await expect(page.getByText(/already has purchase order PO-\d{4}-0001/)).toBeVisible()
  await expect(page).not.toHaveURL(/\/purchase-orders/)
})

test("approves, sends and delivers with one line not yet inspected", async () => {
  await page.goto("/purchase-orders")
  await page.getByRole("button", { name: "Approve" }).click()
  await page.getByRole("button", { name: "Send to supplier" }).click()

  const plateRejected = page.getByLabel("Rejected at inspection, MS plate 10mm")
  const boltRejected = page.getByLabel("Rejected at inspection, Hex bolt M12")
  await expect(plateRejected).toHaveValue("")                 // blank means "not inspected", never a silent 0
  await expect(plateRejected).toHaveAttribute("placeholder", "not inspected")
  await boltRejected.fill("0")                                // inspected, nothing rejected
  await page.getByRole("button", { name: "Mark as delivered" }).click()

  await expect(page.getByText("Delivered").first()).toBeVisible()
  await expect(page.getByText("Not yet inspected")).toBeVisible()
  await expect(page.getByText("Accepted in full")).toBeVisible()
})

test("confirms a supplier's arithmetic error on the quotation", async () => {
  await page.goto("/documents")
  await page.getByRole("link", { name: "Apex Metals" }).click()
  const confirm = page.getByRole("button", { name: "It is on the document (supplier's error)" })
  await expect(confirm).toBeVisible()
  await confirm.click()
  await expect(page.getByText("Confirmed as the supplier's own error.")).toBeVisible()
})
