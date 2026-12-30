import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
test.use(
  process.env.CHROMIUM
    ? { launchOptions: { executablePath: process.env.CHROMIUM } }
    : { channel: "chrome" },
);
test("Публикация, календарь и запись", async ({ page }) => {
  test.skip(!process.env.ASSEMBLED);
  const [email, password] = readFileSync(
    process.env.QA_DIR + "/.organizer",
    "utf8",
  )
    .trim()
    .split("\n");
  const button = (name) =>
    page
      .getByRole("button", { name, exact: true })
      .first()
      .click({ timeout: 4000 });
  const fill = (label, value) => page.getByLabel(label).fill(value);
  await page.goto("http://127.0.0.1:" + process.env.QA_PORT);
  await button("Войти");
  await fill("Почта", email);
  await fill("Пароль", password);
  await button("Войти в аккаунт");
  await button("Обзор");
  await button("Рассчитать");
  page.on("dialog", (d) => d.accept());
  await button("Пересчитать и опубликовать");
  await expect(page.getByRole("status")).toContainText("сохранены");
  await button("Расписание");
  await page.setViewportSize({ width: 1440, height: 950 });
  await page.screenshot({ path: "../docs/screens/calendar.png" });
  const data = await (
    await page.request.get(
      "http://127.0.0.1:" + process.env.QA_PORT + "/api/program",
    )
  ).json();
  const festival = await (
    await page.request.get(
      "http://127.0.0.1:" + process.env.QA_PORT + "/api/festival",
    )
  ).json();
  const x = data[0];
  const day = new Date(Date.parse(festival.first_day) + 60000 * x.start)
    .toISOString()
    .slice(0, 10);
  await fill("Дата", day);
  await page.getByLabel("Площадка").selectOption({ label: x.venue });
  await button("Список");
  for (const e of data)
    await expect(page.getByText(e.name, { exact: true })).toHaveCount(
      e.venue_id === x.venue_id &&
        Math.floor(e.start / 1440) === Math.floor(x.start / 1440)
        ? 1
        : 0,
    );
  for (const width of [768, 390]) {
    await page.setViewportSize({ width, height: 844 });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBe(width);
    await page.screenshot({
      path: "../docs/screens/filtered-" + width + ".png",
    });
  }
  await button("Выйти");
  await button("Войти");
  await button("Зарегистрироваться");
  await fill("Имя", "Гость");
  await fill("Почта", Date.now() + "@example.test");
  await fill("Пароль", "only-test-" + Date.now());
  await button("Создать аккаунт");
  await page.setViewportSize({ width: 390, height: 844 });
  await button("Записаться");
  await expect(page.getByRole("status")).toContainText("сохранены");
  await button("Моя программа");
  await expect(
    page.getByRole("button", { name: "Отменить запись" }),
  ).toBeVisible();
  await page.screenshot({ path: "../docs/screens/booked.png" });
  await button("Отменить запись");
  await expect(
    page.getByText("Вы пока не записаны на мероприятия"),
  ).toBeVisible();
});
