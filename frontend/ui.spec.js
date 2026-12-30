import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
test.use(
  process.env.CHROMIUM
    ? { launchOptions: { executablePath: process.env.CHROMIUM } }
    : { channel: "chrome" },
);
const url = "http://127.0.0.1:" + process.env.QA_PORT;
test("Кабинет и афиша", async ({ page }) => {
  const [email, password] = readFileSync(
    process.env.QA_DIR + "/.organizer",
    "utf8",
  )
    .trim()
    .split("\n");
  const button = (name) =>
    page.getByRole("button", { name, exact: true }).click({ timeout: 3500 });
  const fill = (label, value) => page.getByLabel(label).fill(value);
  await page.goto(url);
  await button("Войти");
  await fill("Почта", email);
  await fill("Пароль", password);
  await button("Войти в аккаунт");
  await button("Настройки");
  await fill("Первый день", "2027-03-01");
  await fill("Последний день", "2027-03-02");
  await button("Сохранить");
  await expect(page.getByRole("status")).toContainText("сохранены");
  await button("Площадки");
  await button("Добавить");
  await fill("Название или имя", "Аудитория");
  await fill("Вместимость", "50");
  await button("Сохранить");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await button("Спикеры");
  await button("Добавить");
  await fill("Название или имя", "Тестовый спикер");
  await fill("Специализация", "Графика");
  await button("Сохранить");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await button("Мероприятия");
  await button("Добавить");
  await fill("Название или имя", "Как работает трассировка лучей");
  await fill("Описание", "Практика визуализации");
  await fill("Категория", "Графика");
  await button("Сохранить");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await button("Обзор");
  await expect(page.getByText("Как работает трассировка лучей")).toBeVisible();
  await page.mouse.move(0, 0);
  await expect(page.getByText("Программа", { exact: true })).toBeVisible();
  for (const width of [1440, 768, 390]) {
    await page.setViewportSize({ width, height: 900 });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBe(width);
    await page.screenshot({
      path: "../docs/screens/overview-" + width + ".png",
      fullPage: true,
    });
  }
  await button("Рассчитать");
  await expect(page.getByText(/First Fit.*1 из 1.*Q = 30/)).toBeVisible();
  await button("Выйти");
  await button("Войти");
  await button("Зарегистрироваться");
  await fill("Имя", "Посетитель");
  await fill("Почта", Date.now() + "@example.test");
  await fill("Пароль", "test-only-" + Date.now());
  await button("Создать аккаунт");
  await button("Моя программа");
  await expect(
    page.getByText("Вы пока не записаны на мероприятия"),
  ).toBeVisible();
  await page.screenshot({ path: "../docs/screens/mine.png" });
});
