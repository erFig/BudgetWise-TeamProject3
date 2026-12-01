import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
} from "recharts";
import { toast } from "sonner";
import {
  AlertCircle,
  CreditCard,
  FileUp,
  Landmark,
  PiggyBank,
  ReceiptText,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  Upload,
  Wallet,
  X,
} from "lucide-react";
import {
  api,
  type Entry,
  type Import,
  type ImportResult,
  type SpendingPage,
} from "@/lib/api";
import { CatIcon, catInfo } from "@/lib/categories";
import { cn, longDay, money, shortDay } from "@/lib/format";
import { Card, Dots, Skeleton } from "@/components/ui";
import { EntryRow } from "@/components/Entries";
import { useSheets } from "@/components/Sheets";

const tooltipStyle = {
  borderRadius: 12,
  border: "1px solid rgb(var(--line))",
  background: "rgb(var(--surface))",
};

export default function Spending() {
  const [params, setParams] = useSearchParams();
  const month = params.get("month") ?? undefined;
  const { data, isLoading } = useQuery({
    queryKey: ["spending", month ?? "latest"],
    queryFn: () => api.spending(month),
    placeholderData: (prev) => prev, // keep the page (and the upload result) on screen while a month loads
  });
  const { openLog } = useSheets();
  if (isLoading || !data) return <Skeleton className="h-96" />;
  const m = data.summary;
  const empty = m.count === 0;
  const pick = (id: string) =>
    setParams(id === data.months[0]?.id ? {} : { month: id });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="eyebrow">Spending</p>
          <h1 className="text-[1.9rem] font-bold leading-tight">
            Where your money goes
          </h1>
        </div>
        <button
          className="btn-primary"
          onClick={() => openLog({ tab: "spend" })}
        >
          <ReceiptText size={17} /> Log spending
        </button>
      </div>

      {data.months.length > 1 && (
        <div className="flex flex-wrap gap-2" role="tablist" aria-label="Month">
          {data.months.map((x) => (
            <button
              key={x.id}
              role="tab"
              aria-selected={x.id === data.month}
              onClick={() => pick(x.id)}
              className={cn("pick", x.id === data.month && "pick-on")}
            >
              {x.label}
            </button>
          ))}
        </div>
      )}

      <div className="grid gap-3 sm:grid-cols-3">
        <Tile
          label={`Spent in ${m.name}${m.is_current ? " so far" : ""}`}
          value={money(m.total)}
          sub={
            m.previous
              ? `${money(Math.abs(m.previous.change))} ${m.previous.change > 0 ? "more" : "less"} than ${m.previous.label}`
              : m.range
          }
        />
        <Tile
          label="Purchases"
          value={String(m.count)}
          sub={
            !m.count
              ? "Nothing logged yet"
              : m.refunds.count
                ? `Plus ${plural(m.refunds.count, "refund")} of ${money(m.refunds.total)}`
                : `Average ${money(m.total / m.count)} each`
          }
        />
        <Tile
          label="Biggest category"
          value={m.top ? m.top.label : "—"}
          sub={
            m.top
              ? `${money(m.top.amount)}, ${m.top.share}% of the total`
              : "Nothing logged yet"
          }
        />
      </div>

      <div className="grid items-start gap-5 lg:grid-cols-12">
        <div className="space-y-5 lg:col-span-8">
          {empty ? (
            <Card title={`Nothing logged in ${m.name}`}>
              <p className="text-muted">
                Log what you spend, or upload a bank or card statement, and
                you'll see where your money goes.
              </p>
            </Card>
          ) : (
            <>
              <Review data={data} />
              <Categories data={data} />
              <DayByDay data={data} />
            </>
          )}
        </div>
        <div className="space-y-5 lg:col-span-4">
          <UploadCard data={data} />
          <InAndOut m={m} />
        </div>
      </div>

      <Entries entries={data.entries} title={`Everything in ${m.label}`} />
    </div>
  );
}

