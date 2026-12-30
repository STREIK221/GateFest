import { chromium } from "playwright";
const browser = await chromium.launch({ channel: "chrome" });
const page = await browser.newPage();
await page.goto(new URL("../docs/report.html", import.meta.url).href);
if (
  !(await page.evaluate(
    () =>
      [...document.images].every((x) => x.naturalWidth) &&
      [...document.querySelectorAll("section")].every(
        (x) => x.scrollHeight <= x.clientHeight + 1,
      ),
  ))
)
  throw Error("Проверьте размер страниц и рисунки");
await page.pdf({
  path: "../docs/GateFest.pdf",
  printBackground: true,
  preferCSSPageSize: true,
});
await browser.close();
