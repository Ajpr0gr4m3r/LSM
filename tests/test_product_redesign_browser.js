"use strict";
/* Opt-in, read-only browser integration check.
   NODE_PATH=<Playwright directory> SENA_BROWSER_TEST_URL=http://127.0.0.1:8765 node tests/test_product_redesign_browser.js
   SENA_BROWSER_FAKE_CAMERA=1 optionally checks fake video, never a physical camera.
   SENA_TEST_ADMIN_PASSWORD optionally checks the existing administrative UI. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
if (!process.env.SENA_BROWSER_TEST_URL) {
  console.log(
    "Rediseño: prueba de navegador omitida; establece SENA_BROWSER_TEST_URL.",
  );
} else {
  const { chromium, webkit } = require("playwright");
  const url = process.env.SENA_BROWSER_TEST_URL;
  const output =
    process.env.SENA_BROWSER_ARTIFACTS || "/tmp/sena-product-review";
  fs.mkdirSync(output, { recursive: true });
  (async () => {
    let screenshots = 0;
    for (const [name, engine] of [
      ["chromium", chromium],
      ["webkit", webkit],
    ]) {
      const browser = await engine.launch({
        headless: true,
        ...(name === "chromium" ? { channel: "chrome" } : {}),
      });
      try {
        const page = await browser.newPage({
          viewport: { width: 1440, height: 900 },
        });
        const errors = [];
        page.on("pageerror", (error) => errors.push(error.message));
        let mediaRequests = 0;
        // A denied permission is deterministic and never opens a physical camera.
        await page.addInitScript(() => {
          window.__mediaRequests = 0;
          navigator.mediaDevices.getUserMedia = async () => {
            window.__mediaRequests++;
            throw new DOMException(
              "Permiso de prueba denegado",
              "NotAllowedError",
            );
          };
          localStorage.setItem("sena-reduce-motion", "true");
        });
        await page.goto(url);
        await page.waitForFunction(
          () => typeof state === "object" && state?.profiles?.length,
        );
        await page.waitForFunction(() =>
          document.querySelector("#nav-collapse").hasAttribute("aria-label"),
        );
        assert.equal(
          await page.evaluate(() => window.__mediaRequests),
          0,
          "No solicitar cámara al cargar",
        );
        await page.evaluate(() => navigateStudio("dataset"));
        assert.equal(
          await page.evaluate(() => currentView),
          "home",
          "La ruta administrativa no se abre para visitantes",
        );
        const denied = await page.evaluate(async () => {
          const result = await fetch("/api/models/list", {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-LSM-Token": state.token,
            },
            body: JSON.stringify({ language }),
          });
          return result.status;
        });
        assert.equal(
          denied,
          403,
          "La API sigue exigiendo permiso administrativo",
        );
        await page.evaluate(() => navigateStudio("recognition"));
        await page.locator("#camera-power").click();
        assert.equal(
          await page.evaluate(() => window.__mediaRequests),
          0,
          "Se conserva consentimiento de procesamiento",
        );
        const consent = page.locator("#camera-consent-dialog");
        assert(
          await consent.isVisible(),
          "Mostrar consentimiento antes de pedir cámara",
        );
        // Close the consent prompt, then exercise the existing permission/error path.
        await page.keyboard.press("Escape");
        await page.locator("#shared-camera-consent").check();
        await page.locator("#camera-power").click();
        await page.waitForFunction(() => window.__mediaRequests === 1);
        await page.waitForFunction(() => !cameraStarting);
        assert(await page.locator("#camera-placeholder").isVisible());
        assert.equal(await page.locator("#camera-power").isDisabled(), false);
        await page.locator("#camera-picker").click();
        assert(
          await page.locator("#camera-preferences #camera-device").isVisible(),
        );
        await page.keyboard.press("Escape");
        await page.waitForFunction(() =>
          document.querySelector("#camera-device-settings-host #camera-device"),
        );
        assert.equal(
          await page
            .locator("#camera-device-settings-host #camera-device")
            .count(),
          1,
          "Mismo selector y listeners al cerrar",
        );
        await page.locator("#camera-mirror").click();
        assert.equal(
          await page.locator("#camera-mirror").getAttribute("aria-pressed"),
          "false",
        );
        await page.locator("#camera-mirror").click();
        await page.evaluate(() => navigateStudio("learning"));
        await page.locator(".number-tile").first().click();
        assert.match(
          await page.locator("#learning-number-status").innerText(),
          /Uno/,
        );
        await page
          .locator('[data-learning-panel="learning-practice-panel"]')
          .click();
        const answer = await page.evaluate(() => mathPractice.question.answer);
        await page.locator("#learning-answer").fill(String(answer));
        await page.locator("#learning-answer-form button[type=submit]").click();
        assert.equal(
          await page.locator("#learning-feedback").getAttribute("data-state"),
          "correct",
        );
        await page.evaluate(() => navigateStudio("settings"));
        for (const key of [
          "general",
          "camera",
          "theme",
          "recognition",
          "audio",
          "privacy",
          "guide",
        ]) {
          await page.locator(`[data-preference="${key}"]`).click();
          assert(await page.locator(`#preferences-${key}`).isVisible());
        }
        await page.locator("#nav-appearance").click();
        assert(await page.locator("#preferences-theme").isVisible());
        await page.locator("#nav-collapse").click();
        assert(
          await page.evaluate(() =>
            document.documentElement.classList.contains("sidebar-collapsed"),
          ),
        );
        assert.equal(
          Math.round(
            await page
              .locator(".sidebar")
              .evaluate((el) => el.getBoundingClientRect().width),
          ),
          76,
        );
        await page.locator("#nav-collapse").click();
        let views = [
          "home",
          "recognition",
          "translator",
          "learning",
          "settings",
        ];
        if (process.env.SENA_TEST_ADMIN_PASSWORD) {
          await page.locator("#studio-admin-toggle").click();
          await page
            .locator("#studio-admin-password")
            .fill(process.env.SENA_TEST_ADMIN_PASSWORD);
          await page.locator("#studio-admin-submit").click();
          await page.waitForFunction(() => state?.user?.studio_admin === true);
          views.push("dataset", "training", "synthetic");
          await page.evaluate(() => navigateStudio("synthetic"));
          await page
            .locator("#synthetic-label")
            .fill("Etiqueta de prueba sin guardar");
          for (let step = 0; step < 5; step++) {
            await page.locator(`[data-generator-go="${step}"]`).click();
            assert(
              await page.locator(`[data-generator-step="${step}"]`).isVisible(),
            );
            assert.equal(
              await page.locator("[data-generator-step]:visible").count(),
              1,
            );
          }
          await page.locator('[data-generator-go="0"]').click();
          assert.equal(
            await page.locator("#synthetic-label").inputValue(),
            "Etiqueta de prueba sin guardar",
          );
          await page.evaluate(() => navigateStudio("dataset"));
          const first = await page
            .locator("#sample-list .sample-row")
            .first()
            .getAttribute("data-label");
          await page.locator("#sample-list .sample-row").first().press("Enter");
          assert.equal(
            await page
              .locator(`#sample-list [data-label="${first}"]`)
              .getAttribute("aria-pressed"),
            "true",
          );
          assert.notEqual(
            await page.locator("#dataset-selected-name").innerText(),
            "Selecciona una seña",
          );
          await page.evaluate(() => navigateStudio("training"));
          const savedVersion = page
            .locator("#model-versions .version-card details")
            .first();
          if (await savedVersion.count()) {
            assert.equal(
              await savedVersion.locator(".chart svg").count(),
              0,
              "Las curvas cerradas no consumen trabajo de dibujo",
            );
            await savedVersion.locator("summary").first().click();
            await page.waitForFunction(
              () =>
                document.querySelector("#model-versions .version-card details")
                  ?.dataset.loaded === "true",
            );
            assert(
              await savedVersion.locator("button").count(),
              "Conservar exportación de evaluación",
            );
            await savedVersion.locator("summary").first().click();
          }
          if (await page.locator("#accuracy-chart svg").count()) {
            await page.locator("#accuracy-chart svg").focus();
            await page.keyboard.press("Home");
            assert.match(
              await page.locator("#accuracy-chart output").innerText(),
              /^Época 1 ·/,
            );
            await page.keyboard.press("End");
          }
        }
        for (const [width, height] of [
          [1280, 800],
          [1440, 900],
          [1920, 1080],
          [390, 844],
          [360, 740],
        ]) {
          await page.setViewportSize({ width, height });
          for (const theme of ["light", "dark"]) {
            await page.evaluate((theme) => applyTheme(theme), theme);
            for (const view of views) {
              await page.evaluate((view) => navigateStudio(view), view);
              assert(await page.locator(`#view-${view}`).isVisible());
              assert.equal(
                await page.evaluate(
                  () => document.documentElement.scrollWidth <= innerWidth,
                ),
                true,
                `${name} ${width} ${theme} ${view}: desbordamiento`,
              );
              if (view === "recognition" && width >= 1280) {
                assert(
                  await page
                    .locator("#transcript-clear")
                    .evaluate(
                      (el) => el.getBoundingClientRect().bottom <= innerHeight,
                    ),
                  `${name} ${width}: acciones del mensaje visibles sin desplazamiento`,
                );
                assert(await page.locator("#camera-power").isVisible());
              }
              await page.screenshot({
                path: path.join(
                  output,
                  `${name}-${view}-${theme}-${width}.png`,
                ),
              });
              screenshots++;
            }
          }
          if (width < 761) {
            await page.locator("#mobile-menu").click();
            assert.equal(
              await page.locator("#team-navigation").evaluate((el) => el.inert),
              false,
            );
            await page.keyboard.press("Escape");
            assert.equal(
              await page.locator("#team-navigation").evaluate((el) => el.inert),
              true,
            );
            assert.equal(
              await page
                .locator("#mobile-menu")
                .evaluate((el) => el === document.activeElement),
              true,
            );
          }
        }
        mediaRequests = await page.evaluate(() => window.__mediaRequests);
        assert.equal(
          mediaRequests,
          1,
          "Navegar y cambiar tema no reactiva cámara",
        );
        assert.deepEqual(errors, [], `${name}: errores de JavaScript`);
        console.log(
          `${name}: navegación, permisos, controles, preferencias, temas y tamaños comprobados.`,
        );
      } finally {
        await browser.close();
      }
    }
    if (process.env.SENA_BROWSER_FAKE_CAMERA === "1") {
      const cameraBrowser = await chromium.launch({
        headless: true,
        channel: "chrome",
        args: [
          "--use-fake-device-for-media-stream",
          "--use-fake-ui-for-media-stream",
        ],
      });
      try {
        const page = await cameraBrowser.newPage({
          viewport: { width: 1280, height: 800 },
        });
        await page.goto(url);
        await page.waitForFunction(
          () => typeof state === "object" && state?.profiles?.length,
        );
        await page.evaluate(() => navigateStudio("recognition"));
        await page.locator("#shared-camera-consent").check();
        await page.locator("#camera-power").click();
        await page.waitForFunction(
          () =>
            session &&
            stream &&
            document.querySelector("#camera").videoWidth > 0,
          {},
          { timeout: 60000 },
        );
        assert.match(await page.locator("#camera-power").innerText(), /Apagar/);
        if (
          (await page
            .locator("#camera-rig-toggle")
            .getAttribute("aria-pressed")) !== "true"
        )
          await page.locator("#camera-rig-toggle").click();
        // Only the overlay is given test points; these never enter the dataset or inference API.
        await page.evaluate(() =>
          drawHandRig(
            [Array.from({ length: 21 }, () => [0.7, 0.5])],
            document.querySelector("#camera").videoWidth,
            document.querySelector("#camera").videoHeight,
            { 0: [0.5, 0.25], 11: [0.4, 0.4], 12: [0.6, 0.4] },
          ),
        );
        const bounds = await page.evaluate(() => {
          const video = document
            .querySelector("#camera")
            .getBoundingClientRect();
          const rig = document
            .querySelector("#hand-rig")
            .getBoundingClientRect();
          return {
            video: [video.x, video.y, video.width, video.height],
            rig: [rig.x, rig.y, rig.width, rig.height],
          };
        });
        assert.deepEqual(
          bounds.video,
          bounds.rig,
          "Visor y rig comparten la misma superficie",
        );
        await page.locator("#camera-mirror").click();
        assert(
          await page
            .locator("#camera-viewer")
            .evaluate((el) => el.classList.contains("is-unmirrored")),
        );
        await page.locator("#camera-fullscreen").click();
        await page.waitForFunction(() => !!document.fullscreenElement);
        await page.evaluate(() => document.exitFullscreen());
        await page.locator("#camera-power").click();
        await page.waitForFunction(() => !stream && !session);
        assert(await page.locator("#camera-placeholder").isVisible());
        console.log(
          "Cámara de prueba: sesión, visor/rig, espejo, ampliación y apagado comprobados.",
        );
      } finally {
        await cameraBrowser.close();
      }
    }
    console.log(
      `${screenshots} capturas de revisión. No se grabó, generó ni entrenó ningún dato.`,
    );
  })().catch((error) => {
    console.error(error);
    process.exitCode = 1;
  });
}
