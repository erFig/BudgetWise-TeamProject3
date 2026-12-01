// Typed calls to the BudgetWise v2 API. Every number shown in the app comes from these.

export type Goal = {
  id: string;
  name: string;
  why: string | null;
  target: number;
  saved: number;
  to_go: number;
  percent: number;
  created: string;
  deadline: string | null;
  deadline_text: string | null;
  days_left: number | null;
  state: "done" | "no_date" | "past_deadline" | "on_track" | "behind";
  week: {
    number: number;
    of: number | null;
    start: string;
    end: string;
    dates: string;
    added: number;
    plan: number | null;
    left: number | null;
    done: boolean;
    math: string | null;
  };
  schedule: {
    expected: number;
    behind_by: number;
    finished_weeks: number;
    math: string;
  } | null;
};

export type TestSession = {
  saved: boolean;
  cleared?: boolean;
  number: number | null;
  folder: string | null;
  saved_at: string;
  note: string | null;
  dev_log_was_on: boolean;
  goal: {
    name: string;
    target: number;
    saved: number;
    percent: number;
    state: string;
    week: number;
  } | null;
  data: {
    counts: Record<string, number>;
    spending_total: number;
    days_with_spending: number;
  };
  ai: {
    turns: number;
    answered_by_ai: number;
    fell_back: number;
    blocked: number;
    failed: number;
    calls: number;
    rejected: number;
    fixed_on_retry: number;
    gave_up: number;
    seconds_worst: number | null;
  };
};

export type Testing = {
  folder: string;
  dev_log_on: boolean;
  dev_log_file: string;
  sessions: TestSession[];
};

export type Action = {
  label: string;
  action?: "fund" | "log" | "retry";
  to?: string;
  amount?: number;
  text?: string;
};

export type Daily =
  | {
      kind: "question";
      date: string;
      day_text: string;
      title: string;
      message: string;
    }
  | { kind: "advice"; pending: true }
  | {
      kind: "advice";
      pending?: false;
      title: string;
      message: string;
      action: Action | null;
      source: string;
      focus?: string;
    };

export type Entry = {
  id: string;
  kind: "spend" | "income" | "fund";
  date: string;
  amount: number;
  title: string;
  category: string;
  note?: string | null;
  payment?: string;
  source: string;
  refund?: boolean;
};

export type Week = {
  start: string;
  spent: number;
  added_to_fund: number;
  days: { date: string; label: string; amount: number; future: boolean }[];
};

export type Home = {
  goal: Goal | null;
  daily: Daily;
  quick: { note: string; category: string; amount: number }[];
  recent: Entry[];
};

export type DraftItem = {
  amount: number;
  category: string | null;
  category_label: string | null;
  note: string;
  date: string;
  payment: "account" | "card";
};

export type Draft =
  | { intent: "spend"; items: DraftItem[]; message: string | null }
  | { intent: "income"; amount: number; date: string; note: string }
  | { intent: "fund_add" | "fund_take"; amount: number; date: string }
  | {
      intent: "goal";
      name: string | null;
      target: number | null;
      deadline: string | null;
      needs: string[];
    }
  | { intent: "unclear"; amount: number; date: string; note: string }
  | {
      intent: "afford";
      amount: number;
      afford: { text: string; days_later: number | null };
    }
  | { intent: "question" };

export type ChatReply = {
  type: "text" | "draft";
  text: string;
  source: string;
  draft?: Draft;
  actions: Action[];
  sources?: string[];
  seconds?: number;
};

export type ChatMsg = {
  id: string;
  role: "user" | "assistant";
  text: string;
  meta: ChatReply | null;
  created: string;
};

export type Cat = {
  id: string;
  label: string;
  amount: number;
  share: number;
  everyday: boolean;
};

export type Month = {
  month: string;
  label: string;
  name: string;
  is_current: boolean;
  start: string;
  end: string;
  range: string;
  total: number;
  count: number;
  categories: Cat[];
  top: Cat | null;
  top_everyday: Cat | null;
  biggest: {
    title: string;
    amount: number;
    date: string;
    date_text: string;
  } | null;
  frequent: { name: string; count: number; amount: number } | null;
  previous: {
    month: string;
    label: string;
    total: number;
    change: number;
  } | null;
  days: { date: string; day: number; amount: number }[];
  card_payments: number;
  has_card_import: boolean;
  money_in: { total: number; count: number };
  refunds: { total: number; count: number };
  transfers_out: number;
  left_over: number | null;
};

export type Import = {
  id: string;
  filename: string;
  kind: "bank" | "card";
  rows: number;
  added: number;
  skipped: number;
  first_date: string;
  last_date: string;
  created: string;
  why: string | null;
  counts: Record<string, number>;
  problems: Record<string, number>;
};

