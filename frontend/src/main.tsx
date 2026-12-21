import {type CSSProperties, type FormEvent, StrictMode, useEffect, useMemo, useState} from "react";

import {createRoot} from "react-dom/client";

import "./styles.css";

type Tab = "schedule" | "search" | "rooms" | "calendar" | "qa" | "settings";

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

interface Settings {
  group?: string;
  mode?: "day" | "group";
}

const SETTINGS_KEY = "tsu-settings";

function readSettings(): Settings {
  try {
    return JSON.parse(localStorage.getItem(SETTINGS_KEY) ?? "{}") as Settings;
  } catch {
    return {};
  }
}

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

const icons = {
  atom: "M12 12h.01M12 3c2.5 0 4 4 4 9s-1.5 9-4 9-4-4-4-9 1.5-9 4-9M4.2 7.5c1.3-2.2 5.500-1.500 9.800 1s6.900 5.800 5.800 8-5.500 1.500-9.800-1-6.900-5.800-5.800-8M19.8 7.5c1.3 2.2-1.5 5.5-5.8 8s-8.500 3.200-9.800 1 1.500-5.500 5.800-8 8.500-3.200 9.800-1",
  bell: "M6 16v-5a6 6 0 0 1 12 0v5l2 2H4zM10 21h4",
  book: "M5 4h14v16H7a2 2 0 0 1-2-2zM5 18a2 2 0 0 1 2-2h12",
  building: "M3 9l9-5 9 5zM5 10v8M10 10v8M14 10v8M19 10v8M3 20h18",
  calc: "M5 3h14v18H5zM8 7h8M8 12h1M12 12h.01M16 12h.01M8 16h1M12 16h.01M16 16h.01",
  calendar: "M4 5h16v15H4zM4 10h16M8 3v4M16 3v4M8 14h2M14 14h2M8 17h2",
  cap: "M2 9l10-5 10 5-10 5zM6 11.500V17c3 3 9 3 12 0v-5.500M22 9v6",
  chart: "M4 20V13h3v7zM10.500 20V5h3v15zM17 20V9h3v11z",
  door: "M6 3h12v18H6zM14 12h.01",
  gear: "M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6M10 3h4l.5 2.500 2 1 2.300-1 2 3.500-2 1.800v2.400l2 1.800-2 3.500-2.300-1-2 1-.5 2.500h-4l-.5-2.500-2-1-2.300 1-2-3.500 2-1.800v-2.400l-2-1.800 2-3.500 2.300 1 2-1z",
  info: "M12 11v6M12 7h.01",
  laptop: "M5 5h14v11H5zM2 19h20",
  left: "M15 5l-7 7 7 7",
  pin: "M12 21s7-6 7-12a7 7 0 0 0-14 0c0 6 7 12 7 12M12 7a2 2 0 1 0 0 4 2 2 0 0 0 0-4",
  right: "M9 5l7 7-7 7",
  search: "M10.500 4a6.500 6.500 0 1 0 0 13 6.500 6.500 0 0 0 0-13M15.500 15.500L20 20",
};

type IconName = keyof typeof icons;

function Icon({name}: Readonly<{name: IconName}>) {
  return (
    <svg aria-hidden="true" className="icon" viewBox="0 0 24 24">
      <path d={icons[name]} />
    </svg>
  );
}

