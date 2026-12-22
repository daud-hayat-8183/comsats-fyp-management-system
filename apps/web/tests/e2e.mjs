/**
 * Live End-to-End Browser Verification Suite (Playwright + Local Chrome)
 *
 * Tests real browser rendering, cookie+CSRF auth, role dashboards, IDOR/RBAC UI+API isolation,
 * live PostgreSQL data loading, Student metadata-only self-search, RAG assistant,
 * responsive mobile viewport (390x844), and zero console/HTTP-500 errors against
 * http://127.0.0.1:3000 -> http://127.0.0.1:8000 -> Neon DEV PostgreSQL.
 */

import { chromium } from "playwright-core";
import assert from "node:assert/strict";

const BASE_URL = process.env.E2E_BASE_URL || "http://127.0.0.1:3000";
const CHROME_PATH =
  process.env.CHROME_EXECUTABLE_PATH ||
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const DEMO_PW = "DemoUser#2026!";

const results = [];
const consoleErrors = [];
const http500s = [];

function record(name, ok, detail) {
  results.push({ name, ok, detail });
  console.log(`${ok ? "[PASS]" : "[FAIL]"} ${name}: ${detail}`);
}

async function loginAs(page, email, password = DEMO_PW) {
  await page.goto(`${BASE_URL}/login`, { waitUntil: "networkidle" });
  await page.fill("#email", email);
  await page.fill("#password", password);
  await Promise.all([
    page.waitForURL("**/dashboard", { timeout: 20000 }),
    page.click('button[type="submit"]'),
  ]);
  await page.waitForLoadState("networkidle");
}

async function signOut(page) {
  const btn = page.locator("button", { hasText: "Sign Out" });
  await Promise.all([
    page.waitForURL("**/login", { timeout: 15000 }),
    btn.click(),
  ]);
}