function InAndOut({ m }: { m: SpendingPage["summary"] }) {
  const so = m.is_current ? " so far" : "";
  return (
    <Card title={`Money in and out, ${m.name}`} aside={<Wallet size={17} />}>
      {m.money_in.count ? (
        <dl className="num space-y-1.5 text-[0.95rem]">
          <div className="flex justify-between">
            <dt className="text-muted">Money in{so}</dt>
            <dd className="font-semibold">{money(m.money_in.total)}</dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-muted">Spent{so}</dt>
            <dd className="font-semibold">−{money(m.total)}</dd>
          </div>
          {m.left_over !== null && (
            <div className="flex justify-between border-t border-line pt-1.5">
              <dt className="font-semibold">
                {m.left_over >= 0 ? "Left over" : "Spent more than came in"}
              </dt>
              <dd
                className={cn(
                  "font-display text-[1.25rem] font-bold",
                  m.left_over >= 0 ? "text-forest" : "text-berry",
                )}
              >
                {money(Math.abs(m.left_over))}
              </dd>
            </div>
          )}
        </dl>
      ) : (
        <p className="text-[0.92rem] text-muted">
          No money in logged for {m.name}. Paychecks, gigs and tips go in with{" "}
          <strong>Money in</strong> on the Home page, or come from a bank
          statement.
        </p>
      )}
      {(m.transfers_out > 0 || m.card_payments > 0) && (
        <p className="mt-3 text-[0.8rem] text-faint">
          Not counted as spending:{" "}
          {[
            m.transfers_out > 0 && `${money(m.transfers_out)} moved to savings`,
            m.card_payments > 0 &&
              `${money(m.card_payments)} paid to credit cards`,
          ]
            .filter(Boolean)
            .join(", ")}
          . It's your own money moving between accounts.
        </p>
      )}
    </Card>
  );
}

function Tile({
  label,
  value,
  sub,
}: {
  label: string;
  value: string;
  sub: string;
}) {
  return (
    <div className="card p-4">
      <p className="text-[0.82rem] font-medium text-muted">{label}</p>
      <p className="num mt-1 truncate font-display text-[1.6rem] font-bold leading-tight">
        {value}
      </p>
      <p className="num truncate text-[0.8rem] text-faint">{sub}</p>
    </div>
  );
}

