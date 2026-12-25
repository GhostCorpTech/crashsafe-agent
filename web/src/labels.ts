import type { Trace, Run, Variant } from "./client";
export const titles = {
  en: { naive: "Naive", checkpoint: "Checkpoints", full: "Protected" },
  ru: { naive: "Наивный", checkpoint: "Чекпоинты", full: "Защищённый" },
};
export const options: Variant[] = ["naive", "checkpoint", "full"];
export const examples = ["damaged", "partial", "duplicate", "details"];
export const faults = ["drop_after", "kill", "freeze"] as const;
export const money = (minor: number, ru: boolean) =>
  new Intl.NumberFormat(ru ? "ru-RU" : "en-GB", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(minor / 100) + " ₽";
export const time = (ts: string) => new Date(ts).toISOString().slice(11, 23);
export const human = (s: string) => s.replaceAll("_", " ");
const statusText: Record<string, [string, string]> = {
  draft: ["Ready to start", "Можно запускать"],
  waiting_approval: ["Approval needed", "Нужно согласие"],
  deciding: ["Assessing request", "Модель проверяет заявку"],
  approved: ["Approved", "Подтверждено"],
  ready: ["Processing", "В работе"],
  succeeded: ["Completed", "Завершено"],
  needs_human: ["Manual review", "Ручной разбор"],
  failed: ["Refund failed", "Ошибка возврата"],
  rejected: ["Request declined", "Заявка отклонена"],
  need_info: ["More details needed", "Нужны данные"],
  cancelled: ["Cancelled", "Отменено"],
  decision_failed: ["Decision failed", "Ошибка решения"],
  decision_unknown: ["Decision uncertain", "Решение неизвестно"],
  recorded: ["Recorded decision", "Готовое решение"],
  reused: ["Decision reused", "Решение из журнала"],
  live: ["Live decision", "Решение модели"],
  drop_after: ["Drop response", "Оборвать ответ"],
  kill: ["Kill worker", "Убить процесс"],
  freeze: ["Freeze worker", "Заморозить"],
  queued: ["Queued", "В очереди"],
  armed: ["Armed", "Ожидает сбоя"],
  applied: ["Applied", "Сбой внесён"],
  too_late: ["Point passed", "Момент прошёл"],
  damaged: ["Damaged item", "Товар повреждён"],
  partial: ["Partial refund", "Частичный возврат"],
  duplicate: ["Already refunded", "Уже возвращено"],
  details: ["Amount missing", "Сумма неизвестна"],
  refund: ["Refund", "Возврат"],
  crm: ["CRM", "CRM"],
  mail: ["Email", "Письмо"],
  confirmed: ["Confirmed", "Подтверждено"],
  reconciled: ["Recovered", "Сверено"],
  lookup: ["Search", "Поиск"],
  send: ["Send", "Отправка"],
  replay: ["Replay", "Повтор"],
  empty: ["No match yet", "Пока не найдено"],
  unknown: ["Outcome unknown", "Исход неизвестен"],
  reject: ["Decline", "Отказ"],
  approve: ["Approve", "Одобрить"],
  posted: ["Posted", "Проведено"],
  matched: ["Found", "Найдено"],
  found: ["Found", "Найдено"],
  accepted: ["Accepted", "Принято"],
  replayed: ["Replayed", "Повтор по ключу"],
  recorded_payment: ["Recorded", "Записано"],
  lookup_empty: ["Not yet visible", "Пока не виден"],
  provider_auth: [
    "Provider authentication error",
    "Ошибка авторизации провайдера",
  ],
  provider_balance: [
    "Insufficient provider balance",
    "Недостаточно средств у провайдера",
  ],
  provider_limit: ["Provider quota exceeded", "Лимит провайдера"],
  invalid_decision: ["Invalid decision", "Некорректное решение"],
  manual_approval: ["Manual approval", "Ручное согласование"],
  session_expired: ["Session expired", "Сессия истекла"],
  invalid_demo_key: ["Invalid demo key", "Неверный ключ демо"],
  approval_expired: [
    "Plan changed. Confirm again.",
    "Сумма изменилась. Подтвердите заново.",
  ],
  queue_full: ["Queue is full", "Очередь заполнена"],
  live_disabled: ["Live requests are disabled", "Живые запросы отключены"],
  decision_unknown_error: [
    "Decision outcome is unknown",
    "Исход обращения неизвестен",
  ],
};
export function label(s: string, ru: boolean) {
  return statusText[s]?.[ru ? 1 : 0] || human(s);
}
export function describe(event: Trace, ru: boolean) {
  const t = (en: string, rus: string) => (ru ? rus : en);
  const d = event.details;
  const step = d.step ? label(String(d.step), ru) : "";
  switch (event.kind) {
    case "scenario_created":
      return t("Order checked", "Заказ проверен");
    case "claimed":
      return (
        t("Worker acquired lease", "Воркер получил аренду") + " · " + d.fence
      );
    case "status":
      return label(String(d.status), ru);
    case "decision":
      return (
        label(String(d.source), ru) + " · " + label(String(d.decision), ru)
      );
    case "fault":
      return label(String(d.fault), ru) + " · " + label(String(d.state), ru);
    case "plan":
    case "approved":
      return (
        t(
          event.kind === "plan" ? "Proposed" : "Approved",
          event.kind === "plan" ? "Предложено" : "Согласовано",
        ) +
        " · " +
        money(Number(d.amount_minor), ru)
      );
    case "effect_planned":
      return step + " · " + t("Intent saved", "Намерение записано");
    case "effect_attempt":
      return (
        step + " · " + label(String(d.kind_of_attempt), ru) + " × " + d.number
      );
    case "effect_result":
      return step + " · " + label(String(d.outcome), ru);
    case "effect_unknown":
      return step + " · " + label("unknown", ru);
    case "effect_confirmed":
      return step + " · " + label(String(d.state), ru);
    case "review":
      return step + " · " + label("needs_human", ru);
    default:
      return label(event.kind, ru);
  }
}
export function verdict(run: Run | undefined, count: number, ru: boolean) {
  const t = (en: string, rus: string) => (ru ? rus : en);
  if (!run) return t("Waiting for a refund", "Ожидание запуска");
  if (count > 1) return t("Duplicate refund", "Двойной возврат");
  if (run.status === "needs_human") return t("Manual review", "Ручной разбор");
  if (run.status === "succeeded" && count === 1)
    return t("Single refund", "Один возврат");
  return label(run.status, ru);
}