/** What one upload did. A duplicate file has only the first few fields. */
export type ImportResult = {
  id?: string;
  filename: string;
  duplicate_file: boolean;
  same_as?: string;
  added_on?: string;
  kind: "bank" | "card";
  why: string;
  rows: number;
  added: number;
  spending: number;
  income: number;
  refunds: number;
  transfers: number;
  card_payments: number;
  transfers_in: number;
  small_credits: number;
  already_had: number;
  matched_manual: number;
  unreadable: number;
  problems: Record<string, number>;
  first_date: string;
  last_date: string;
};

export type Review = {
  summary: string;
  points: string[];
  source: string;
  date: string;
  month: string;
} | null;

export type SpendingPage = {
  month: string;
  months: { id: string; label: string }[];
  summary: Month;
  entries: Entry[];
  review: Review;
  imports: Import[];
};

export type State = {
  today: string;
  has_goal: boolean;
  name: string | null;
  ai: { on: boolean; model: string | null };
  demo: boolean;
  categories: { id: string; label: string }[];
  default_payment: "account" | "card";
};

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    ...init,
    headers:
      init?.body instanceof FormData
        ? init.headers
        : { "Content-Type": "application/json", ...init?.headers },
  });
  if (!res.ok) {
    let msg = `Something went wrong (${res.status}).`;
    try {
      const j = await res.json();
      if (typeof j.detail === "string") msg = j.detail;
      else if (Array.isArray(j.detail) && j.detail[0]?.msg)
        msg = String(j.detail[0].msg).replace(/^Value error, /, "");
    } catch {
      /* not JSON */
    }
    throw new Error(msg);
  }
  return res.json();
}

const post = <T>(path: string, body?: unknown) =>
  call<T>(path, {
    method: "POST",
    body: body === undefined ? undefined : JSON.stringify(body),
  });

export const api = {
  state: () => call<State>("/state"),
  home: () => call<Home>("/home"),
  spending: (month?: string) =>
    call<SpendingPage>(`/spending${month ? `?month=${month}` : ""}`),
  profile: () => call<any>("/profile"),
  createGoal: (g: {
    name: string;
    target: number;
    deadline: string | null;
    saved: number;
    why?: string | null;
  }) => post<{ goal: Goal }>("/goal", g),
  patchGoal: (id: string, g: Record<string, unknown>) =>
    call<{ goal: Goal }>(`/goal/${id}`, {
      method: "PATCH",
      body: JSON.stringify(g),
    }),
  finishGoal: (id: string) => post(`/goal/${id}/finish`),
  fund: (f: {
    amount: number;
    direction: "add" | "take";
    date?: string;
    note?: string;
  }) => post<{ id: string; goal: Goal }>("/fund", f),
  spend: (
    items: {
      amount: number;
      category: string;
      note?: string;
      date?: string;
      payment: string;
    }[],
  ) => post<{ ids: string[]; total: number }>("/spending", { items }),
  income: (i: { amount: number; date?: string; note?: string }) =>
    post<{ id: string }>("/income", i),
  remove: (kind: string, id: string) =>
    call<{ kind: string; row: unknown }>(`/entry/${kind}/${id}`, {
      method: "DELETE",
    }),
  restore: (kind: string, row: unknown) =>
    post("/entry/restore", { kind, row }),
  read: (text: string) => post<Draft>("/read", { text }),
  chat: (text: string) => post<ChatReply>("/chat", { text }),
  chatHistory: () => call<{ messages: ChatMsg[] }>("/chat"),
  clearChat: () => call("/chat", { method: "DELETE" }),
  dailyAnswer: (answer: "nothing" | "logged" | "skip") =>
    post<Daily>("/daily/answer", { answer }),
  dailyAdvice: (refresh = false) =>
    post<Daily>(`/daily/advice${refresh ? "?refresh=true" : ""}`),
  upload: (file: File, kind: "auto" | "bank" | "card" = "auto") => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("kind", kind);
    return call<{ result: ImportResult; month: string | null }>("/import", {
      method: "POST",
      body: fd,
    });
  },
  removeImport: (id: string) =>
    call<{ filename: string; removed: number }>(`/imports/${id}`, {
      method: "DELETE",
    }),
  review: (month: string) => post<{ review: Review }>(`/review?month=${month}`),
  settings: (s: { name?: string; default_payment?: string }) =>
    call("/settings", { method: "PATCH", body: JSON.stringify(s) }),
  parseMoney: (text: string) =>
    post<{ amount: number | null; approx: boolean }>("/parse-money", { text }),
  sample: () => post("/sample"),
  reset: () => post<{ saved_to: string | null }>("/reset"),
  testing: () => call<Testing>("/testing"),
  snapshot: (note: string, clear: boolean) =>
    post<{ session: TestSession }>("/testing/snapshot", {
      note: note || null,
      clear,
    }),
};