function Review({ data }: { data: SpendingPage }) {
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false);
  const asked = useRef<string | null>(null);
  const r = data.review;
  const write = async () => {
    setBusy(true);
    try {
      await api.review(data.month);
      await qc.invalidateQueries({ queryKey: ["spending"] });
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => {
    // write it on its own the first time a month is opened, or when its numbers changed
    if (!r && data.summary.count && asked.current !== data.month) {
      asked.current = data.month;
      void write();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [r, data.month]);
  return (
    <section className="hero rounded-3xl p-6 shadow-soft sm:p-7">
      <div className="flex items-start justify-between gap-3">
        <p className="eyebrow flex items-center gap-1.5 text-white/60">
          <Sparkles size={14} /> Your AI review of {data.summary.name}
        </p>
        {r && (
          <button
            onClick={() => void write()}
            disabled={busy}
            className="btn h-9 bg-white/10 px-3 text-[0.85rem] text-white hover:bg-white/15"
          >
            {busy ? <Dots /> : <RefreshCw size={15} />} Rewrite
          </button>
        )}
      </div>
      {r ? (
        <>
          <p className="num mt-2 font-display text-[1.3rem] font-semibold leading-snug">
            {r.summary}
          </p>
          <ul className="mt-4 space-y-2.5">
            {r.points.map((p, i) => (
              <li
                key={i}
                className="num flex gap-3 text-[0.96rem] text-white/85"
              >
                <span className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-white/15 text-[0.78rem] font-bold">
                  {i + 1}
                </span>
                {p}
              </li>
            ))}
          </ul>
          <p className="mt-4 text-[0.78rem] text-white/50">
            {r.source === "ai"
              ? "Written by your AI coach from the numbers on this page. Every amount was checked."
              : "Written from the numbers on this page."}
          </p>
        </>
      ) : (
        <div className="mt-3 flex items-center gap-2 text-white/80">
          <Dots /> Reading your {data.summary.name} spending…
        </div>
      )}
    </section>
  );
}

function Categories({ data }: { data: SpendingPage }) {
  const m = data.summary;
  return (
    <Card title="By category" aside={`${money(m.total)} total`}>
      <div className="grid items-center gap-6 sm:grid-cols-[200px_1fr]">
        <div className="relative mx-auto h-[200px] w-[200px]">
          <ResponsiveContainer>
            <PieChart>
              <Pie
                data={m.categories}
                dataKey="amount"
                nameKey="label"
                innerRadius={62}
                outerRadius={94}
                paddingAngle={m.categories.length > 1 ? 1.5 : 0}
                stroke="none"
              >
                {m.categories.map((c) => (
                  <Cell key={c.id} fill={catInfo(c.id).hue} />
                ))}
              </Pie>
              <Tooltip
                formatter={(v: number) => money(v)}
                contentStyle={tooltipStyle}
              />
            </PieChart>
          </ResponsiveContainer>
          <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
            <div>
              <p className="text-[0.75rem] text-muted">{m.name}</p>
              <p className="num font-display text-lg font-bold">
                {money(m.total)}
              </p>
            </div>
          </div>
        </div>
        <ul className="space-y-2.5">
          {m.categories.map((c) => (
            <li key={c.id} className="flex items-center gap-3">
              <CatIcon id={c.id} size={14} />
              <div className="min-w-0 flex-1">
                <div className="flex justify-between gap-2 text-[0.92rem]">
                  <span className="truncate font-medium">{c.label}</span>
                  <span className="num shrink-0">
                    <span className="font-semibold">{money(c.amount)}</span>{" "}
                    <span className="text-faint">· {c.share}%</span>
                  </span>
                </div>
                <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-sunken">
                  <div
                    className="h-full rounded-full"
                    style={{
                      width: `${c.share}%`,
                      background: catInfo(c.id).hue,
                    }}
                  />
                </div>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </Card>
  );
}

function DayByDay({ data }: { data: SpendingPage }) {
  const m = data.summary;
  const rows = m.days.map((d) => ({ ...d, label: shortDay(d.date) }));
  // label every day when there are only a few, otherwise about once a week
  const step = rows.length <= 10 ? 0 : Math.ceil(rows.length / 5) - 1;
  return (
    <Card title="Day by day" aside={m.range}>
      <div className="h-48">
        <ResponsiveContainer>
          <BarChart
            data={rows}
            margin={{ left: 12, right: 12, top: 4, bottom: 0 }}
          >
            <XAxis
              dataKey="label"
              tickLine={false}
              axisLine={false}
              interval={step}
              tick={{ fontSize: 12, fill: "rgb(var(--muted))" }}
            />
            <Tooltip
              cursor={{ fill: "rgb(var(--sunken))" }}
              formatter={(v: number) => [money(v), "Spent"]}
              contentStyle={tooltipStyle}
            />
            <Bar
              dataKey="amount"
              radius={[5, 5, 0, 0]}
              fill="rgb(var(--forest))"
              maxBarSize={56}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </Card>
  );
}

type Upload = {
  key: string;
  file: File;
  status: "reading" | "done" | "failed";
  result?: ImportResult;
  error?: string;
};

const plural = (n: number, one: string, many = one + "s") =>
  `${n} ${n === 1 ? one : many}`;

function UploadCard({ data }: { data: SpendingPage }) {
  const qc = useQueryClient();
  const [, setParams] = useSearchParams();
  const [uploads, setUploads] = useState<Upload[]>([]);
  const [drag, setDrag] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const busy = uploads.some((u) => u.status === "reading");
  const patch = (key: string, u: Partial<Upload>) =>
    setUploads((all) => all.map((x) => (x.key === key ? { ...x, ...u } : x)));

  const send = async (
    file: File,
    key: string,
    kind: "auto" | "bank" | "card" = "auto",
  ) => {
    try {
      const r = await api.upload(file, kind);
      patch(key, { status: "done", result: r.result });
      return r.month;
    } catch (e) {
      patch(key, { status: "failed", error: (e as Error).message });
      return null;
    }
  };

  // Several files can be dropped at once. They are read one after another, so two
  // statements that overlap never race each other.
  const run = async (files: File[]) => {
    if (!files.length) return;
    const batch = files.map((file, i) => ({
      key: `${Date.now()}-${i}-${file.name}`,
      file,
      status: "reading" as const,
    }));
    setUploads((all) => [...batch, ...all].slice(0, 12));
    let month: string | null = null;
    for (const u of batch) month = (await send(u.file, u.key)) ?? month;
    await qc.invalidateQueries();
    if (month) setParams({ month });
    if (input.current) input.current.value = "";
  };

  const switchKind = async (u: Upload) => {
    const r = u.result;
    if (!r?.id) return;
    patch(u.key, { status: "reading" });
    await api.removeImport(r.id);
    await send(u.file, u.key, r.kind === "card" ? "bank" : "card");
    await qc.invalidateQueries();
  };

  return (
    <Card title="Add a statement" aside={<FileUp size={18} />}>
      <p className="text-[0.9rem] text-muted">
        Download a CSV from your bank or card website and drop it here. Add as
        many as you like: BudgetWise works out which is a bank account and which
        is a credit card, and never counts the same money twice.
      </p>
      <button
        onClick={() => input.current?.click()}
        disabled={busy}
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          void run([...e.dataTransfer.files]);
        }}
        className={cn(
          "mt-4 flex w-full flex-col items-center gap-2 rounded-2xl border-2 border-dashed border-line px-4 py-7 text-center transition-colors hover:border-forest/50 hover:bg-forest-soft/40",
          drag && "border-forest bg-forest-soft/60",
        )}
      >
        <span className="grid h-11 w-11 place-items-center rounded-xl bg-forest-soft text-forest">
          {busy ? <Dots /> : <Upload size={20} />}
        </span>
        <span className="font-semibold">
          {busy ? "Reading…" : "Choose CSV files"}
        </span>
        <span className="text-[0.82rem] text-muted">or drag them here</span>
      </button>
      <input
        ref={input}
        type="file"
        accept=".csv,text/csv,.txt"
        multiple
        hidden
        onChange={(e) => void run([...(e.target.files ?? [])])}
      />

      {uploads.length > 0 && (
        <ul className="mt-4 space-y-2.5" aria-label="Files you just added">
          {uploads.map((u) => (
            <UploadResult
              key={u.key}
              u={u}
              onSwitch={() => void switchKind(u)}
              onDismiss={() =>
                setUploads((all) => all.filter((x) => x.key !== u.key))
              }
            />
          ))}
        </ul>
      )}

      {data.imports.length > 0 && <YourFiles files={data.imports} />}
    </Card>
  );
}

function UploadResult({
  u,
  onSwitch,
  onDismiss,
}: {
  u: Upload;
  onSwitch: () => void;
  onDismiss: () => void;
}) {
  const r = u.result;
  const tone =
    u.status === "failed"
      ? "bg-berry/10"
      : r?.duplicate_file
        ? "bg-marigold/15"
        : u.status === "done"
          ? "bg-forest-soft"
          : "bg-sunken";
  const Icon =
    u.status === "failed" || r?.duplicate_file
      ? AlertCircle
      : r?.kind === "card"
        ? CreditCard
        : r
          ? Landmark
          : FileUp;
  const added =
    r && !r.duplicate_file
      ? [
          r.spending && plural(r.spending, "purchase"),
          r.income && plural(r.income, "money-in", "money-in"),
          r.refunds && plural(r.refunds, "refund"),
        ]
          .filter(Boolean)
          .join(" · ")
      : "";
  const notes: string[] = [];
  if (r && !r.duplicate_file) {
    if (r.transfers)
      notes.push(
        `${plural(r.transfers, "transfer")} (credit card payments or money to savings) kept, but not counted as spending.`,
      );
    if (r.card_payments)
      notes.push(
        `${plural(r.card_payments, "card payment")} left out. Paying off a card isn't spending, and your bank statement already shows the payment.`,
      );
    if (r.transfers_in)
      notes.push(
        `${plural(r.transfers_in, "transfer")} from your other accounts left out, since it's your own money moving.`,
      );
    if (r.small_credits)
      notes.push(
        `${plural(r.small_credits, "small credit")} we couldn't name left out.`,
      );
    if (r.already_had)
      notes.push(
        `${plural(r.already_had, "row")} already here from another file, so skipped.`,
      );
    if (r.matched_manual)
      notes.push(
        `${plural(r.matched_manual, "row")} matched something you typed by hand, so it wasn't added twice.`,
      );
    if (r.unreadable)
      notes.push(
        `${plural(r.unreadable, "row")} couldn't be read: ${Object.entries(
          r.problems,
        )
          .map(([why, n]) => `${n} ${why}`)
          .join(", ")}.`,
      );
  }
  return (
    <li className={cn("rounded-2xl p-3.5 text-[0.88rem]", tone)}>
      <div className="flex items-start gap-2.5">
        <Icon
          size={17}
          className={cn(
            "mt-0.5 shrink-0",
            u.status === "failed"
              ? "text-berry"
              : r?.duplicate_file
                ? "text-marigold"
                : "text-forest",
          )}
        />
        <div className="min-w-0 flex-1">
          <p className="truncate font-semibold">{u.file.name}</p>
          {u.status === "reading" && <p className="text-muted">Reading…</p>}
          {u.status === "failed" && (
            <p className="mt-0.5 text-ink">{u.error}</p>
          )}
          {r?.duplicate_file && (
            <p className="mt-0.5 text-ink">
              You already added this file
              {r.same_as && r.same_as !== u.file.name ? ` as ${r.same_as}` : ""}
              , so nothing new was added.
            </p>
          )}
          {r && !r.duplicate_file && u.status === "done" && (
            <>
              <p className="num text-[0.8rem] text-muted">
                {shortDay(r.first_date)} – {shortDay(r.last_date)}
              </p>
              <p className="mt-1 font-semibold text-forest">
                {added
                  ? `Added ${added}`
                  : r.added
                    ? "Added transfers only"
                    : "Nothing new to add"}
              </p>
              <p className="mt-0.5 text-ink">
                Read as a{" "}
                <b>{r.kind === "card" ? "credit card" : "bank account"}</b>
                {r.why && r.why !== "you chose it"
                  ? `, because ${r.why}.`
                  : "."}{" "}
                <button
                  className="font-semibold text-forest underline underline-offset-2"
                  onClick={onSwitch}
                >
                  Not right? Read it as a{" "}
                  {r.kind === "card" ? "bank account" : "credit card"}
                </button>
              </p>
              {notes.length > 0 && (
                <ul className="mt-1.5 space-y-0.5 text-[0.82rem] text-muted">
                  {notes.map((n) => (
                    <li key={n}>{n}</li>
                  ))}
                </ul>
              )}
            </>
          )}
        </div>
        {u.status !== "reading" && (
          <button
            className="btn-ghost -m-1 p-1 text-muted"
            aria-label={`Hide ${u.file.name}`}
            onClick={onDismiss}
          >
            <X size={15} />
          </button>
        )}
      </div>
    </li>
  );
}

function YourFiles({ files }: { files: Import[] }) {
  const qc = useQueryClient();
  const [asking, setAsking] = useState<string | null>(null);
  const remove = async (f: Import) => {
    try {
      const r = await api.removeImport(f.id);
      setAsking(null);
      await qc.invalidateQueries();
      toast.success(`Removed ${r.filename}`, {
        description: `${plural(r.removed, "entry", "entries")} taken out.`,
      });
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  return (
    <div className="mt-4 border-t border-line pt-3">
      <p className="label">Your files</p>
      <ul className="space-y-1 text-[0.85rem]">
        {files.map((f) => (
          <li key={f.id} className="group">
            <div className="flex items-center gap-2 text-muted">
              {f.kind === "bank" ? (
                <Landmark size={14} aria-label="Bank account" />
              ) : (
                <CreditCard size={14} aria-label="Credit card" />
              )}
              <span className="min-w-0 flex-1 truncate" title={f.filename}>
                {f.filename}
              </span>
              <span className="num shrink-0">
                {shortDay(f.first_date)} – {shortDay(f.last_date)}
              </span>
              <button
                className="btn-ghost p-1 hover:text-berry"
                aria-label={`Remove ${f.filename}`}
                onClick={() => setAsking(f.id)}
              >
                <Trash2 size={14} />
              </button>
            </div>
            {asking === f.id && (
              <div className="mt-1.5 rounded-xl bg-sunken p-3">
                <p className="text-ink">
                  Remove {f.filename}? This takes out the{" "}
                  {plural(f.added, "entry", "entries")} it added. Anything you
                  typed by hand stays.
                </p>
                <div className="mt-2 flex gap-2">
                  <button
                    className="btn-primary px-3 py-1.5 text-sm"
                    onClick={() => void remove(f)}
                  >
                    Remove
                  </button>
                  <button
                    className="btn-line px-3 py-1.5 text-sm"
                    onClick={() => setAsking(null)}
                  >
                    Keep it
                  </button>
                </div>
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

const TABS = [
  { id: "spend", label: "Spending", icon: ReceiptText },
  { id: "income", label: "Money in", icon: Wallet },
  { id: "fund", label: "Goal fund", icon: PiggyBank },
  { id: "all", label: "Everything", icon: null },
] as const;

function Entries({ entries, title }: { entries: Entry[]; title: string }) {
  const [tab, setTab] = useState<(typeof TABS)[number]["id"]>("spend");
  const [q, setQ] = useState("");
  const [all, setAll] = useState(false);
  const LIMIT = 30;
  const { groups, hidden } = useMemo(() => {
    const items = entries.filter(
      (e) =>
        (tab === "all" || e.kind === tab) &&
        (!q || e.title.toLowerCase().includes(q.toLowerCase())),
    );
    const shown = all || q ? items : items.slice(0, LIMIT);
    const m = new Map<string, Entry[]>();
    for (const e of shown) m.set(e.date, [...(m.get(e.date) ?? []), e]);
    return { groups: [...m.entries()], hidden: items.length - shown.length };
  }, [entries, tab, q, all]);
  return (
    <Card pad={false} className="overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line p-4 sm:px-6">
        <h2 className="text-[1.12rem] font-bold">{title}</h2>
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex flex-wrap gap-1 rounded-xl bg-sunken p-1">
            {TABS.map((t) => (
              <button
                key={t.id}
                onClick={() => setTab(t.id)}
                className={cn(
                  "rounded-lg px-3 py-1.5 text-sm font-semibold text-muted",
                  tab === t.id && "bg-surface text-ink shadow-sm",
                )}
              >
                {t.label}
              </button>
            ))}
          </div>
          <label className="relative w-full sm:w-56">
            <Search
              size={16}
              className="absolute left-3 top-1/2 -translate-y-1/2 text-faint"
            />
            <input
              className="field h-10 pl-9"
              placeholder="Search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </label>
        </div>
      </div>
      <div className="px-4 pb-4 sm:px-6">
        {groups.length ? (
          groups.map(([day, items]) => (
            <div key={day}>
              <div className="flex items-center justify-between pb-1.5 pt-4">
                <p className="text-[0.85rem] font-semibold text-muted">
                  {longDay(day)}
                </p>
              </div>
              <ul className="divide-y divide-line">
                {items.map((e) => (
                  <EntryRow key={e.kind + e.id} e={e} removable />
                ))}
              </ul>
            </div>
          ))
        ) : (
          <p className="py-10 text-center text-muted">
            Nothing here for this month.
          </p>
        )}
        {hidden > 0 && (
          <button
            className="btn-line mt-4 w-full py-2.5"
            onClick={() => setAll(true)}
          >
            Show {hidden} more
          </button>
        )}
      </div>
    </Card>
  );
}
