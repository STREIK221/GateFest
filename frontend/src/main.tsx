import { useEffect, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import {
  House,
  Calendar,
  MapPin,
  Layers,
  Users,
  ClipboardList,
  Settings,
  LogOut,
  Calculator,
  UserRound,
  Pencil,
  CircleAlert,
  Plus,
} from "lucide-react";
import "./style.css";

type Row = Record<string, any>;
const plugins = import.meta.glob<{
  default: import("react").ComponentType<Row>;
}>(["./Schedule.tsx", "./Unplaced.tsx"], { eager: true });
const Schedule = plugins["./Schedule.tsx"]?.default;
const Unplaced = plugins["./Unplaced.tsx"]?.default;
const nav = [
  ...(Schedule ? [["schedule", "Расписание", Calendar] as const] : []),
  ["overview", "Обзор", House],
  ["events", "Мероприятия", Calendar],
  ["venues", "Площадки", MapPin],
  ["resources", "Оборудование", Layers],
  ["speakers", "Спикеры", Users],
  ["people", "Регистрации", ClipboardList],
  ["settings", "Настройки", Settings],
] as const;
const metrics = [
  ["events", "Активные события", Calendar],
  ["venues", "Площадки", MapPin],
  ["booked", "Записи", Layers],
  ["free", "Свободные места", Users],
  ["missing", "Не размещено", CircleAlert],
] as const;
async function api(path: string, method = "GET", body?: Row) {
  const r = await fetch("/api/" + path, {
    method,
    headers: { "Content-Type": "application/json", "X-GateFest": "1" },
    body: JSON.stringify(body),
  });
  const data = await r.json();
  if (!r.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : Array.isArray(data.detail)
          ? data.detail.map((v: Row) => v.message || v.code).join(" · ")
          : JSON.stringify(data.detail),
    );
  return data;
}
const time = (m: number) =>
  [Math.floor(m / 60) % 24, m % 60]
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
const mins = (v: string) => Number(v.slice(0, 2)) * 60 + Number(v.slice(3));
const stamp = (day: string, m: number) =>
  new Date(Date.parse(day) + m * 60000).toISOString().slice(0, 16);
const names: Row = {
  ACTIVE: "Активно",
  DRAFT: "Черновик",
  CANCELLED: "Отменено",
  first: "First Fit",
  scarce: "Меньше вариантов",
  large: "Большие группы",
};
function App() {
  const [page, setPage] = useState(""),
    [data, set] = useState<Row>({}),
    [q, search] = useState(""),
    [msg, say] = useState(""),
    [edit, open] = useState<Row | null>(null),
    [result, report] = useState<Row | null>(null),
    [busy, wait] = useState(false);
  const { me, f = {}, overview: o = {}, mine = [] } = data,
    admin = me?.role === "ORGANIZER",
    kind = page === "overview" ? "events" : page;
  async function load(next = "") {
    const me = await api("me").catch((e) => {
      if (e.message === "Войдите в систему") return null;
      throw e;
    });
    const org = me?.role === "ORGANIZER";
    const keys = org
      ? ["overview", "events", "venues", "resources", "speakers"]
      : ["program", ...(me ? ["mine"] : [])];
    const pairs = await Promise.all(
      keys.map(async (k) => [k, await api((org ? "admin/" : "") + k)]),
    );
    const f = await api("festival");
    set({ me, f, ...Object.fromEntries(pairs) });
    setPage(next || (org ? (f.id ? "overview" : "settings") : "program"));
  }
  async function run(fn: () => Promise<void>) {
    wait(true);
    say("");
    try {
      await fn();
    } catch (e) {
      say((e as Error).message);
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    void run(() => load());
  }, []);
  function go(k: string) {
    setPage(k);
    search("");
    say("");
    open(null);
    report(null);
  }
  const rows: Row[] = kind === "people" ? o.people : data[kind] || [];
  const title = nav.find((x) => x[0] === page)?.[1];
  const speaker = (r: Row) =>
    r.speaker || data.speakers?.find((x: Row) => x.id === r.speaker_id)?.name;
  const date = (m: number) =>
    f.first_day && m != null ? stamp(f.first_day, m).replace("T", " ") : "";
  const filtered = rows.filter((r) =>
    [
      r.name,
      r.event,
      r.kind,
      r.category,
      r.venue,
      speaker(r),
      date(r.start),
      names[r.status],
    ]
      .join(" ")
      .toLowerCase()
      .includes(q.trim().toLowerCase()),
  );
  function change(path: string, method: string, body?: Row) {
    return run(async () => {
      await api(path, method, body);
      open(null);
      report(null);
      await load(page);
      say("Изменения сохранены");
    });
  }
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const values: Row = Object.fromEntries(new FormData(e.currentTarget));
    if (page === "login" || page === "signup")
      return run(async () => {
        if (page === "signup") await api("register", "POST", values);
        await api("login", "POST", {
          email: values.email,
          password: values.password,
        });
        search("");
        await load();
      });
    if (page === "settings") {
      for (const k of ["opens", "closes"]) values[k] = mins(values[k]);
      return change("admin/festival", "PUT", values);
    }
    for (const k of [
      "capacity",
      "audience",
      "speaker_id",
      "equipment",
      "duration",
      "venue_id",
      "resource_id",
    ])
      if (k in values) values[k] = Number(values[k]) || 0;
    const offset = (v: string) =>
      (Date.parse(v + "Z") - Date.parse(f.first_day)) / 60000;
    if (edit?.move) {
      values.start = offset(values.start);
      values.resource_id ||= null;
      return change("admin/slots/" + edit.id, "PUT", values);
    }
    values.windows = edit!.windows.map((_: unknown, i: number) =>
      ["a", "b"].map((k) => {
        const n = offset(values[k + i]);
        delete values[k + i];
        return n;
      }),
    );
    return change(
      "admin/" + kind + (edit?.id ? "/" + edit.id : ""),
      edit?.id ? "PUT" : "POST",
      values,
    );
  }
  const field = (
    label: string,
    key: string,
    type = "text",
    value = edit?.[key],
    min?: number,
  ) => (
    <label>
      {label}
      <input
        required
        name={key}
        type={type}
        defaultValue={value}
        min={min}
        minLength={type === "password" ? 10 : undefined}
      />
    </label>
  );
  const select = (
    label: string,
    key: string,
    list: Row[],
    value = edit?.[key],
  ) => (
    <label>
      {label}
      <select required name={key} defaultValue={value}>
        {list.map((r) => (
          <option key={r.id} value={r.id}>
            {r.name}
          </option>
        ))}
      </select>
    </label>
  );
  const save = (
    <button className="primary" disabled={busy}>
      Сохранить
    </button>
  );
  const find = (
    <input
      aria-label="Поиск"
      placeholder="Поиск по программе…"
      value={q}
      onChange={(e) => search(e.target.value)}
    />
  );
  const brand = (
    <strong className="brand">
      <i />
      GateFest
    </strong>
  );
  const notice = <div role="status">{busy ? "Загрузка…" : msg}</div>;
  const logout = (
    <button
      onClick={() =>
        run(async () => {
          await api("logout", "POST");
          go("program");
          set({});
          await load();
        })
      }
    >
      <LogOut />
      Выйти
    </button>
  );
  if (!page) return <main>{notice}</main>;
  if (!admin)
    return (
      <main className="public">
        <header>
          {brand}
          <div>
            {me ? (
              <>
                <button
                  onClick={() => go(page === "mine" ? "program" : "mine")}
                >
                  {page === "mine" ? "Афиша" : "Моя программа"}
                </button>
                {logout}
              </>
            ) : (
              <button onClick={() => go("login")}>Войти</button>
            )}
          </div>
        </header>
        {notice}
        {["login", "signup"].includes(page) ? (
          <form key={page} onSubmit={submit}>
            <h2>{page === "login" ? "Вход" : "Регистрация"}</h2>
            {page === "signup" && field("Имя", "name")}
            {field("Почта", "email", "email")}
            {field("Пароль · от 10 символов", "password", "password")}
            <button className="primary" disabled={busy}>
              {page === "login" ? "Войти в аккаунт" : "Создать аккаунт"}
            </button>
            <button
              type="button"
              onClick={() => go(page === "login" ? "signup" : "login")}
            >
              {page === "login" ? "Зарегистрироваться" : "Уже есть аккаунт"}
            </button>
            <button type="button" onClick={() => go("program")}>
              К афише
            </button>
          </form>
        ) : (
          <>
            <section className="hero">
              <h1>
                {page === "mine" ? "Моя программа" : f.name || "GateFest"}
              </h1>
              Фестиваль технологий и цифрового творчества
              <p>
                {f.first_day} {f.last_day && " — " + f.last_day + " · Москва"}
              </p>
            </section>
            <header>
              <h2>Программа</h2>
              {find}
            </header>
            {!filtered.length && (
              <section>
                {q
                  ? "Ничего не найдено"
                  : page === "mine"
                    ? "Вы пока не записаны на мероприятия"
                    : "Программа пока не опубликована"}
              </section>
            )}
            {filtered.map((r) => {
              const booked = mine.some((x: Row) => x.id === r.id);
              return (
                <section key={r.id}>
                  <b>
                    {r.kind} · {r.category}
                  </b>
                  <h2>{r.name}</h2>
                  <p>{r.description}</p>
                  <p>
                    {r.speaker} · {r.duration} мин
                  </p>
                  {r.status === "CANCELLED" ? (
                    <b>Отменено</b>
                  ) : (
                    <>
                      <p>
                        {r.version > 1 && "Перенесено · "}
                        {date(r.start)}–{time(r.end)} МСК · {r.venue} · Свободно{" "}
                        {r.free}
                      </p>
                      <button
                        className="primary"
                        disabled={busy || (!booked && !r.free)}
                        onClick={() =>
                          !me
                            ? go("login")
                            : (!booked || confirm("Отменить запись?")) &&
                              change("book/" + r.id, booked ? "DELETE" : "POST")
                        }
                      >
                        {booked
                          ? "Отменить запись"
                          : !r.free
                            ? "Мест нет"
                            : me
                              ? "Записаться"
                              : "Войти для записи"}
                      </button>
                    </>
                  )}
                </section>
              );
            })}
          </>
        )}
      </main>
    );
  return (
    <div className="layout">
      <aside>
        {brand}
        <nav>
          {nav.map(([k, label, Icon]) => (
            <button
              key={k}
              className={page === k ? "active" : ""}
              onClick={() => go(k)}
            >
              <Icon />
              {label}
            </button>
          ))}
        </nav>
        {logout}
      </aside>
      <div className="workspace">
        <header>
          <b>{f.name || "GateFest"}</b>
          <div>
            <UserRound />
            {me.name}
          </div>
        </header>
        <main>
          <header>
            <h1>{title}</h1>
            {page === "overview" ? (
              <button
                className="primary"
                disabled={busy}
                onClick={() =>
                  run(async () => report(await api("admin/generate", "POST")))
                }
              >
                <Calculator />
                Рассчитать
              </button>
            ) : (
              !["settings", "people", "schedule"].includes(page) && (
                <button
                  className="primary"
                  onClick={() =>
                    f.id
                      ? open({ windows: [[f.opens, f.closes]] })
                      : go("settings")
                  }
                >
                  <Plus />
                  Добавить
                </button>
              )
            )}
          </header>
          {!edit && notice}
          {page === "overview" && (
            <>
              <section className="metrics">
                {metrics.map(([k, label, Icon]) => (
                  <div key={k}>
                    <Icon />
                    <div>
                      {label}
                      <strong>{o[k]}</strong>
                    </div>
                  </div>
                ))}
              </section>
              <p>{o.state}</p>
              {result && (
                <section>
                  <h2>Предварительный расчёт</h2>
                  <p>
                    Выбрано — {names[result.best.mode]}.{" "}
                    {result.best.unplaced_events.length
                      ? "Частичный результат"
                      : "Все события размещены"}
                  </p>
                  {Unplaced && <Unplaced result={result} data={data} />}
                  {result.runs.map((r: Row) => (
                    <p key={r.mode}>
                      {names[r.mode]} · {r.assignments.length} из {o.events} · Q
                      = {r.q} · {r.ms.toFixed(2)} мс{" "}
                      {r.limited && "· лимит поиска"}
                    </p>
                  ))}
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={() =>
                      confirm(
                        "Пересчитать и заменить опубликованное расписание?",
                      ) && change("admin/generate?publish=true", "POST")
                    }
                  >
                    Пересчитать и опубликовать
                  </button>
                </section>
              )}
            </>
          )}
          {page === "schedule" && Schedule ? (
            <Schedule data={data} date={date} />
          ) : page === "settings" ? (
            <form onSubmit={submit}>
              {field("Название", "name", "text", f.name || "GateFest")}
              {field("Первый день", "first_day", "date", f.first_day)}
              {field("Последний день", "last_day", "date", f.last_day)}
              {field("Открытие · МСК", "opens", "time", time(f.opens ?? 540))}
              {field(
                "Закрытие · МСК",
                "closes",
                "time",
                f.closes === 1440 ? "24:00" : time(f.closes ?? 1200),
              )}
              {save}
            </form>
          ) : (
            <section>
              <header>
                <h2>
                  {page === "overview"
                    ? "Программа"
                    : kind === "people"
                      ? "Участники"
                      : "Список"}
                </h2>
                {find}
              </header>
              {filtered.length === 0 ? (
                <p>{q ? "Ничего не найдено" : "Здесь пока нет записей"}</p>
              ) : (
                <div className="table">
                  <table>
                    <thead>
                      <tr>
                        {(kind === "events"
                          ? [
                              "#",
                              "Мероприятие",
                              "Спикер",
                              "Длительность",
                              "Статус",
                              "Действия",
                            ]
                          : kind === "people"
                            ? ["Посетитель", "Событие", "Дата записи"]
                            : ["Название", "Сведения", "Занятость", "Действия"]
                        ).map((h) => (
                          <th key={h}>{h}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {filtered.map((r, i) => {
                        const slot = o.slots.find(
                          (s: Row) => s.event_id === r.id,
                        );
                        return (
                          <tr key={r.id ?? i}>
                            {kind === "people" ? (
                              <>
                                <td>{r.name}</td>
                                <td>{r.event}</td>
                                <td>
                                  {new Date(r.created * 1000).toLocaleString(
                                    "ru",
                                    { timeZone: "Europe/Moscow" },
                                  )}
                                </td>
                              </>
                            ) : (
                              <>
                                {kind === "events" ? (
                                  <>
                                    <td>{r.id}</td>
                                    <td>{r.name}</td>
                                    <td>{speaker(r)}</td>
                                    <td>{r.duration} мин</td>
                                    <td>
                                      <span>
                                        {slot ? "В программе" : names[r.status]}
                                      </span>
                                    </td>
                                  </>
                                ) : (
                                  <>
                                    <td>{r.name}</td>
                                    <td>
                                      {r.specialty ||
                                        (r.capacity
                                          ? r.capacity + " мест"
                                          : "Комплект")}
                                    </td>
                                    <td>
                                      {o.slots
                                        .filter((s: Row) =>
                                          kind === "speakers"
                                            ? data.events.some(
                                                (e: Row) =>
                                                  e.id === s.event_id &&
                                                  e.speaker_id === r.id,
                                              )
                                            : s[
                                                kind === "venues"
                                                  ? "venue_id"
                                                  : "resource_id"
                                              ] === r.id,
                                        )
                                        .map(
                                          (s: Row) =>
                                            date(s.start) + "–" + time(s.end),
                                        )
                                        .join(", ") || "Свободно"}
                                    </td>
                                  </>
                                )}
                                <td>
                                  {r.status !== "CANCELLED" && (
                                    <button
                                      aria-label={"Изменить " + r.name}
                                      onClick={() => open({ ...r, slot })}
                                    >
                                      <Pencil />
                                    </button>
                                  )}
                                </td>
                              </>
                            )}
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}
          {edit && (
            <dialog
              ref={(el) => {
                if (el && !el.open) el.showModal();
              }}
              onCancel={() => open(null)}
            >
              <form key={String(edit.move)} onSubmit={submit}>
                <header>
                  <h2>
                    {edit.move ? "Перенос" : edit.id ? "Изменить" : "Добавить"}
                  </h2>
                  <button type="button" onClick={() => open(null)}>
                    Закрыть
                  </button>
                </header>
                {notice}
                {edit.move ? (
                  <>
                    {field(
                      "Начало",
                      "start",
                      "datetime-local",
                      stamp(f.first_day, edit.slot.start),
                    )}
                    {select("Зал", "venue_id", data.venues, edit.slot.venue_id)}
                    {select(
                      "Комплект",
                      "resource_id",
                      [{ id: 0, name: "Без оборудования" }, ...data.resources],
                      edit.slot.resource_id || 0,
                    )}
                  </>
                ) : (
                  <>
                    {field("Название или имя", "name")}
                    {kind === "venues" &&
                      field(
                        "Вместимость",
                        "capacity",
                        "number",
                        edit.capacity,
                        1,
                      )}
                    {kind === "speakers" && field("Специализация", "specialty")}
                    {kind === "events" && (
                      <>
                        {field("Описание", "description")}
                        {field("Категория", "category")}
                        {select(
                          "Формат",
                          "kind",
                          [
                            "Доклад",
                            "Демонстрация",
                            "Практикум",
                            "Соревнование",
                          ].map((id) => ({ id, name: id })),
                        )}
                        {field(
                          "Длительность, мин",
                          "duration",
                          "number",
                          edit.duration || 30,
                          1,
                        )}
                        {field(
                          "Аудитория",
                          "audience",
                          "number",
                          edit.audience || 20,
                          1,
                        )}
                        {select("Спикер", "speaker_id", data.speakers)}
                        {!data.speakers.length && "Сначала добавьте спикера"}
                        {select("Оборудование", "equipment", [
                          { id: 0, name: "Не нужно" },
                          { id: 1, name: "Один комплект" },
                        ])}
                        {select(
                          "Статус",
                          "status",
                          ["ACTIVE", "DRAFT"].map((id) => ({
                            id,
                            name: names[id],
                          })),
                        )}
                      </>
                    )}
                    {edit.windows.map(([a, b]: number[], i: number) => (
                      <div key={i}>
                        {field(
                          "Доступно с · МСК",
                          "a" + i,
                          "datetime-local",
                          stamp(f.first_day, a),
                        )}
                        {field(
                          "До",
                          "b" + i,
                          "datetime-local",
                          stamp(f.first_day, b),
                        )}
                      </div>
                    ))}
                    <button
                      type="button"
                      onClick={() =>
                        open({
                          ...edit,
                          windows: [...edit.windows, [f.opens, f.closes]],
                        })
                      }
                    >
                      Добавить интервал
                    </button>
                    {edit.windows.length > 1 && (
                      <button
                        type="button"
                        onClick={() =>
                          open({ ...edit, windows: edit.windows.slice(0, -1) })
                        }
                      >
                        Убрать последний интервал
                      </button>
                    )}
                  </>
                )}
                {save}
                {edit.slot && !edit.move && (
                  <button
                    type="button"
                    onClick={() => open({ ...edit, move: true })}
                  >
                    Перенести
                  </button>
                )}
                {edit.status && !edit.move && (
                  <button
                    type="button"
                    onClick={() =>
                      confirm("Отменить мероприятие и все записи?") &&
                      change("admin/events/" + edit.id + "/cancel", "POST")
                    }
                  >
                    Отменить мероприятие
                  </button>
                )}
                {edit.id && !edit.move && (
                  <button
                    type="button"
                    onClick={() =>
                      confirm("Удалить запись?") &&
                      change("admin/" + kind + "/" + edit.id, "DELETE")
                    }
                  >
                    Удалить
                  </button>
                )}
              </form>
            </dialog>
          )}
        </main>
      </div>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
