import {type FormEvent, type ReactNode, StrictMode, useEffect, useMemo, useState} from "react";

import {createRoot} from "react-dom/client";

import "./styles.css";

type Tab = "schedule" | "search" | "rooms" | "calendar" | "qa";

type SearchField = "subject" | "teacher" | "room";

type Parity = "odd" | "even" | null;

interface Group {
  deferred_cells_count: number;
  education_level: string;
  faculty: string;
  faculty_slug: string;
  group_code: string;
  lessons_count: number;
  source_url: string;
}

interface Room {
  address_status: string | null;
  building_address: string | null;
  building_label: string | null;
  building_matched: boolean | null;
  building_number: number | null;
  normalized_code: string | null;
  raw_code: string | null;
  room_number: string | null;
}

interface Lesson {
  day_of_week: string;
  end_time: string | null;
  lesson_id: string;
  lesson_type: string | null;
  pair_number: number;
  room: Room | null;
  start_time: string | null;
  subgroup: string | null;
  subject: string;
  teacher: string | null;
  week_parity: string;
  weekday_index: number;
}

interface Day {
  date: string;
  day_of_week: string;
  lessons: Lesson[];
  note: string | null;
  parity: Parity;
  parity_label: string;
  weekday_index: number;
}

interface DayView {
  faculty: string;
  group_code: string;
  parity: Parity;
  parity_label: string;
  selected_date: string;
  source_url: string;
  today: Day;
  tomorrow: Day;
  week: Day[];
}

interface Half {
  lesson_type: string | null;
  room: Room | null;
  subgroup: string | null;
  subject: string;
  teacher: string | null;
}

interface Cell {
  both: Half | null;
  day_of_week: string;
  even: Half | null;
  odd: Half | null;
  pair_number: number;
  weekday_index: number;
}

interface GroupView {
  cells: Cell[];
  faculty: string;
  group_code: string;
  source_url: string;
}

interface SearchItem {
  day_of_week: string;
  end_time: string | null;
  group_code: string;
  pair_number: number;
  room_raw_code: string | null;
  start_time: string | null;
  subject: string;
  teacher: string | null;
  week_parity: string;
  weekday_index: number;
}

interface SearchResponse {
  field: SearchField;
  query: string;
  results: SearchItem[];
}

interface RoomLesson {
  end_time: string | null;
  group_code: string;
  pair_number: number;
  start_time: string | null;
  subject: string;
}

interface RoomMatch {
  address_status: string | null;
  building_address: string | null;
  building_label: string | null;
  building_number: number | null;
  lessons: RoomLesson[];
  room_normalized_code: string;
}

interface RoomResponse {
  input: string;
  matches: RoomMatch[];
  normalized: string;
}

interface CalendarDay {
  date: string;
  parity: Parity;
  parity_label: string;
  weekday_index: number;
}

interface Deferred {
  day_of_week: string | null;
  details: string | null;
  faculty: string;
  group_code: string;
  page_number: number;
  pair_number_raw: string | null;
  raw_room: string | null;
  raw_text: string;
  reason: string;
  row_index: number;
  source_url: string;
}

interface Rejected {
  faculty: string;
  file_id: string;
  group_code: string;
  reason: string;
  source_url: string;
  status: string;
}

interface QA {
  deferred_by_reason: Record<string, number>;
  deferred_cells: Deferred[];
  deferred_cells_count: number;
  rejected_files: Rejected[];
  rejected_files_count: number;
}

const MAX_DATE = "2026-12-31",
  MIN_DATE = "2026-11-01";

const weekdays = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб"];

const reasons: Record<string, string> = {
  pair_number_out_of_range: "Номер пары вне диапазона",
  slash_in_subject: "Слэш внутри названия предмета",
  two_fractions: "Две дроби в ячейке",
  unknown_pair_number: "Не удалось определить номер пары",
  unreadable_text: "Нечитаемый текст",
};

async function request<T>(path: string): Promise<T> {
  const response = await fetch("/api" + path, {headers: {Accept: "application/json"}});

  if (!response.ok) {
    let message = "Ошибка сервера (" + response.status + ")";

    try {
      const body = (await response.json()) as {detail?: string};

      message = body.detail ?? message;
    } catch {}

    throw new Error(message);
  }

  return (await response.json()) as T;
}