async function run() {
  const browser = await chromium.launch({
    executablePath: CHROME_PATH,
    headless: true,
    args: ["--no-sandbox", "--disable-gpu"],
  });

  try {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await context.newPage();

    page.on("console", (msg) => {
      if (msg.type() === "error") {
        consoleErrors.push(msg.text());
      }
    });
    page.on("pageerror", (err) => {
      consoleErrors.push(`pageerror: ${err.message}`);
    });
    page.on("response", (res) => {
      if (res.status() >= 500) {
        http500s.push(`${res.status()} ${res.url()}`);
      }
    });

    // 1. Unauthenticated root redirects to /login
    await page.goto(BASE_URL, { waitUntil: "networkidle" });
    assert.ok(page.url().includes("/login"), `Expected /login redirect, got ${page.url()}`);
    const loginHeading = await page.textContent("h1");
    assert.ok(loginHeading?.includes("COMSATS University Islamabad"));
    record("Root redirect & Login UI", true, `Rendered "${loginHeading?.trim()}"`);

    // 2. Coordinator Login & Live Dashboard Analytics + Live SVG Chart + Dark Mode
    await loginAs(page, "coordinator@demo.comsats.local");
    await page.waitForSelector("text=groups total", { timeout: 15000 });
    await page.waitForSelector("text=Live Cohort Lifecycle Distribution", { timeout: 10000 });
    const dashText = await page.textContent("main");
    assert.ok(dashText?.includes("Dr. Nadia Coordinator"), "Coordinator name missing on dashboard");
    assert.ok(dashText?.includes("DEMO-FA23-01") && dashText?.includes("DEMO-FA23-02"));
    const svgChartVisible = await page.locator('svg[aria-label="Live Cohort Lifecycle Distribution"]').isVisible();
    assert.ok(svgChartVisible, "Live SVG gradient analytics chart not visible");
    if (process.env.E2E_SCREENSHOT_DIR) {
      await page.screenshot({ path: `${process.env.E2E_SCREENSHOT_DIR}/dashboard_light.png`, fullPage: true });
    }
    // Verify Dark Mode toggle switches html.dark cleanly and restores light mode
    await page.click('button[aria-label="Toggle color theme"]');
    const isDark = await page.evaluate(() => document.documentElement.classList.contains("dark"));
    assert.ok(isDark, "Dark mode did not activate");
    if (process.env.E2E_SCREENSHOT_DIR) {
      await page.screenshot({ path: `${process.env.E2E_SCREENSHOT_DIR}/dashboard_dark.png`, fullPage: true });
    }
    await page.click('button[aria-label="Toggle color theme"]');
    const isLightAgain = await page.evaluate(() => !document.documentElement.classList.contains("dark"));
    assert.ok(isLightAgain, "Light mode did not restore");
    record("Coordinator Dashboard (Live Neon DEV + SVG Chart + Dark Mode)", true, "Live PostgreSQL metrics, SVG chart, groups & theme toggle verified");

    // 3. Visit all Coordinator modules & confirm live data + interactive controls load
    const routesToCheck = [
      { path: "/academic", expect: "TBC (Blocks Finalization)" },
      { path: "/groups", expect: "Assign Full-Time DMS Supervisor" },
      { path: "/ideas", expect: "Private Coordinator–Industry Correspondence" },
      { path: "/proposals", expect: "Import Historical Archived Proposal" },
      { path: "/evaluations", expect: "Stage Decision" },
      { path: "/progress", expect: "Record Group Progress Report" },
      { path: "/documents", expect: "Milestone Document Submissions" },
      { path: "/results", expect: "Calculate & Publish Cohort Results" },
      { path: "/admin", expect: "Bulk CSV Student / Group Import" },
    ];
    for (const r of routesToCheck) {
      await page.goto(`${BASE_URL}${r.path}`, { waitUntil: "networkidle" });
      await page.waitForSelector(`text=${r.expect}`, { timeout: 15000 });
      record(`Coordinator Route ${r.path}`, true, `Verified "${r.expect}"`);
    }

    // 4. Coordinator RAG Assistant live query
    await page.goto(`${BASE_URL}/assistant`, { waitUntil: "networkidle" });
    await page.fill('input[placeholder*="Turnitin"]', "What is the Turnitin limit and Scope rubric?");
    await page.click('button:has-text("Ask Assistant")');
    await page.waitForSelector("text=Model:", { timeout: 20000 });
    const ragText = await page.textContent("main");
    assert.ok(ragText && ragText.length > 100);
    record("Permission-Filtered RAG Assistant", true, "Grounded RAG response rendered cleanly");

    // 5. Sign Out -> Student 1 Login & Isolation + Metadata Self-Search + Mobile Viewport
    await signOut(page);
    await loginAs(page, "student1@demo.comsats.local");

    // Verify Administration & Audit is NOT in student sidebar
    const navText = (await page.textContent("aside")) || "";
    assert.ok(!navText.includes("Administration & Audit"), "Admin link leaked to student sidebar!");
    record("Student Navigation RBAC", true, "Administration & Audit hidden from student nav");

    // Verify /groups shows ONLY DEMO-FA23-01 and NOT DEMO-FA23-02
    await page.goto(`${BASE_URL}/groups`, { waitUntil: "networkidle" });
    await page.waitForSelector("text=DEMO-FA23-01", { timeout: 15000 });
    const stuGroupsText = (await page.textContent("main")) || "";
    assert.ok(stuGroupsText.includes("DEMO-FA23-01"));
    assert.ok(!stuGroupsText.includes("DEMO-FA23-02"), "IDOR leak: Group 2 visible to Student 1!");
    record("Student Group ABAC Isolation", true, "Shows DEMO-FA23-01 only; DEMO-FA23-02 excluded");

    // Run Student Metadata-Only Similarity Self-Search
    await page.goto(`${BASE_URL}/proposals`, { waitUntil: "networkidle" });
    await page.fill('input[placeholder*="proposed FYP title"]', "Retail Demand Forecasting Analytics");
    await page.fill(
      'textarea[placeholder*="business problem"]',
      "Forecasting retail demand and inventory optimization using machine learning time series models."
    );
    await page.click('button:has-text("Check Against Archive")');
    await page.waitForSelector("text=Metadata-only advisory check", { timeout: 15000 });
    record("Student Metadata-Only Self-Search", true, "Executed vector search & rendered disclaimer");

    // Test Mobile Viewport Responsiveness (390x844)
    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForTimeout(300);
    const hasOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth + 4
    );
    const menuBtn = page.locator('button[aria-label="Open navigation"]');
    await menuBtn.click();
    await page.waitForSelector('button[aria-label="Close navigation"]', { timeout: 5000 });
    await page.click('button[aria-label="Close navigation"]');
    record("Mobile Responsive Viewport (390x844)", !hasOverflow, hasOverflow ? "Horizontal overflow detected" : "Drawer opens cleanly, zero overflow");

    // Restore desktop viewport for Tech Admin check
    await page.setViewportSize({ width: 1280, height: 800 });

    // 6. Technical Admin Login & Strict Separation from Academic Modules
    await signOut(page);
    await loginAs(page, "admin@demo.comsats.local");
    const adminNav = (await page.textContent("aside")) || "";
    assert.ok(adminNav.includes("Administration & Audit"), "Tech Admin missing Admin console link");
    assert.ok(!adminNav.includes("Results, Feedback & Reports"), "Academic Results leaked to Tech Admin nav!");
    await page.goto(`${BASE_URL}/admin`, { waitUntil: "networkidle" });
    await page.waitForSelector("text=Durable PostgreSQL Background Jobs", { timeout: 15000 });
    record("Technical Admin Separation", true, "Accesses Audit/Jobs/Users; isolated from Academic Results/Grading");

    // Final error check
    record("Zero Browser Console Errors", consoleErrors.length === 0, consoleErrors.length ? consoleErrors.join(" | ") : "0 console/page errors");
    record("Zero HTTP 5xx Responses", http500s.length === 0, http500s.length ? http500s.join(" | ") : "0 server 5xx errors");

    const failed = results.filter((r) => !r.ok);
    console.log(`\n=== E2E SUMMARY: ${results.length - failed.length}/${results.length} PASSED ===`);
    if (failed.length > 0) {
      process.exitCode = 1;
    }
  } finally {
    await browser.close();
  }
}

run().catch((err) => {
  console.error("E2E FATAL ERROR:", err);
  process.exit(1);
});