function subjectIcon(subject: string): IconName {
  if (/матем|статист/i.test(subject)) return "calc";
  if (/программ|информ/i.test(subject)) return "laptop";
  if (/физик/i.test(subject)) return "atom";
  return "book";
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

    return ["schedule", "search", "rooms", "calendar", "qa", "settings"].includes(value)
      ? (value as Tab)
      : "schedule";
  });

  const [groups, setGroups] = useState<Group[]>([]);

  const [group, setGroup] = useState("");

  const [date, setDate] = useState("2026-12-20");

  const [mode, setMode] = useState<"day" | "group">(
    () => readSettings().mode ?? "day"
  );

  const [settings, setSettings] = useState<Settings>(readSettings);

  const [bellOpen, setBellOpen] = useState(false);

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

  const [viewMonth, setViewMonth] = useState<string | null>(null);

  const [loading, setLoading] = useState(false);

  const [error, setError] = useState("");

  const [notice, setNotice] = useState("");

  useEffect(() => {
    const onHashChange = () => {
      const value = location.hash.slice(1);

      if (["schedule", "search", "rooms", "calendar", "qa", "settings"].includes(value))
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

        const saved = readSettings().group;
        const initial = items.find((item) => item.group_code === saved) ?? items[0];

        if (initial) setGroup(initial.group_code);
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

  function saveSettings(next: Settings) {
    setSettings(next);
    if (next.group) setGroup(next.group);
    if (next.mode) setMode(next.mode);

    try {
      localStorage.setItem(SETTINGS_KEY, JSON.stringify(next));
    } catch {
      setNotice("Браузер не разрешил сохранить настройки.");
    }
  }

  function emptyState(icon: IconName, title: string, text: string) {
    return (
      <div className="empty-day">
        <Icon name={icon} />
        <strong>{title}</strong>
        <small>{text}</small>
      </div>
    );
  }

  function roomList() {
    if (!roomData) return null;
    if (roomData.matches.length === 0)
      return emptyState("door", "Аудитория свободна", "Занятий на эту дату не найдено.");

    return roomData.matches.map((match) => (
      <div key={match.room_normalized_code} className="room-block">
        <div className="room-head">
          <Icon name="building" />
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
          <span className="badge">Занятий: {match.lessons.length}</span>
        </div>
        <div className="lesson-list">
          {match.lessons.map((lesson, index) => (
            <article key={lesson.group_code + "-" + index} className="lesson">
              <div className="lesson-time">
                <span>{lesson.start_time ? lesson.start_time + " –" : "Пара"}</span>
                <span>{lesson.end_time ?? lesson.pair_number}</span>
              </div>
              <div className="lesson-card">
                <Icon name={subjectIcon(lesson.subject)} />
                <div className="lesson-info">
                  <strong>{lesson.subject}</strong>
                </div>
                <button className="link-button" onClick={() => openGroup(lesson.group_code)}>
                  {lesson.group_code}
                  <Icon name="right" />
                </button>
              </div>
            </article>
          ))}
        </div>
      </div>
    ));
  }

  function lessonCard(lesson: Lesson, index: number) {
    const room = lesson.room;
    const code = room?.raw_code ?? room?.normalized_code;

    return (
      <article key={lesson.lesson_id + "-" + index} className="lesson">
        <div className="lesson-time">
          <span>{lesson.start_time ? lesson.start_time + " –" : "Пара"}</span>
          <span>{lesson.end_time ?? lesson.pair_number}</span>
        </div>
        <div className="lesson-card">
          <Icon name={subjectIcon(lesson.subject)} />
          <div className="lesson-info">
            <strong>{lesson.subject}</strong>
            <span>{lesson.teacher ?? "Преподаватель не указан"}</span>
            <span>
              {[group, lesson.lesson_type, lesson.subgroup && "подгруппа " + lesson.subgroup]
                .filter(Boolean)
                .join(", ")}
            </span>
            {room?.building_address && <small>{room.building_address}</small>}
            {room?.address_status === "missing_address" && (
              <small>Адрес на сайте корпусов не найден</small>
            )}
            {room?.address_status === "unknown_building" && (
              <small>Код корпуса не распознан</small>
            )}
          </div>
          <div className="room-pill">
            <Icon name="pin" />
            <span>
              {code ? "Ауд. " + code : "Не указана"}
              {room?.building_label && <small>{room.building_label}</small>}
            </span>
          </div>
        </div>
      </article>
    );
  }

  function miniCalendar() {
    const shown = dayChoice === "tomorrow" && dayData ? dayData.tomorrow.date : date;
    const month = viewMonth ?? (shown > MAX_DATE ? date : shown).slice(0, 7);
    const [year, number] = month.split("-").map(Number);
    const offset = (new Date(year, number - 1, 1).getDay() + 6) % 7;
    const length = offset + new Date(year, number, 0).getDate();
    const title = new Intl.DateTimeFormat("ru-RU", {month: "long"}).format(
      new Date(year, number - 1, 1)
    );
    const current = calendar.find((item) => item.date === shown);
    const later = new Date(shown + "T12:00:00Z");

    later.setUTCDate(later.getUTCDate() + 7);

    const nextDate = later.toISOString().slice(0, 10);
    const next = calendar.find((item) => item.date === nextDate);
    const position = offset + Number(shown.slice(8)) - 1;

    return (
      <section className="panel mini-calendar">
        <div className="month-head">
          <button
            aria-label="Предыдущий месяц"
            disabled={month <= MIN_DATE.slice(0, 7)}
            onClick={() => setViewMonth(MIN_DATE.slice(0, 7))}
          >
            <Icon name="left" />
          </button>
          <h2>
            {title} {year}
          </h2>
          <button
            aria-label="Следующий месяц"
            disabled={month >= MAX_DATE.slice(0, 7)}
            onClick={() => setViewMonth(MAX_DATE.slice(0, 7))}
          >
            <Icon name="right" />
          </button>
        </div>
        <div className="mini-grid">
          {shown.startsWith(month) && (
            <i
              key="marker"
              aria-hidden="true"
              className="day-marker"
              style={
                {
                  "--col": position % 7,
                  "--row": Math.floor(position / 7),
                } as CSSProperties
              }
            />
          )}
          {[...weekdays, "Вс"].map((day) => (
            <span key={day}>{day}</span>
          ))}
          {Array.from({length: Math.ceil(length / 7) * 7}, (_, index) => {
            const day = new Date(Date.UTC(year, number - 1, index - offset + 1));
            const value = day.toISOString().slice(0, 10);

            return (
              <button
                key={value}
                className={value === shown ? "selected" : ""}
                disabled={!value.startsWith(month)}
                onClick={() => {
                  setDate(value);
                  setRoomDate(value);
                  setDayChoice("today");
                  setViewMonth(null);
                }}
              >
                {day.getUTCDate()}
              </button>
            );
          })}
        </div>
        {current && (
          <button
            className="week-card"
            disabled={!next}
            onClick={() => {
              setDate(nextDate);
              setDayChoice("today");
              setViewMonth(null);
            }}
          >
            <Icon name="calendar" />
            <span>
              <b>{current.parity_label}</b>
              {next && <small>Следующая: {next.parity_label.toLowerCase()}</small>}
            </span>
            <Icon name="right" />
          </button>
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
        <a className="brand" href="#schedule" onClick={() => setTab("schedule")}>
          <Icon name="cap" />
          <b>ТГУ</b>
        </a>
        <nav aria-label="Основная навигация">
          {(
            [
              {icon: "calendar", id: "schedule", label: "Расписание"},
              {icon: "door", id: "rooms", label: "Аудитории"},
              {icon: "search", id: "search", label: "Поиск"},
              {icon: "calendar", id: "calendar", label: "Календарь"},
              {icon: "chart", id: "qa", label: "Отчёт качества"},
            ] as {id: Tab; icon: IconName; label: string}[]
          ).map((item) => (
            <button
              key={item.id}
              className={tab === item.id ? "nav-link active" : "nav-link"}
              onClick={() => setTab(item.id)}
            >
              <Icon name={item.icon} />
              {item.label}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <button
            className={tab === "settings" ? "nav-link active" : "nav-link"}
            onClick={() => setTab("settings")}
          >
            <Icon name="gear" />
            Настройки
          </button>
        </div>
      </aside>
      <main className="main">
        <header className="topbar">
          <button
            aria-expanded={bellOpen}
            aria-label="Уведомления"
            onClick={() => setBellOpen(!bellOpen)}
          >
            <Icon name="bell" />
          </button>
          {bellOpen && <div className="popover">Новых уведомлений нет</div>}
        </header>
        <div className="content">
          {error && (
            <div className="alert error">
              <b>Не удалось выполнить запрос</b>
              <span>{error}</span>
              <button onClick={() => setError("")} aria-label="Закрыть">×</button>
            </div>
          )}
          {notice && (
            <div className="alert info">
              {notice}
              <button onClick={() => setNotice("")} aria-label="Закрыть">×</button>
            </div>
          )}
          {tab === "schedule" && (
            <>
              <div className="intro">
                <h1>Привет, студент!</h1>
                <p>Здесь вы можете посмотреть своё расписание и найти нужную информацию</p>
              </div>
              <div className="toolbar">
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
                  <span>Группа</span>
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
                    onChange={(event) => {
                      setDate(event.target.value);
                      setViewMonth(null);
                    }}
                  />
                </label>
              </section>
                <div className="segmented">
                  <button
                    className={mode === "day" ? "chosen" : ""}
                    onClick={() => setMode("day")}
                  >
                    День
                  </button>
                  <button
                    className={mode === "group" ? "chosen" : ""}
                    onClick={() => setMode("group")}
                  >
                    Неделя
                  </button>
                  <button onClick={() => setTab("calendar")}>Месяц</button>
                </div>
              </div>
              {loading && <div className="loading">Загружаем расписание…</div>}
              {mode === "day" && (
                <>
                  <div className="schedule-grid">
                    {miniCalendar()}
                    <section className="panel day-panel">
                      <div className="section-head">
                        <h2>
                          {activeDay
                            ? "Расписание на " + shortDate(activeDay.date)
                            : "Расписание"}
                        </h2>
                        {activeDay && (
                          <Parity label={activeDay.parity_label} value={activeDay.parity} />
                        )}
                      </div>
                      <div className="segmented small">
                        <button
                          className={dayChoice === "today" ? "chosen" : ""}
                          onClick={() => {
                            setDayChoice("today");
                            setViewMonth(null);
                          }}
                        >
                          Выбранный день
                        </button>
                        <button
                          className={dayChoice === "tomorrow" ? "chosen" : ""}
                          onClick={() => {
                            setDayChoice("tomorrow");
                            setViewMonth(null);
                          }}
                        >
                          Следующий день
                        </button>
                      </div>
                      {activeDay?.note === "две пары в одно время" && (
                        <p className="warning">
                          В одной половине расписания обнаружены две пары в одно время.
                        </p>
                      )}
                      {activeDay && activeDay.lessons.length > 0 ? (
                        <div key={activeDay.date} className="lesson-list">
                          {activeDay.lessons.map((lesson, index) => lessonCard(lesson, index))}
                        </div>
                      ) : (
                        <div className="empty-day">
                          <strong>Пар нет</strong>
                          <small>На эту дату занятий в расписании не найдено.</small>
                        </div>
                      )}
                    </section>
                    <aside className="widgets">
                      <form
                        className="quick-search"
                        onSubmit={(event) => {
                          setTab("search");
                          search(event);
                        }}
                      >
                        <h3>
                          <Icon name="search" />
                          Быстрый поиск
                        </h3>
                        <select
                          aria-label="Искать по"
                          value={searchField}
                          onChange={(event) =>
                            setSearchField(event.target.value as SearchField)
                          }
                        >
                          <option value="subject">По предмету</option>
                          <option value="teacher">По преподавателю</option>
                          <option value="room">По аудитории</option>
                        </select>
                        <input
                          aria-label="Поисковый запрос"
                          placeholder="Введите и нажмите Enter"
                          value={searchQuery}
                          onChange={(event) => setSearchQuery(event.target.value)}
                        />
                      </form>
                      <section className="panel info-card">
                        <h3>
                          <Icon name="info" />
                          Полезная информация
                        </h3>
                        <p>
                          Занятий в группе: {selected?.lessons_count ?? "—"}
                          <br />
                          На проверке: {selected?.deferred_cells_count ?? "—"}
                        </p>
                        {dayData && (
                          <a href={dayData.source_url} rel="noreferrer" target="_blank">
                            Открыть PDF
                          </a>
                        )}
                        <div aria-hidden="true" className="books">
                          <i />
                          <i />
                          <i />
                        </div>
                      </section>
                      <button className="rooms-card" onClick={() => setTab("rooms")}>
                        <Icon name="building" />
                        <span>
                          <b>Аудитории</b>
                          <small>Проверить занятость аудиторий</small>
                        </span>
                        <Icon name="right" />
                      </button>
                    </aside>
                  </div>
                  {dayData && (
                    <section className="panel week-panel">
                      <div className="section-head">
                        <div>
                          <span className="eyebrow"></span>
                          <h2>Понедельник — суббота</h2>
                        </div>
                        <small>Неделя выбранной даты</small>
                      </div>
                      <div className="week-grid">
                        {dayData.week.map((item) => (
                          <button
                            key={item.date}
                            className={
                              item.date === (dayChoice === "tomorrow" ? dayData.tomorrow.date : date) ? "week-day selected" : "week-day"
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
                  )}
                </>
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
                      Исходный PDF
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
                  <Icon name="search" />
                  Найти занятия
                </button>
              </form>
              {loading && <div className="loading">Ищем по расписанию…</div>}
              {!searchData && !loading && (
                <section className="panel">
                  {emptyState("search", "Начните поиск", "Введите предмет, фамилию или аудиторию.")}
                </section>
              )}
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
                    <div className="lesson-list">
                      {searchData.results.map((item, index) => (
                        <article key={item.group_code + "-" + index} className="lesson">
                          <div className="lesson-time">
                            <span>{item.day_of_week}</span>
                            <small>
                              {item.start_time
                                ? timeLabel(item.start_time, item.end_time)
                                : "Пара " + item.pair_number}
                            </small>
                          </div>
                          <div className="lesson-card">
                            <Icon name={subjectIcon(item.subject)} />
                            <div className="lesson-info">
                              <strong>{item.subject}</strong>
                              <span>{item.teacher ?? "Преподаватель не указан"}</span>
                              <span>{item.group_code}</span>
                            </div>
                            <div className="room-pill">
                              <Icon name="pin" />
                              {item.room_raw_code ?? "Не указана"}
                            </div>
                            <button
                              className="link-button"
                              onClick={() => openGroup(item.group_code)}
                            >
                              Открыть группу
                              <Icon name="right" />
                            </button>
                          </div>
                        </article>
                      ))}
                    </div>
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
                  <Icon name="search" />
                  Проверить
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
                  {roomList()}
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
                  <Icon name="calendar" />
                  Открыть расписание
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
                    <Icon name="search" />
                    Проверить на выбранную дату
                  </button>
                </form>
                {roomData && (
                  <div className="calendar-room-results">
                    {roomList()}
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
                      <Icon name="info" />
                      <span>Отложенные ячейки</span>
                      <b>{qa.deferred_cells_count}</b>
                      <small>Требуют проверки</small>
                    </div>
                    <div>
                      <Icon name="book" />
                      <span>Файлы не взяты</span>
                      <b>{qa.rejected_files_count}</b>
                      <small>Не включены в расписание</small>
                    </div>
                    <div>
                      <Icon name="chart" />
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
                            Открыть исходный файл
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
                            Источник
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
          {tab === "settings" && (
            <>
              <div className="intro">
                <h1>Настройки</h1>
                <p>Что показывать при открытии. Сохраняется в этом браузере.</p>
              </div>
              <section className="panel settings">
                <label>
                  <span>Моя группа</span>
                  <select
                    value={settings.group ?? ""}
                    onChange={(event) =>
                      saveSettings({...settings, group: event.target.value || undefined})
                    }
                  >
                    <option value="">Первая в списке</option>
                    {groups.map((item) => (
                      <option key={item.group_code} value={item.group_code}>
                        {item.group_code}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  <span>Вид расписания</span>
                  <select
                    value={settings.mode ?? "day"}
                    onChange={(event) =>
                      saveSettings({
                        ...settings,
                        mode: event.target.value as "day" | "group",
                      })
                    }
                  >
                    <option value="day">День</option>
                    <option value="group">Неделя</option>
                  </select>
                </label>
              </section>
            </>
          )}
          <footer>
            Сервис просмотра расписания · ТГУ{" "}
            <a
              href="https://tsutmb.ru/institutes/culture/obuchenie/raspisanie/"
              rel="noreferrer"
              target="_blank"
            >
              Источник расписания
            </a>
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