function dateLabel(value: string) {
  return new Intl.DateTimeFormat("ru-RU", {
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(new Date(value + "T12:00:00"));
}

function shortDate(value: string) {
  return new Intl.DateTimeFormat("ru-RU", {day: "numeric", month: "short"}).format(
    new Date(value + "T12:00:00")
  );
}

function timeLabel(start: string | null, end: string | null) {
  return start && end ? start + "–" + end : "Время не указано";
}

function roomLabel(room: Room | null) {
  if (!room) return "Аудитория не указана";

  return (
    (room.raw_code ?? room.normalized_code ?? "Аудитория не указана") +
    (room.building_label ? " · " + room.building_label : "")
  );
}

function Parity({label, value}: Readonly<{value: Parity; label: string}>) {
  return (
    <span
      className={
        "parity " +
        (value === "odd"
          ? "parity--odd"
          : value === "even"
            ? "parity--even"
            : "parity--unknown")
      }
    >
      {label}
    </span>
  );
}

function App() {
  const [tab, setTab] = useState<Tab>(() => {
    const value = location.hash.slice(1);

    return ["schedule", "search", "rooms", "calendar", "qa"].includes(value)
      ? (value as Tab)
      : "schedule";
  });

  const [groups, setGroups] = useState<Group[]>([]);

  const [group, setGroup] = useState("");

  const [date, setDate] = useState("2026-12-20");

  const [mode, setMode] = useState<"day" | "group">("day");

  const [dayChoice, setDayChoice] = useState<"today" | "tomorrow">("today");

  const [dayData, setDayData] = useState<DayView | null>(null);

  const [groupData, setGroupData] = useState<GroupView | null>(null);

  const [calendar, setCalendar] = useState<CalendarDay[]>([]);

  const [searchField, setSearchField] = useState<SearchField>("subject");

  const [searchQuery, setSearchQuery] = useState("");

  const [searchData, setSearchData] = useState<SearchResponse | null>(null);

  const [roomCode, setRoomCode] = useState("");

  const [roomDate, setRoomDate] = useState("2026-12-20");

  const [roomData, setRoomData] = useState<RoomResponse | null>(null);

  const [qa, setQa] = useState<QA | null>(null);

  const [loading, setLoading] = useState(false);

  const [error, setError] = useState("");

  const [notice, setNotice] = useState("");

  useEffect(() => {
    const onHashChange = () => {
      const value = location.hash.slice(1);

      if (["schedule", "search", "rooms", "calendar", "qa"].includes(value))
        setTab(value as Tab);
    };

    addEventListener("hashchange", onHashChange);

    return () => removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    if (location.hash !== "#" + tab) location.hash = tab;
  }, [tab]);

  const selected = useMemo(
    () => groups.find((item) => item.group_code === group) ?? null,
    [groups, group]
  );

  const faculties = useMemo(
    () =>
      [...new Set(groups.map((item) => item.faculty))].sort((a, b) =>
        a.localeCompare(b, "ru")
      ),
    [groups]
  );

  useEffect(() => {
    let isAlive = true;

    request<Group[]>("/groups")
      .then((items) => {
        if (!isAlive) return;

        setGroups(items);

        if (items.length > 0) setGroup(items[0].group_code);
        else
          setNotice(
            "Список групп пуст. Проверьте, загружены ли данные расписания в базу."
          );
      })
      .catch((error_) => {
        if (isAlive)
          setError(
            error_ instanceof Error ? error_.message : "Не удалось загрузить группы"
          );
      });

    return () => {
      isAlive = false;
    };
  }, []);

  useEffect(() => {
    let isAlive = true;

    request<CalendarDay[]>("/calendar?from_date=" + MIN_DATE + "&to_date=" + MAX_DATE)
      .then((items) => {
        if (isAlive) setCalendar(items);
      })
      .catch(() => {
        if (isAlive) setCalendar([]);
      });

    return () => {
      isAlive = false;
    };
  }, []);

  useEffect(() => {
    if (tab !== "schedule" || !group) return;

    let isAlive = true;

    setLoading(true);
    setError("");

    const path =
      mode === "day"
        ? "/groups/" + encodeURIComponent(group) + "/day?date_str=" + date
        : "/groups/" + encodeURIComponent(group);

    request<DayView | GroupView>(path)
      .then((result) => {
        if (!isAlive) return;

        if (mode === "day") setDayData(result as DayView);
        else setGroupData(result as GroupView);
      })
      .catch((error_) => {
        if (isAlive)
          setError(
            error_ instanceof Error ? error_.message : "Не удалось загрузить расписание"
          );
      })
      .finally(() => {
        if (isAlive) setLoading(false);
      });

    return () => {
      isAlive = false;
    };
  }, [tab, group, date, mode]);

  useEffect(() => {
    if (tab !== "qa") return;

    let isAlive = true;

    setLoading(true);
    setError("");

    request<QA>("/qa/report")
      .then((result) => {
        if (isAlive) setQa(result);
      })
      .catch((error_) => {
        if (isAlive)
          setError(
            error_ instanceof Error ? error_.message : "Не удалось загрузить отчёт"
          );
      })
      .finally(() => {
        if (isAlive) setLoading(false);
      });

    return () => {
      isAlive = false;
    };
  }, [tab]);

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError("");
    setSearchData(null);

    request<SearchResponse>(
      "/search?field=" + searchField + "&q=" + encodeURIComponent(searchQuery.trim())
    )
      .then(setSearchData)
      .catch((error_) =>
        setError(error_ instanceof Error ? error_.message : "Ошибка поиска")
      )
      .finally(() => setLoading(false));
  }

  function checkRoom(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError("");
    setRoomData(null);

    request<RoomResponse>(
      "/rooms/occupancy?code=" +
        encodeURIComponent(roomCode.trim()) +
        "&date_str=" +
        roomDate
    )
      .then(setRoomData)
      .catch((error_) =>
        setError(error_ instanceof Error ? error_.message : "Ошибка проверки аудитории")
      )
      .finally(() => setLoading(false));
  }

  function openGroup(code: string) {
    setGroup(code);
    setMode("day");
    setTab("schedule");
  }

  function chooseDate(value: string) {
    setDate(value);
    setRoomDate(value);
    setMode("day");
    setDayChoice("today");
    setTab("schedule");
  }

  function lessonCard(lesson: Lesson, index: number) {
    return (
      <article
        key={lesson.lesson_id + "-" + index}
        className="lesson"
      >
        <div className="lesson-time">
          <strong>{lesson.start_time ?? "Пара " + lesson.pair_number}</strong>
          <small>{lesson.end_time ?? "№ " + lesson.pair_number}</small>
        </div>
        <div className="lesson-info">
          <strong className="lesson-title">{lesson.subject}</strong>
          <div className="chips">
            {lesson.lesson_type && <span>{lesson.lesson_type}</span>}
            {lesson.subgroup && <span>Подгруппа: {lesson.subgroup}</span>}
          </div>
          <p>♙ {lesson.teacher ?? "Преподаватель не указан"}</p>
          <p>⌖ {roomLabel(lesson.room)}</p>
          {lesson.room?.building_address && <small>{lesson.room.building_address}</small>}
          {lesson.room?.address_status === "missing_address" && (
            <small>Адрес на сайте корпусов не найден</small>
          )}
          {lesson.room?.address_status === "unknown_building" && (
            <small>Код корпуса не распознан</small>
          )}
        </div>
        <b className="pair-number">{lesson.pair_number}</b>
      </article>
    );
  }

  function dayPanel(item: Day, title: string) {
    return (
      <section className="panel">
        <div className="section-head">
          <div>
            <span className="eyebrow">{title}</span>
            <h2>
              {item.day_of_week}, {dateLabel(item.date)}
            </h2>
          </div>
          <Parity
            label={item.parity_label}
            value={item.parity}
          />
        </div>
        {item.note === "две пары в одно время" && (
          <p className="warning">
            В одной половине расписания обнаружены две пары в одно время.
          </p>
        )}
        {item.lessons.length > 0 ? (
          <div className="lesson-list">{item.lessons.map((lesson, index) => lessonCard(lesson, index))}</div>
        ) : (
          <div className="empty-day">
            <span>☼</span>
            <strong>Пар нет</strong>
            <small>На эту дату занятий в расписании не найдено.</small>
          </div>
        )}
      </section>
    );
  }

  function halfView(half: Half | null) {
    if (!half) return <span className="no-lesson">Нет занятия</span>;

    return (
      <div className="half">
        <strong>{half.subject}</strong>
        {half.lesson_type && <span>{half.lesson_type}</span>}
        {half.teacher && <span>{half.teacher}</span>}
        {half.subgroup && <span>Подгруппа: {half.subgroup}</span>}
        {half.room && <span>{roomLabel(half.room)}</span>}
        {half.room?.building_address && <span>{half.room.building_address}</span>}
        {half.room?.address_status === "missing_address" && (
          <span>Адрес на сайте корпусов не найден</span>
        )}
        {half.room?.address_status === "unknown_building" && (
          <span>Код корпуса не распознан</span>
        )}
      </div>
    );
  }

  const activeDay = dayData
    ? dayChoice === "today"
      ? dayData.today
      : dayData.tomorrow
    : null;

  return (
    <div className="app">
      <aside className="sidebar">
        <a
          className="brand"
          href="#schedule"
          onClick={() => setTab("schedule")}
        >
          <span className="brand-mark">Р</span>
          <span>
            <b>Расписание</b>
            <small>Институт ТГУ</small>
          </span>
        </a>
        <div className="nav-caption">РАЗДЕЛЫ</div>
        <nav aria-label="Основная навигация">
          {(
            [
              {
                icon: (
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <rect x="3.5" y="5" width="17" height="16" rx="2.5" />
                    <path d="M7.5 3v4M16.5 3v4M3.5 9.5h17M8 13h2M14 13h2M8 17h2" />
                  </svg>
                ),
                id: "schedule",
                label: "Расписание",
              },
              {
                icon: (
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M6 3.5h9.5a2 2 0 0 1 2 2v13a2 2 0 0 1-2 2H6z" />
                    <path d="M6 3.5 3.5 5v14L6 20.5M14 8v8M17.5 7h2a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1h-2" />
                  </svg>
                ),
                id: "rooms",
                label: "Аудитории",
              },
              {
                icon: (
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <circle cx="10.8" cy="10.8" r="6.8" />
                    <path d="m16 16 4.5 4.5" />
                  </svg>
                ),
                id: "search",
                label: "Поиск занятий",
              },
              {
                icon: (
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <rect x="3.5" y="5" width="17" height="16" rx="2.5" />
                    <path d="M7.5 3v4M16.5 3v4M3.5 9.5h17M8 13h2M14 13h2M8 17h2M14 17h2" />
                  </svg>
                ),
                id: "calendar",
                label: "Календарь",
              },
              {
                icon: (
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M4 20.5V12h4v8.5M10 20.5V5h4v15.5M16 20.5V9h4v11.5" />
                    <path d="M3 20.5h18" />
                  </svg>
                ),
                id: "qa",
                label: "Отчёт качества",
              },
            ] as {id: Tab; icon: ReactNode; label: string}[]
          ).map((item) => (
            <button
              key={item.id}
              className={tab === item.id ? "nav-link active" : "nav-link"}
              onClick={() => setTab(item.id)}
            >
              <span className="nav-icon">{item.icon}</span>
              {item.label}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="source-status">
            <i />{" "}
            <span>
              <b>Данные института</b>
              <small>Очная форма обучения</small>
            </span>
          </div>
          <a
            href="https://tsutmb.ru/institutes/culture/obuchenie/raspisanie/"
            rel="noreferrer"
            target="_blank"
          >
            Источник расписания ↗
          </a>
        </div>
      </aside>
      <main className="main">
        <header className="topbar">
          <div>
            ТГУ <span>/</span>{" "}
            <b>
              {tab === "schedule"
                ? "Расписание"
                : tab === "search"
                  ? "Поиск занятий"
                  : tab === "rooms"
                    ? "Аудитории"
                    : tab === "calendar"
                      ? "Календарь"
                      : "Отчёт качества"}
            </b>
          </div>
          <span className="semester">Практика · 2026</span>
        </header>
        <div className="content">
          {error && (
            <div className="alert error">
              <b>Не удалось выполнить запрос</b>
              <span>{error}</span>
              <button onClick={() => setError("")}>×</button>
            </div>
          )}
          {notice && (
            <div className="alert info">
              {notice}
              <button onClick={() => setNotice("")}>×</button>
            </div>
          )}
          {tab === "schedule" && (
            <>
              <div className="intro">
                <div>
                  <span className="eyebrow">
                    ИНСТИТУТ ЭКОНОМИКИ, ИТ И КРЕАТИВНЫХ ИНДУСТРИЙ
                  </span>
                  <h1>Расписание занятий</h1>
                  <p>Всё расписание вашей группы — в одном месте.</p>
                </div>
                <div className="date-summary">
                  <small>Выбранная дата</small>
                  <b>{dateLabel(date)}</b>
                </div>
              </div>
              <section className="filters">
                <label>
                  <span>Факультет</span>
                  <select
                    value={selected?.faculty ?? ""}
                    onChange={(event) => {
                      const first = groups.find(
                        (item) => item.faculty === event.target.value
                      );

                      if (first) setGroup(first.group_code);
                    }}
                  >
                    <option
                      disabled
                      value=""
                    >
                      Выберите факультет
                    </option>
                    {faculties.map((item) => (
                      <option key={item}>{item}</option>
                    ))}
                  </select>
                </label>
                <label>
                  <span>Учебная группа</span>
                  <select
                    value={group}
                    onChange={(event) => setGroup(event.target.value)}
                  >
                    <option value="">Выберите группу</option>
                    {groups
                      .filter((item) => !selected || item.faculty === selected.faculty)
                      .map((item) => (
                        <option
                          key={item.group_code}
                          value={item.group_code}
                        >
                          {item.group_code}
                        </option>
                      ))}
                  </select>
                </label>
                <label>
                  <span>Дата</span>
                  <input
                    max={MAX_DATE}
                    min={MIN_DATE}
                    type="date"
                    value={date}
                    onChange={(event) => setDate(event.target.value)}
                  />
                </label>
              </section>
              <div className="toolbar">
                <div className="segmented">
                  <button
                    className={mode === "day" ? "chosen" : ""}
                    onClick={() => setMode("day")}
                  >
                    По дням
                  </button>
                  <button
                    className={mode === "group" ? "chosen" : ""}
                    onClick={() => setMode("group")}
                  >
                    Вся сетка группы
                  </button>
                </div>
                {mode === "day" && (
                  <div className="segmented">
                    <button
                      className={dayChoice === "today" ? "chosen" : ""}
                      onClick={() => setDayChoice("today")}
                    >
                      Выбранный день
                    </button>
                    <button
                      className={dayChoice === "tomorrow" ? "chosen" : ""}
                      onClick={() => setDayChoice("tomorrow")}
                    >
                      Следующий день
                    </button>
                  </div>
                )}
              </div>
              {loading && <div className="loading">Загружаем расписание…</div>}
              {mode === "day" && dayData && (
                <div className="schedule-grid">
                  <div>
                    {activeDay &&
                      dayPanel(
                        activeDay,
                        dayChoice === "today" ? "ВЫБРАННЫЙ ДЕНЬ" : "СЛЕДУЮЩИЙ ДЕНЬ"
                      )}
                    <section className="panel week-panel">
                      <div className="section-head">
                        <div>
                          <span className="eyebrow">ОБЗОР НЕДЕЛИ</span>
                          <h2>Понедельник — суббота</h2>
                        </div>
                        <small>Неделя выбранной даты</small>
                      </div>
                      <div className="week-grid">
                        {dayData.week.map((item) => (
                          <button
                            key={item.date}
                            className={
                              item.date === date ? "week-day selected" : "week-day"
                            }
                            onClick={() => setDate(item.date)}
                          >
                            <small>{weekdays[item.weekday_index - 1]}</small>
                            <b>{shortDate(item.date)}</b>
                            <span>
                              {item.lessons.length > 0
                                ? item.lessons.length + " пар"
                                : "Нет пар"}
                            </span>
                            <i className={item.lessons.length > 0 ? "has-lessons" : ""} />
                          </button>
                        ))}
                      </div>
                    </section>
                  </div>
                  <aside className="side-info panel">
                    <span className="eyebrow">ГРУППА</span>
                    <h3>{dayData.group_code}</h3>
                    <p>{dayData.faculty}</p>
                    <hr />
                    <small>Чётность недели</small>
                    <Parity
                      label={dayData.parity_label}
                      value={dayData.parity}
                    />
                    <hr />
                    <div className="stat">
                      <span>Занятий в группе</span>
                      <b>{selected?.lessons_count ?? "—"}</b>
                    </div>
                    <div className="stat">
                      <span>Отложено для проверки</span>
                      <b>{selected?.deferred_cells_count ?? "—"}</b>
                    </div>
                    <a
                      className="source-link"
                      href={dayData.source_url}
                      rel="noreferrer"
                      target="_blank"
                    >
                      Открыть исходный PDF ↗
                    </a>
                  </aside>
                </div>
              )}
              {mode === "group" && groupData && (
                <section className="panel">
                  <div className="section-head">
                    <div>
                      <span className="eyebrow">ПОЛНАЯ СЕТКА</span>
                      <h2>Группа {groupData.group_code}</h2>
                      <p>{groupData.faculty}</p>
                    </div>
                    <a
                      className="source-link"
                      href={groupData.source_url}
                      rel="noreferrer"
                      target="_blank"
                    >
                      Исходный PDF ↗
                    </a>
                  </div>
                  <div className="legend">
                    <span>● Нечётная неделя</span>
                    <span>● Чётная неделя</span>
                    <span>● Каждую неделю</span>
                  </div>
                  <div className="table-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>День</th>
                          <th>Пара</th>
                          <th>Нечётная</th>
                          <th>Чётная</th>
                          <th>Каждую неделю</th>
                        </tr>
                      </thead>
                      <tbody>
                        {groupData.cells.map((cell) => (
                          <tr key={cell.weekday_index + "-" + cell.pair_number}>
                            <td>{cell.day_of_week}</td>
                            <td>{cell.pair_number}</td>
                            <td>{halfView(cell.odd)}</td>
                            <td>{halfView(cell.even)}</td>
                            <td>{halfView(cell.both)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>
              )}
            </>
          )}
          {tab === "search" && (
            <>
              <div className="intro">
                <div>
                  <span className="eyebrow">ПО ВСЕМ ГРУППАМ ИНСТИТУТА</span>
                  <h1>Поиск занятий</h1>
                  <p>Найдите пару по предмету, преподавателю или аудитории.</p>
                </div>
              </div>
              <form
                className="tool-form"
                onSubmit={search}
              >
                <label>
                  <span>Искать по</span>
                  <select
                    value={searchField}
                    onChange={(event) =>
                      setSearchField(event.target.value as SearchField)
                    }
                  >
                    <option value="subject">Предмету</option>
                    <option value="teacher">Преподавателю</option>
                    <option value="room">Аудитории</option>
                  </select>
                </label>
                <label className="grow">
                  <span>Поисковый запрос</span>
                  <input
                    placeholder="Введите часть названия или фамилии"
                    value={searchQuery}
                    onChange={(event) => setSearchQuery(event.target.value)}
                  />
                </label>
                <button
                  className="primary"
                  disabled={!searchQuery.trim() || loading}
                  type="submit"
                >
                  Найти занятия →
                </button>
              </form>
              {loading && <div className="loading">Ищем по расписанию…</div>}
              {searchData && (
                <section className="panel results">
                  <div className="section-head">
                    <div>
                      <span className="eyebrow">РЕЗУЛЬТАТЫ</span>
                      <h2>Найдено: {searchData.results.length}</h2>
                    </div>
                    <small>«{searchData.query}»</small>
                  </div>
                  {searchData.results.length > 0 ? (
                    searchData.results.map((item, index) => (
                      <div
                        key={
                          item.group_code +
                          "-" +
                          item.weekday_index +
                          "-" +
                          item.pair_number +
                          "-" +
                          index
                        }
                        className="result-row"
                      >
                        <div>
                          <b>{item.day_of_week}</b>
                          <small>Пара {item.pair_number}</small>
                        </div>
                        <div>
                          <strong>{item.subject}</strong>
                          <small>
                            {item.teacher ?? "Преподаватель не указан"} ·{" "}
                            {item.group_code} ·{" "}
                            {item.room_raw_code ?? "Аудитория не указана"}
                          </small>
                        </div>
                        <b className="result-time">
                          {timeLabel(item.start_time, item.end_time)}
                        </b>
                        <button
                          className="link-button"
                          onClick={() => openGroup(item.group_code)}
                        >
                          Открыть группу ↗
                        </button>
                      </div>
                    ))
                  ) : (
                    <div className="empty-day">
                      <strong>Ничего не найдено</strong>
                      <small>Попробуйте изменить запрос или выбрать другое поле.</small>
                    </div>
                  )}
                </section>
              )}
            </>
          )}
          {tab === "rooms" && (
            <>
              <div className="intro">
                <div>
                  <span className="eyebrow">ЗАНЯТОСТЬ ПО ДАТЕ</span>
                  <h1>Аудитории</h1>
                  <p>Проверьте, какие группы занимаются в выбранной аудитории.</p>
                </div>
              </div>
              <form
                className="tool-form"
                onSubmit={checkRoom}
              >
                <label className="grow">
                  <span>Код аудитории из расписания</span>
                  <input
                    placeholder="Например, 501 - К9"
                    value={roomCode}
                    onChange={(event) => setRoomCode(event.target.value)}
                  />
                </label>
                <label>
                  <span>Дата</span>
                  <input
                    max={MAX_DATE}
                    min={MIN_DATE}
                    type="date"
                    value={roomDate}
                    onChange={(event) => setRoomDate(event.target.value)}
                  />
                </label>
                <button
                  className="primary"
                  disabled={!roomCode.trim() || loading}
                  type="submit"
                >
                  Проверить →
                </button>
              </form>
              <p className="form-hint">
                Пробелы и дефисы не влияют на поиск. Если указан только номер аудитории,
                будут показаны совпадения во всех корпусах.
              </p>
              {roomData && (
                <section className="panel results">
                  <div className="section-head">
                    <div>
                      <span className="eyebrow">ЗАНЯТОСТЬ</span>
                      <h2>{dateLabel(roomDate)}</h2>
                    </div>
                    <small>{roomData.matches.length} аудиторий</small>
                  </div>
                  {roomData.matches.length > 0 ? (
                    roomData.matches.map((match) => (
                      <div
                        key={match.room_normalized_code}
                        className="room-block"
                      >
                        <div className="room-head">
                          <div>
                            <h3>{match.building_label ?? match.room_normalized_code}</h3>
                            <small>
                              {match.building_address ??
                                (match.address_status === "missing_address"
                                  ? "Адрес на сайте корпусов не найден"
                                  : match.address_status === "unknown_building"
                                    ? "Корпус не распознан"
                                    : "Адрес не указан")}
                            </small>
                          </div>
                          <span>{match.lessons.length} занятий</span>
                        </div>
                        {match.lessons.map((lesson, index) => (
                          <div
                            key={
                              lesson.group_code + "-" + lesson.pair_number + "-" + index
                            }
                            className="room-row"
                          >
                            <b>{lesson.start_time ?? "Пара " + lesson.pair_number}</b>
                            <span>{lesson.subject}</span>
                            <button
                              className="link-button"
                              onClick={() => openGroup(lesson.group_code)}
                            >
                              {lesson.group_code} ↗
                            </button>
                          </div>
                        ))}
                      </div>
                    ))
                  ) : (
                    <div className="empty-day">
                      <strong>Аудитория свободна</strong>
                      <small>Занятий на выбранную дату не найдено.</small>
                    </div>
                  )}
                </section>
              )}
            </>
          )}
          {tab === "calendar" && (
            <>
              <div className="intro">
                <div>
                  <span className="eyebrow">НОЯБРЬ — ДЕКАБРЬ 2026</span>
                  <h1>Календарь</h1>
                  <p>Выберите дату, чтобы открыть расписание группы.</p>
                </div>
              </div>
              <section className="panel calendar-panel">
                {["2026-11", "2026-12"].map((month) => {
                  const [year, number] = month.split("-").map(Number);

                  const first = new Date(year, number - 1, 1);

                  const count = new Date(year, number, 0).getDate();

                  const offset = (first.getDay() + 6) % 7;

                  return (
                    <div
                      key={month}
                      className="month"
                    >
                      <h2>
                        {new Intl.DateTimeFormat("ru-RU", {
                          month: "long",
                          year: "numeric",
                        }).format(first)}
                      </h2>
                      <div className="calendar-grid">
                        {[...weekdays, "Вс"].map((day) => (
                          <span
                            key={day}
                            className="calendar-weekday"
                          >
                            {day}
                          </span>
                        ))}
                        {Array.from({length: offset}, (_, index) => (
                          <i key={"blank-" + index} />
                        ))}
                        {Array.from({length: count}, (_, index) => {
                          const value = month + "-" + String(index + 1).padStart(2, "0");

                          const info = calendar.find((item) => item.date === value);

                          return (
                            <button
                              key={value}
                              className={
                                "calendar-date " +
                                (value === date ? "selected" : "") +
                                (info?.parity === "odd" ? " odd" : "") +
                                (info?.parity === "even" ? " even" : "")
                              }
                              onClick={() => chooseDate(value)}
                            >
                              <b>{index + 1}</b>
                              <small>
                                {info?.parity === "odd"
                                  ? "Н"
                                  : info?.parity === "even"
                                    ? "Ч"
                                    : "—"}
                              </small>
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  );
                })}
                <div className="legend">
                  <span>● Нечётная неделя</span>
                  <span>● Чётная неделя</span>
                  <span>● Неделя не определена</span>
                </div>
              </section>
              <div className="calendar-choice">
                <span>
                  Выбрана дата <b>{dateLabel(date)}</b>
                </span>
                <button
                  className="primary"
                  onClick={() => chooseDate(date)}
                >
                  Открыть расписание →
                </button>
              </div>
              <section className="panel calendar-room">
                <div className="section-head">
                  <div>
                    <span className="eyebrow">ПРОВЕРКА ЗАНЯТОСТИ</span>
                    <h2>Найти свободную аудиторию</h2>
                  </div>
                </div>
                <form
                  className="tool-form"
                  onSubmit={checkRoom}
                >
                  <label className="grow">
                    <span>Код аудитории из файла</span>
                    <input
                      placeholder="Например, 501 - К9"
                      value={roomCode}
                      onChange={(event) => setRoomCode(event.target.value)}
                    />
                  </label>
                  <button
                    className="primary"
                    disabled={!roomCode.trim() || loading}
                    type="submit"
                  >
                    Проверить на выбранную дату →
                  </button>
                </form>
                {roomData && (
                  <div className="calendar-room-results">
                    {roomData.matches.length > 0 ? (
                      roomData.matches.map((match) => (
                        <div
                          key={match.room_normalized_code}
                          className="room-block"
                        >
                          <div className="room-head">
                            <div>
                              <h3>
                                {match.building_label ?? match.room_normalized_code}
                              </h3>
                              <small>
                                {match.building_address ??
                                  (match.address_status === "missing_address"
                                    ? "Адрес на сайте корпусов не найден"
                                    : match.address_status === "unknown_building"
                                      ? "Корпус не распознан"
                                      : "Адрес не указан")}
                              </small>
                            </div>
                            <span>{match.lessons.length} занятий</span>
                          </div>
                          {match.lessons.map((lesson, index) => (
                            <div
                              key={
                                lesson.group_code + "-" + lesson.pair_number + "-" + index
                              }
                              className="room-row"
                            >
                              <b>{lesson.start_time ?? "Пара " + lesson.pair_number}</b>
                              <span>{lesson.subject}</span>
                              <button
                                className="link-button"
                                onClick={() => openGroup(lesson.group_code)}
                              >
                                {lesson.group_code} ↗
                              </button>
                            </div>
                          ))}
                        </div>
                      ))
                    ) : (
                      <div className="empty-day">
                        <strong>Занятий не найдено</strong>
                        <small>На выбранную дату аудитория свободна.</small>
                      </div>
                    )}
                  </div>
                )}
              </section>
            </>
          )}
          {tab === "qa" && (
            <>
              <div className="intro">
                <div>
                  <span className="eyebrow">СЛУЖЕБНАЯ ИНФОРМАЦИЯ</span>
                  <h1>Отчёт качества данных</h1>
                  <p>Отложенные ячейки и файлы, которые не удалось обработать.</p>
                </div>
              </div>
              {loading && <div className="loading">Загружаем отчёт…</div>}
              {qa && (
                <>
                  <div className="qa-stats">
                    <div>
                      <span>Отложенные ячейки</span>
                      <b>{qa.deferred_cells_count}</b>
                      <small>Требуют проверки</small>
                    </div>
                    <div>
                      <span>Файлы не взяты</span>
                      <b>{qa.rejected_files_count}</b>
                      <small>Не включены в расписание</small>
                    </div>
                    <div>
                      <span>Причин откладывания</span>
                      <b>{Object.keys(qa.deferred_by_reason).length}</b>
                      <small>Категории QA</small>
                    </div>
                  </div>
                  <section className="panel results">
                    <div className="section-head">
                      <div>
                        <span className="eyebrow">СТАТИСТИКА</span>
                        <h2>Причины откладывания</h2>
                      </div>
                    </div>
                    {Object.entries(qa.deferred_by_reason)
                      .sort((a, b) => b[1] - a[1])
                      .map(([reason, count]) => (
                        <div
                          key={reason}
                          className="reason"
                        >
                          <span>{reasons[reason] ?? reason}</span>
                          <b>{count}</b>
                          <i>
                            <em
                              style={{
                                width:
                                  (qa.deferred_cells_count
                                    ? (count / qa.deferred_cells_count) * 100
                                    : 0) + "%",
                              }}
                            />
                          </i>
                        </div>
                      ))}
                  </section>
                  <section className="panel results">
                    <div className="section-head">
                      <div>
                        <span className="eyebrow">ДЛЯ ПРОВЕРКИ</span>
                        <h2>Отложенные ячейки</h2>
                      </div>
                      <small>{qa.deferred_cells.length} записей</small>
                    </div>
                    {qa.deferred_cells.length > 0 ? (
                      qa.deferred_cells.map((cell, index) => (
                        <details
                          key={
                            cell.group_code +
                            "-" +
                            cell.page_number +
                            "-" +
                            cell.row_index +
                            "-" +
                            index
                          }
                          className="qa-item"
                        >
                          <summary>
                            <b>{cell.group_code}</b>
                            <span>
                              {cell.day_of_week ?? "День не определён"} ·{" "}
                              {cell.pair_number_raw ?? "Пара не определена"}
                            </span>
                            <small>{reasons[cell.reason] ?? cell.reason}</small>
                          </summary>
                          <p>Факультет: {cell.faculty}</p>
                          <p>Страница PDF: {cell.page_number}</p>
                          <p>Исходный текст: {cell.raw_text || "Нет текста"}</p>
                          {cell.details && <p>Комментарий: {cell.details}</p>}
                          <a
                            href={cell.source_url}
                            rel="noreferrer"
                            target="_blank"
                          >
                            Открыть исходный файл ↗
                          </a>
                        </details>
                      ))
                    ) : (
                      <p>Отложенных ячеек нет.</p>
                    )}
                  </section>
                  <section className="panel results">
                    <div className="section-head">
                      <div>
                        <span className="eyebrow">ИСТОЧНИКИ</span>
                        <h2>Файлы не взяты</h2>
                      </div>
                      <small>{qa.rejected_files.length} файлов</small>
                    </div>
                    {qa.rejected_files.length > 0 ? (
                      qa.rejected_files.map((file) => (
                        <div
                          key={file.file_id}
                          className="rejected"
                        >
                          <b>{file.group_code}</b>
                          <span>
                            {file.faculty} · {file.reason}
                          </span>
                          <a
                            href={file.source_url}
                            rel="noreferrer"
                            target="_blank"
                          >
                            Источник ↗
                          </a>
                        </div>
                      ))
                    ) : (
                      <p>Все обнаруженные файлы обработаны.</p>
                    )}
                  </section>
                </>
              )}
            </>
          )}
          <footer>
            Сервис просмотра расписания · ТГУ{" "}
            <span>Данные опубликованного расписания института</span>
          </footer>
        </div>
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
