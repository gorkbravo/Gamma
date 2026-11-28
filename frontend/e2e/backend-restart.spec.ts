import { expect, test, type Page } from "@playwright/test";

// Workstream 11: «Restart now» tras guardar una clave. El arnés simula el shell Tauri
// (window.__TAURI_INTERNALS__) y /system/status se sirve desde aquí; el resto es el código real.

const CORS = {
  "access-control-allow-origin": "*",
  "access-control-allow-headers": "*",
  "access-control-allow-methods": "GET, OPTIONS"
};

async function serveStatus(page: Page) {
  await page.route("**/system/status", async (route) => {
    if (route.request().method() === "OPTIONS") {
      await route.fulfill({ status: 204, headers: CORS });
      return;
    }
    await route.fulfill({ status: 200, headers: CORS, contentType: "application/json", body: '{"healthy":true}' });
  });
}

test("Restart now restarts the backend through the desktop shell and reloads Gamma", async ({ page }) => {
  await serveStatus(page);
  await page.goto("/e2e/backend-restart-harness.html?view=desktop");
  await expect(page.getByTestId("loads")).toHaveText("1");
  await expect(page.getByText("Restart to apply")).toBeVisible();

  await page.getByRole("button", { name: "Restart now" }).click();

  const overlay = page.getByRole("dialog", { name: "Restarting Gamma" });
  await expect(overlay).toBeVisible();
  await expect(overlay.getByRole("status")).toContainText("Stopping the backend cleanly");
  await expect(overlay.getByRole("heading", { name: "Restarting Gamma" })).toBeFocused();

  // Tras el reinicio y /system/status, la página se recarga (segunda carga en la sesión).
  await expect(page.getByTestId("loads")).toHaveText("2");
  await expect(page.getByTestId("calls")).toHaveText("restart_backend");
  await expect(page.getByRole("dialog", { name: "Restarting Gamma" })).toHaveCount(0);
});

test("a failed restart says what happened, where the logs are, and can be retried", async ({ page }) => {
  await page.goto("/e2e/backend-restart-harness.html?view=desktop-fail");

  await page.getByRole("button", { name: "Restart now" }).click();

  const failure = page.getByRole("alertdialog", { name: "Gamma could not restart the backend" });
  await expect(failure).toBeVisible();
  await expect(failure).toContainText("Backend exited early with status exit code: 1.");
  await expect(failure).toContainText("RuntimeError: sample failure");
  await expect(failure).toContainText("C:/Gamma/runtime/logs");
  await expect(failure.getByRole("heading")).toBeFocused();

  await failure.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByTestId("calls")).toHaveText("restart_backend\nrestart_backend");
  await expect(failure.getByRole("button", { name: "Try again" })).toBeVisible();

  await page.keyboard.press("Escape");
  await expect(failure).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Restart now" })).toBeEnabled();
  await expect(page.getByTestId("loads")).toHaveText("1");
});

test("a plain browser says the backend must be restarted by hand", async ({ page }) => {
  await page.goto("/e2e/backend-restart-harness.html?view=browser");

  await expect(page.getByText("Restart to apply")).toBeVisible();
  await expect(page.getByRole("button", { name: "Restart now" })).toHaveCount(0);
  await expect(page.getByText("Only the Gamma desktop app can restart the backend from here.")).toBeVisible();
});
