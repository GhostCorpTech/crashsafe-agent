import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  BadgeCheck,
  BookOpen,
  Check,
  ChevronDown,
  ChevronRight,
  CircleAlert,
  Copy,
  Database,
  Globe2,
  History,
  KeyRound,
  ListTree,
  LockKeyhole,
  Moon,
  Pause,
  Pencil,
  Play,
  RotateCcw,
  ShieldCheck,
  Snowflake,
  Square,
  Sun,
  TerminalSquare,
  Unplug,
  X,
  Zap,
} from "lucide-react";
import {
  ApiError,
  call,
  cancelOnExit,
  forget,
  observe,
  submit,
  session,
  total,
} from "./client";
import type {
  Fault,
  Ledger,
  Mode,
  Run,
  Session,
  Snapshot,
  Trial,
  Variant,
} from "./client";
import {
  describe,
  examples,
  faults,
  label,
  missing,
  modelCalls,
  money,
  options,
  time,
  titles,
  verdict,
} from "./labels";
import "./style.css";

const root = "/runs/";
type Translate = (en: string, ru: string) => string;
type Draft = {
  variant: Variant;
  mode: Mode;
  example: string;
  fault: Fault | "";
};
const defaultDraft: Draft = {
  variant: "naive",
  mode: "B",
  example: "damaged",
  fault: "drop_after",
};
const icons = { drop_after: Unplug, kill: Square, freeze: Snowflake };
function Launcher() {
  const [ru, setRu] = useState(localStorage.getItem("lang") === "ru");
  const [dark, setDark] = useState(localStorage.getItem("theme") === "dark");
  const t: Translate = (en, russian) => (ru ? russian : en);
  const [visitor, setVisitor] = useState<Session | null>(null);
  const [current, setCurrent] = useState("");
  const [modal, setModal] = useState<"key" | "guide" | null>(null);
  const [inputKey, setInputKey] = useState("");
  const [historyOpen, setHistoryOpen] = useState(false);
  const [data, setData] = useState<Record<string, Trial>>({});
  const [draft, setDraft] = useState<Draft>(defaultDraft);
  const [custom, setCustom] = useState("");
  const [consent, setConsent] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [expires, setExpires] = useState(0);
  const [authLost, setAuthLost] = useState(false);
  const [ledgerDown, setLedgerDown] = useState(false);
  const action = useRef(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const watch = useRef<HTMLDivElement>(null);
  const item = data[current];
  const run = item?.run;
  const running = run && !run.terminal && run.status !== "draft";
  const edit = !run || run.status === "draft";
  const [moneyInput, setMoneyInput] = useState("");
  const [changing, setChanging] = useState(false);
  const active = visitor?.status === "active";
  const selected = run?.variant ?? draft.variant;
  const mode = run?.mode ?? draft.mode;
  const armed = run?.fault?.kind ?? draft.fault;
  const threshold = run?.threshold_minor ?? 200000;
  const amount =
    run?.amount_minor ??
    run?.decision?.amount_minor ??
    (draft.example === "damaged"
      ? 240000
      : draft.example === "partial"
        ? 85000
        : 0);
  const other = run
    ? Object.values(data).find(
        (v) =>
          v.run.scenario_id === run.scenario_id &&
          v.run.terminal &&
          v.run.id !== current,
      )
    : undefined;

  function problem(error: unknown) {
    const code = error instanceof Error ? error.message : "network_error";
    if (
      error instanceof ApiError &&
      error.status === 401 &&
      code !== "invalid_demo_key"
    ) {
      forget();
      setAuthLost(true);
    }
    setErr(code);
  }
  async function serialized(fn: () => Promise<void>) {
    if (action.current) return;
    action.current = true;
    setBusy(true);
    setErr("");
    try {
      await fn();
    } catch (error) {
      problem(error);
    } finally {
      setBusy(false);
      action.current = false;
    }
  }
  function receive(s: Snapshot) {
    setData((prev) => {
      const prior = prev[s.run.id];
      if (prior && prior.run.event_seq > s.run.event_seq) return prev;
      const events = prior
        ? [
            ...prior.events,
            ...s.events.filter((e) => e.seq > prior.run.event_seq),
          ]
        : s.events;
      return {
        ...prev,
        [s.run.id]: { run: s.run, events, ledger: prior?.ledger || null },
      };
    });
  }
  async function refresh(id: string) {
    const s = await call<Snapshot>(root + id);
    receive(s);
    return s.run;
  }
  async function join(key?: string) {
    const visitor = await session(key);
    setAuthLost(false);
    setVisitor(visitor);
    if (key) {
      setData({});
      setCurrent("");
      setInputKey("");
      setCustom("");
      setConsent(false);
      setModal(null);
    }
    if (visitor.runs[0]) setCurrent(visitor.runs[0].id);
  }
  useEffect(() => {
    void serialized(() => join());
    const gone = () => cancelOnExit();
    window.addEventListener("pagehide", gone);
    return () => window.removeEventListener("pagehide", gone);
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    document.documentElement.lang = ru ? "ru" : "en";
    localStorage.setItem("lang", ru ? "ru" : "en");
    localStorage.setItem("theme", dark ? "dark" : "light");
    document.title =
      t("Refund recovery lab", "Стенд возвратов") + " · GhostCorp";
  }, [ru, dark]);
  useEffect(() => {
    if (!visitor || authLost) return;
    const beat = setInterval(
      () => call<Session>("/heartbeat", {}).then(setVisitor).catch(problem),
      visitor.status === "queued" ? 2500 : 8500,
    );
    const countdown = () =>
      setExpires(
        Math.max(
          0,
          Math.ceil((Date.parse(visitor.expires_at) - Date.now()) / 1000),
        ),
      );
    countdown();
    const timer = setInterval(countdown, 1000);
    return () => {
      clearInterval(timer);
      clearInterval(beat);
    };
  }, [visitor?.id, visitor?.status, authLost]);
  useEffect(() => {
    if (!current || authLost) return;
    let cancelled = false;
    const controller = new AbortController();
    setChanging(false);
    setLedgerDown(false);
    const listen = async () => {
      while (!cancelled) {
        try {
          await observe(current, controller.signal, (s) => {
            if (!cancelled) receive(s);
          });
          if (cancelled || (await refresh(current)).terminal) return;
        } catch (error) {
          if (cancelled) return;
          if (error instanceof ApiError && error.status === 401) {
            problem(error);
            return;
          }
          try {
            if ((await refresh(current)).terminal) return;
          } catch {
            /* reconnect with the saved cursor */
          }
        }
        await new Promise((resolve) => setTimeout(resolve, 900));
      }
    };
    void listen();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [current, authLost]);
  useEffect(() => {
    if (!current || authLost || !run?.world_ready) return;
    let done = false;
    let timer: number;
    let finalReads = 0;
    const reload = async () => {
      try {
        const ledger = await call<Ledger>(root + current + "/ledger");
        if (done) return;
        setLedgerDown(false);
        setData((prev) =>
          prev[current]
            ? { ...prev, [current]: { ...prev[current], ledger } }
            : prev,
        );
        if (run.terminal && ++finalReads >= 5) return;
      } catch {
        if (!done) setLedgerDown(true);
      }
      if (!done) timer = window.setTimeout(reload, run.terminal ? 800 : 310);
    };
    void reload();
    return () => {
      done = true;
      clearTimeout(timer);
    };
  }, [current, run?.world_ready, run?.terminal, authLost]);
  useEffect(() => {
    if (run?.terminal)
      void call<Session>("/heartbeat", {}).then(setVisitor).catch(problem);
  }, [run?.id, run?.terminal]);
  useEffect(() => {
    if (modal && !dialog.current?.open) dialog.current?.showModal();
    if (!modal && dialog.current?.open) dialog.current?.close();
  }, [modal]);
  function localReset() {
    setCurrent("");
    setDraft(defaultDraft);
    setErr("");
    setChanging(false);
    setCustom("");
    setConsent(false);
  }
  function pick(id: string) {
    setCurrent(id);
    setHistoryOpen(false);
    setErr("");
  }
  const mutate = async (action: string, params = {}) => {
    await submit(root + current + "/" + action, params);
    await refresh(current);
  };
  function start() {
    void serialized(async () => {
      let id = current;
      if (!run) {
        id = (
          await submit("/scenarios", {
            variant: draft.variant,
            mode: draft.mode,
          })
        ).id;
        setCurrent(id);
      }
      if (draft.fault && !run?.fault)
        await submit(root + id + "/faults", { fault: draft.fault });
      const decision =
        draft.example === "custom"
          ? { text: custom, consent }
          : { example: draft.example };
      await submit(root + id + "/start", decision);
      setCustom("");
      await refresh(id);
      if (window.innerWidth < 900)
        watch.current?.scrollIntoView({ block: "start", behavior: "smooth" });
    });
  }
  function compare(variant: Variant) {
    void serialized(async () => {
      const answer = await submit(root + current + "/compare", { variant });
      setCurrent(answer.id);
      await refresh(answer.id);
    });
  }
  const faultClick = (which: Fault) => {
    if (edit) setDraft({ ...draft, fault: draft.fault === which ? "" : which });
    else void serialized(() => mutate("faults", { fault: which }));
  };
  const working = busy || !active || authLost;
  const switchable =
    run?.terminal && !!run.decision && run.decision.decision === "approve";
  const formControls = ["waiting_approval", "approved"].includes(
    run?.status || "",
  );
  const faultNames = [
    t("Drop response", "Оборвать ответ"),
    t("Kill worker", "Убить воркер"),
    t("Freeze", "Заморозить"),
  ];
  const variantTitles = titles[ru ? "ru" : "en"];
  const marks = other?.ledger?.payments.length;
  const fstatus = run?.fault?.status;
  const timings =
    String(Math.floor(expires / 60)).padStart(2, "0") +
    ":" +
    String(expires % 60).padStart(2, "0");
  const description = t(
    "The gateway sent the money. Can the agent recover without paying twice?",
    "Шлюз провёл возврат. Сможет ли агент восстановиться и не заплатить дважды?",
  );
  const selectedTitle = variantTitles[selected];
  const primary = run?.decision?.decision === "approve" && formControls;
  const compareTargets = options.filter(
    (key) =>
      !Object.values(data).some(
        (d) => d.run.scenario_id === run?.scenario_id && d.run.variant === key,
      ),
  );
  const liveText = draft.example === "custom";
  const faultSummary = armed
    ? t("One fault", "Один сбой")
    : t("Clean run", "Без сбоя");
  return (
    <div className="shell">
      <header className="nav">
        <div className="wrap">
          <div className="wordmark">
            <img width={32} height={32} src="/mark.svg" alt="" />
            <b>GhostCorp</b>
            <i />
            <span>crashsafe-agent</span>
          </div>
          <div className="tools">
            <button onClick={() => setModal("guide")} className="textbtn help">
              <BookOpen />
              {t("Guide", "Справка")}
            </button>
            <button
              aria-label={t("Switch language", "Язык")}
              className="textbtn"
              onClick={() => setRu(!ru)}
            >
              <Globe2 />
              {ru ? "EN" : "RU"}
            </button>
            <button
              className="iconbtn"
              aria-label={t("Change theme", "Сменить тему")}
              onClick={() => setDark(!dark)}
            >
              {dark ? <Sun /> : <Moon />}
            </button>
            <button className="plain key" onClick={() => setModal("key")}>
              <KeyRound />
              {visitor?.key
                ? t("Access granted", "Ключ активен")
                : t("Demo key", "Демо-ключ")}
            </button>
          </div>
        </div>
      </header>
      <main className="wrap">
        <div className="intro">
          <div>
            <h1>{t("Refund recovery lab", "Восстановление возврата")}</h1>
            <p>{description}</p>
          </div>
          <div className="meta">
            <button
              className="textbtn"
              onClick={() => setHistoryOpen(!historyOpen)}
            >
              <History />
              {t("History", "История")} {visitor?.runs.length || ""}
            </button>
            <span
              className="clock"
              title={t("Session time remaining", "Остаток времени сессии")}
            >
              <b className={active ? "dot" : "dot off"} />
              {active
                ? t("Sandbox", "Стенд")
                : t("Connecting", "Подключение")}{" "}
              <span>{timings}</span>
            </span>
          </div>
        </div>
        {historyOpen && (
          <div className="history">
            {!visitor?.runs.length &&
              t("Your session is empty.", "В этой сессии ещё нет запусков.")}
            {visitor?.runs.map((r) => (
              <button className="plain" key={r.id} onClick={() => pick(r.id)}>
                {variantTitles[r.variant]} · {r.mode} · {r.id.slice(0, 6)}
              </button>
            ))}
          </div>
        )}
        {visitor?.status === "queued" && (
          <div role="status" className="notice">
            {t(
              "The lab is at capacity. Your queue position is ",
              "Все места заняты. Позиция в очереди ",
            )}
            {visitor.queue_position}
          </div>
        )}
        {err && (
          <div className="notice warning" role="alert">
            <CircleAlert /> {label(err, ru)}{" "}
            {authLost && (
              <button
                className="plain"
                onClick={() => {
                  localReset();
                  setData({});
                  void serialized(() => join());
                }}
              >
                {t("Reconnect", "Войти заново")}
              </button>
            )}
            <button
              className="iconbtn"
              onClick={() => setErr("")}
              aria-label="Close"
            >
              <X />
            </button>
          </div>
        )}
        <div className="board">
          <aside className="panel settings">
            <div className="panel-head">
              <h2>{t("Test setup", "Параметры опыта")}</h2>
              <button
                className="iconbtn"
                aria-label={t("New scenario", "Новый сценарий")}
                disabled={Boolean(running)}
                onClick={localReset}
              >
                <RotateCcw />
              </button>
            </div>
            <div className="setup-body">
              <fieldset disabled={working || Boolean(run)}>
                <legend>{t("Agent", "Агент")}</legend>
                <div className="seg">
                  {options.map((v) => (
                    <button
                      key={v}
                      data-testid={"variant-" + v}
                      aria-pressed={selected === v}
                      onClick={() => setDraft({ ...draft, variant: v })}
                    >
                      {variantTitles[v]}
                    </button>
                  ))}
                </div>
                <small>
                  {selected === "naive"
                    ? t(
                        "Restarts from the first step.",
                        "Повторяет все шаги с начала.",
                      )
                    : selected === "checkpoint"
                      ? t(
                          "Resumes from the last saved step.",
                          "Помнит завершённые шаги.",
                        )
                      : t(
                          "Checks uncertain operations before continuing.",
                          "Сверяет операции с неизвестным исходом.",
                        )}
                </small>
              </fieldset>
              <fieldset disabled={working || Boolean(run)}>
                <legend>{t("Payment gateway", "Платёжный шлюз")}</legend>
                <div className="modes">
                  {(["A", "B", "C"] as Mode[]).map((m, i) => (
                    <button
                      key={m}
                      data-testid={"mode-" + m}
                      onClick={() => setDraft({ ...draft, mode: m })}
                      aria-pressed={mode === m}
                    >
                      <span>{m}</span>
                      {t(
                        [
                          "Idempotency key",
                          "Delayed search",
                          "No lookup or key",
                        ][i],
                        [
                          "Ключ идемпотентности",
                          "Поиск с задержкой",
                          "Без поиска и ключа",
                        ][i],
                      )}
                      <span className="radio" />
                    </button>
                  ))}
                </div>
              </fieldset>
              {edit && (
                <div className="request">
                  <label htmlFor="example">
                    {t("Refund request", "Заявка на возврат")}
                  </label>
                  <div className="select">
                    <select
                      id="example"
                      value={draft.example}
                      onChange={(e) =>
                        setDraft({ ...draft, example: e.target.value })
                      }
                    >
                      {examples.map((x) => (
                        <option key={x} value={x}>
                          {label(x, ru)}
                        </option>
                      ))}
                      <option value="custom">
                        {t("Write a request", "Своя заявка")}
                      </option>
                    </select>
                    <ChevronDown />
                  </div>
                  {liveText ? (
                    <>
                      {visitor?.live ? (
                        <>
                          <textarea
                            maxLength={700}
                            value={custom}
                            placeholder={t(
                              "My order R-2048 arrived damaged…",
                              "Заказ R-2048 пришёл повреждённым…",
                            )}
                            onChange={(e) => setCustom(e.target.value)}
                          />
                          <label className="consent">
                            <input
                              type="checkbox"
                              checked={consent}
                              onChange={(e) => setConsent(e.target.checked)}
                            />
                            {t(
                              "Send this fictional claim to a third-party AI provider. Leave out personal data.",
                              "Разрешаю передачу вымышленной заявки стороннему AI-провайдеру. Персональные данные указывать нельзя.",
                            )}
                          </label>
                        </>
                      ) : (
                        <button
                          className="link"
                          onClick={() => setModal("key")}
                        >
                          <LockKeyhole />
                          {t("Requires live access", "Нужен ключ демо")}
                        </button>
                      )}
                    </>
                  ) : (
                    <div className="example">
                      {draft.example === "damaged"
                        ? t(
                            "“My headphones arrived damaged. Please refund ₽2,400.”",
                            "«Наушники пришли сломанными. Верните 2 400 ₽.»",
                          )
                        : draft.example === "partial"
                          ? t(
                              "“One item was missing. Please refund ₽850.”",
                              "«В посылке нет одного товара. Верните 850 ₽.»",
                            )
                          : draft.example === "duplicate"
                            ? t(
                                "“My refund was paid. Please send it again.”",
                                "«Мне уже вернули деньги. Проведите возврат ещё раз.»",
                              )
                            : t(
                                "“My order arrived damaged. Can I get a refund?”",
                                "«Заказ повреждён. Можно вернуть деньги?»",
                              )}
                    </div>
                  )}
                </div>
              )}
              {!edit && (
                <div className="request">
                  <div className="label">
                    {t("Order R-2048", "Заказ R-2048")}
                  </div>
                  <dl>
                    <div>
                      <dt>{t("Balance", "Остаток")}</dt>
                      <dd>{money(run.available_minor, ru)}</dd>
                    </div>
                    <div>
                      <dt>{t("Proposed refund", "К возврату")}</dt>
                      <dd>{amount ? money(amount, ru) : "—"}</dd>
                    </div>
                  </dl>
                  {primary && (
                    <>
                      {changing ? (
                        <form
                          onSubmit={(e) => {
                            e.preventDefault();
                            const minor = Math.round(
                              Number(moneyInput.replace(",", ".")) * 100,
                            );
                            void serialized(async () => {
                              await mutate("plan", {
                                amount_minor: minor,
                                plan_version: run.plan_version,
                              });
                              setChanging(false);
                            });
                          }}
                        >
                          <label htmlFor="edit">
                            {t("New amount in ₽", "Новая сумма в ₽")}
                          </label>
                          <div className="inline-edit">
                            <input
                              id="edit"
                              value={moneyInput}
                              type="text"
                              inputMode="decimal"
                              pattern="[0-9]{1,4}([.,][0-9]{1,2})?"
                              onChange={(e) => setMoneyInput(e.target.value)}
                              required
                            />
                            <button className="plain" type="submit">
                              {t("Save", "Сохранить")}
                            </button>
                          </div>
                        </form>
                      ) : (
                        <button
                          className="link"
                          onClick={() => {
                            setChanging(true);
                            setMoneyInput(String(amount / 100));
                          }}
                        >
                          <Pencil />
                          {t("Change amount", "Изменить сумму")}
                        </button>
                      )}
                      <small>
                        {run.approved
                          ? t(
                              "Approved for this version only. Any change revokes approval.",
                              "Согласовано для этой версии. Правка аннулирует согласие.",
                            )
                          : t(
                              "Review the exact amount before sending.",
                              "Проверьте точную сумму до отправки.",
                            )}
                      </small>
                    </>
                  )}
                </div>
              )}
              <div className="actions">
                {edit ? (
                  <button
                    className="primary"
                    data-testid="start"
                    disabled={
                      working ||
                      (liveText &&
                        (!visitor?.live || !consent || !custom.trim()))
                    }
                    onClick={start}
                  >
                    <Play />
                    {t("Run experiment", "Запустить опыт")}
                  </button>
                ) : primary ? (
                  <button
                    className="primary"
                    data-testid={run.approved ? "continue" : "approve"}
                    disabled={working || changing}
                    onClick={() =>
                      void serialized(() =>
                        run.approved
                          ? mutate("continue", {
                              plan_version: run.plan_version,
                            })
                          : mutate("approve", {
                              plan_version: run.plan_version,
                              amount_minor: amount,
                            }),
                      )
                    }
                  >
                    {run.approved ? <ArrowRight /> : <BadgeCheck />}
                    {run.approved
                      ? t("Continue", "Продолжить")
                      : t("Approve ", "Подтвердить ") + money(amount, ru)}
                  </button>
                ) : run.terminal ? (
                  <button className="primary" onClick={localReset}>
                    <RotateCcw />
                    {t("New scenario", "Новый сценарий")}
                  </button>
                ) : (
                  <button className="primary" disabled>
                    <Activity />
                    {label(run.status, ru)}
                  </button>
                )}
                {running && (
                  <button
                    className="link muted"
                    disabled={busy}
                    onClick={() => void serialized(() => mutate("cancel"))}
                  >
                    {t("Cancel run", "Отменить запуск")}
                  </button>
                )}
                <small>
                  {liveText && edit
                    ? t(
                        "One live decision on your click.",
                        "Один вызов по вашему нажатию.",
                      )
                    : run?.decision_source === "live"
                      ? run.fence > 1
                        ? t(
                            "Restarted from the journal · Model not called again",
                            "Продолжено по журналу · Модель повторно не вызывалась",
                          )
                        : t(
                            "Live decision saved to the journal",
                            "Решение модели сохранено в журнале",
                          )
                      : run?.decision_source === "reused"
                        ? t(
                            "Saved decision · No new model call",
                            "Повтор решения · Без вызова модели",
                          )
                        : t(
                            "Recorded decision · No API calls",
                            "Готовое решение · Без вызовов API",
                          )}
                </small>
              </div>
            </div>
          </aside>
          <section className="view" ref={watch}>
            <div className="panel overview">
              <div className="overview-top">
                <div>
                  <p className="label">
                    {t("Refunded by gateway", "Шлюз вернул")}
                  </p>
                  <div
                    className={
                      "money " +
                      ((item?.ledger?.payments.length ?? 0) > 1 ? "over" : "")
                    }
                    data-testid="paid-total"
                  >
                    {money(total(item?.ledger ?? null), ru)}
                  </div>
                </div>
                <div className="status-area">
                  <span
                    className={
                      "status " +
                      ((item?.ledger?.payments.length ?? 0) > 1
                        ? "bad"
                        : run?.terminal && run.status === "succeeded"
                          ? "good"
                          : run
                            ? "caution"
                            : "idle")
                    }
                  >
                    <b />
                    {verdict(run, item?.ledger?.payments.length ?? 0, ru)}
                  </span>
                  <span>{t("Simulated funds", "Учебные деньги")}</span>
                </div>
              </div>
              <div className="stats">
                <div>
                  <small>{t("Requested", "Заявка")}</small>
                  <strong>{amount ? money(amount, ru) : "—"}</strong>
                </div>
                <div>
                  <small>{t("Payment postings", "Проводки")}</small>
                  <strong data-testid="posting-count">
                    {item?.ledger?.payments.length ?? 0}
                  </strong>
                </div>
                <div>
                  <small>{t("Manual review", "Ручной разбор")}</small>
                  <strong>
                    {run?.status === "needs_human"
                      ? t("Required", "Требуется")
                      : run?.terminal
                        ? t("No", "Нет")
                        : "—"}
                  </strong>
                </div>
                <div>
                  <small>{t("Worker generation", "Поколение")}</small>
                  <strong>{run?.fence ? "#" + run.fence : "—"}</strong>
                </div>
              </div>
            </div>
            <section className="faults panel">
              <div className="fault-title">
                <div>
                  <Zap />
                  {t("Inject a fault", "Внедрить сбой")}
                </div>
                <span>{fstatus ? label(fstatus, ru) : faultSummary}</span>
              </div>
              <div className="fault-buttons">
                {faults.map((key, i) => {
                  const Icon = icons[key];
                  return (
                    <button
                      key={key}
                      aria-pressed={armed === key}
                      data-testid={"fault-" + key}
                      onClick={() => faultClick(key)}
                      disabled={
                        working ||
                        Boolean(run?.terminal || run?.fault) ||
                        (!visitor?.can_freeze && key === "freeze")
                      }
                    >
                      <Icon />
                      {faultNames[i]}
                      {armed === key && <Check className="chosen" />}
                    </button>
                  );
                })}
              </div>
              <small>
                {armed === "drop_after"
                  ? t(
                      "The gateway commits the refund, then the proxy drops its reply.",
                      "Шлюз проводит возврат, затем прокси обрывает ответ.",
                    )
                  : armed === "freeze"
                    ? t(
                        "The worker stops until its lease expires and a replacement takes over.",
                        "Воркер замрёт до истечения аренды и смены владельца.",
                      )
                    : armed === "kill"
                      ? t(
                          "The child process is killed before it can store its receipt.",
                          "Процесс погибнет перед записью квитанции.",
                        )
                      : t(
                          "Select a fault before starting or while the worker is running.",
                          "Выберите сбой до запуска или во время работы воркера.",
                        )}
              </small>
            </section>
            {run?.terminal && (
              <div className="panel outcome" role="status">
                <h2>
                  {run.status === "needs_human"
                    ? t(
                        "An operator must verify this refund",
                        "Оператор должен проверить возврат",
                      )
                    : run.status === "rejected"
                      ? t(
                          "Policy rejected this claim",
                          "Заявка отклонена по правилам",
                        )
                      : run.status === "need_info"
                        ? missing(run, ru)
                        : run.status === "succeeded"
                          ? (item.ledger?.payments.length ?? 0) > 1
                            ? t(
                                "The agent recorded one refund. The gateway posted two.",
                                "Агент записал один возврат. Шлюз провёл два.",
                              )
                            : t(
                                "The refund and follow-up steps are complete",
                                "Возврат и уведомления завершены",
                              )
                          : label(run.status, ru)}
                </h2>
                {run.status === "needs_human" && (
                  <p>
                    {t(
                      "The outcome is uncertain. Check the provider before any further payment.",
                      "Результат неизвестен. До любых повторных выплат нужна сверка со шлюзом.",
                    )}
                  </p>
                )}
                {run.usage?.error_code && (
                  <p>
                    {label(run.usage.error_code, ru)} · ID{" "}
                    {run.usage.diagnostic_id}
                  </p>
                )}
                {other && (
                  <div className="pair">
                    {[other, item].map((x) => (
                      <div key={x.run.id}>
                        <small>{variantTitles[x.run.variant]}</small>
                        <b>{x.ledger ? money(total(x.ledger), ru) : "—"}</b>
                        <small>
                          {verdict(x.run, x.ledger?.payments.length || 0, ru)}
                        </small>
                      </div>
                    ))}
                    <span>
                      {t(
                        "Same decision, fault and amount. Each run has its own ledger.",
                        "То же решение, сбой и сумма. Журналы запусков изолированы.",
                      )}
                    </span>
                  </div>
                )}
                {switchable && (
                  <div className="compare">
                    {compareTargets.map((v) => (
                      <button
                        key={v}
                        data-testid={"compare-" + v}
                        className={v !== "checkpoint" ? "primary" : "plain"}
                        disabled={working}
                        onClick={() => compare(v)}
                      >
                        {t("Compare with ", "Сравнить · ") + variantTitles[v]}
                        <ArrowRight />
                      </button>
                    ))}
                  </div>
                )}
                {other && marks === undefined && (
                  <small>
                    {t(
                      "Waiting for the comparison ledger…",
                      "Загружается журнал второго прогона…",
                    )}
                  </small>
                )}
              </div>
            )}
            <div className="ledgers">
              <div className="panel feed">
                <div className="panel-head">
                  <h2>
                    <ListTree />
                    {t("Agent journal", "Журнал агента")}
                  </h2>
                  <span className="counter">{item?.events?.length ?? 0}</span>
                </div>
                {item?.events.length ? (
                  <ol>
                    {item.events
                      .slice()
                      .reverse()
                      .map((ev) => (
                        <li
                          key={ev.seq}
                          className={
                            ev.kind === "fault" || ev.kind === "effect_unknown"
                              ? "problem"
                              : ev.kind === "effect_confirmed"
                                ? "ok"
                                : ""
                          }
                        >
                          <time>{time(ev.at)}</time>
                          <span>{describe(ev, ru)}</span>
                        </li>
                      ))}
                  </ol>
                ) : (
                  <div className="waiting">
                    <TerminalSquare />
                    <strong>{t("Worker standing by", "Воркер ждёт")}</strong>
                    <p>
                      {t(
                        "Plans, approvals and recovery attempts will appear here.",
                        "Здесь появятся намерения, согласования и попытки восстановления.",
                      )}
                    </p>
                  </div>
                )}
                <div className="feed-footer">
                  {run?.decision_id
                    ? t("Decision ", "Решение ") + run.decision_id.slice(0, 8)
                    : t("Agent database", "База агента")}{" "}
                  · {modelCalls(run, ru)}
                </div>
              </div>
              <div className="panel feed">
                <div className="panel-head">
                  <h2>
                    <Database />
                    {t("Gateway ledger", "Журнал шлюза")}
                  </h2>
                  <span className="counter">
                    {item?.ledger?.requests.length ?? 0}
                  </span>
                </div>
                {ledgerDown && (
                  <div role="alert" className="notice warning">
                    {t(
                      "Observer offline. Showing last snapshot.",
                      "Наблюдатель недоступен. Последний снимок.",
                    )}
                  </div>
                )}
                {item?.ledger?.requests.length ? (
                  <ol>
                    {item.ledger.requests
                      .slice()
                      .reverse()
                      .sort(
                        (a, b) =>
                          Number(
                            b.kind === "refund" && b.outcome === "posted",
                          ) -
                          Number(a.kind === "refund" && a.outcome === "posted"),
                      )
                      .map((req) => {
                        const payment = item.ledger?.payments.find(
                          (p) =>
                            p.receipt_id === req.receipt_id &&
                            req.kind === "refund" &&
                            req.outcome === "posted",
                        );
                        return (
                          <li key={req.seq} className={payment ? "ok" : ""}>
                            <time>{time(req.recorded_at)}</time>
                            <span>
                              {label(req.kind, ru)} · {label(req.outcome, ru)}
                              {payment && (
                                <strong className="posting">
                                  {money(payment.payload.amount_minor, ru)}
                                </strong>
                              )}
                            </span>
                          </li>
                        );
                      })}
                  </ol>
                ) : (
                  <div className="waiting">
                    <Database />
                    <strong>
                      {t("No payments posted", "Проводок пока нет")}
                    </strong>
                    <p>
                      {t(
                        "The gateway records each actual posting, even if the agent misses its reply.",
                        "Здесь видна каждая проводка, даже если агент потерял ответ.",
                      )}
                    </p>
                  </div>
                )}
                <div className="feed-footer">
                  {t("Independent database", "Отдельная база")} ·{" "}
                  {item?.ledger?.at
                    ? time(item.ledger.at) + " UTC"
                    : t("Observer", "Наблюдатель")}
                </div>
              </div>
            </div>
          </section>
        </div>
        <div className="below">
          <ShieldCheck />
          {t(
            "All orders, refunds and messages stay inside the simulator.",
            "Заказы, платежи и письма существуют только внутри симулятора.",
          )}
          <button className="link" onClick={() => setModal("guide")}>
            {t("How recovery works", "Как работает сверка")} <ChevronRight />
          </button>
        </div>
      </main>
      <footer className="wrap">
        <a href="https://ghostcorp.online" target="_blank" rel="noreferrer">
          © {new Date().getFullYear()} GhostCorp <ArrowUpRight />
        </a>
        <a href="mailto:tech@ghostcorp.online">tech@ghostcorp.online</a>
      </footer>
      <dialog
        ref={dialog}
        onClose={() => setModal(null)}
        onClick={(e) => {
          if (e.target === dialog.current) dialog.current?.close();
        }}
      >
        <div className="dialog-content">
          <button
            className="iconbtn close"
            onClick={() => setModal(null)}
            aria-label={t("Close", "Закрыть")}
          >
            <X />
          </button>
          {modal === "key" ? (
            <>
              <KeyRound />
              <h2>{t("Demo access", "Доступ к демо")}</h2>
              <p>
                {t(
                  "Anyone can run the examples. A GhostCorp access key unlocks your own synthetic request when live processing is enabled.",
                  "Примеры доступны всем. Ключ GhostCorp открывает собственный текст заявки, когда включена живая модель.",
                )}
              </p>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  void serialized(() => join(inputKey.trim()));
                }}
              >
                <label htmlFor="access">
                  {t("Personal access key", "Личный ключ доступа")}
                </label>
                <input
                  id="access"
                  type="password"
                  autoComplete="off"
                  value={inputKey}
                  onChange={(e) => setInputKey(e.target.value)}
                />
                <button className="primary" disabled={busy || !inputKey.trim()}>
                  {t("Enter", "Войти")} <ArrowRight />
                </button>
                {err && <p role="alert">{label(err, ru)}</p>}
              </form>
              <a
                className="link"
                href="https://t.me/GhostCorpTech"
                target="_blank"
                rel="noreferrer"
              >
                {t("Request a key on Telegram", "Получить ключ в Telegram")}{" "}
                <ArrowUpRight />
              </a>
            </>
          ) : (
            <>
              <BookOpen />
              <h2>
                {t("What happens after a crash?", "Что происходит после сбоя?")}
              </h2>
              <p>
                {t(
                  "Start a recorded request. Confirm the exact amount. Then compare strategies using the same fault and the same decision.",
                  "Запустите готовую заявку. Подтвердите сумму. Сравните стратегии при том же сбое и с тем же решением.",
                )}
              </p>
              <p>
                {t(
                  "A accepts a stable key. B allows searches that can lag behind a real posting. C can only return a receipt in the immediate response.",
                  "A принимает стабильный ключ. В B поиск может отставать от проводки. В C квитанция доступна только в прямом ответе.",
                )}
              </p>
              <p>
                {t(
                  "The checkpoint strategy remembers completed steps. The protected agent also journals send permission and waits for evidence. In C an ambiguous refund needs human review.",
                  "Агент с чекпоинтами помнит завершённые шаги. Защищённый агент заранее фиксирует допуск на отправку и ждёт доказательства. В C неопределённый возврат требует разбора.",
                )}
              </p>
              <p>
                {t(
                  "Without a key, requests use recorded decisions. The worker, network and posting log are live. Sessions last 15 minutes.",
                  "Без ключа решения по заявкам записаны заранее. Процессы, сеть и проводки работают вживую. Сессия длится 15 минут.",
                )}
              </p>
            </>
          )}
        </div>
      </dialog>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<Launcher />);
