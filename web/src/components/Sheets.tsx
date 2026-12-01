import { createContext, useContext, useState, type ReactNode } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  CreditCard,
  Landmark,
  Minus,
  PiggyBank,
  Plus,
  Trash2,
  X,
} from "lucide-react";
import { api, type DraftItem } from "@/lib/api";
import { CatIcon } from "@/lib/categories";
import { cn, money } from "@/lib/format";
import { DayPicker, MoneyField, parseAmount, todayIso } from "./ui";

type FundOpts = { direction?: "add" | "take"; amount?: number; date?: string };
type LogOpts = {
  tab?: "spend" | "income";
  items?: Partial<DraftItem>[];
  income?: { amount?: number; note?: string; date?: string };
};
type Ctx = { openFund: (o?: FundOpts) => void; openLog: (o?: LogOpts) => void };
const SheetCtx = createContext<Ctx>({ openFund: () => {}, openLog: () => {} });
export const useSheets = () => useContext(SheetCtx);

export function useToday() {
  const { data } = useQuery({ queryKey: ["state"], queryFn: api.state });
  return data?.today ?? todayIso();
}

/** Undo for anything just saved: delete it again and refresh. */
export function useUndo() {
  const qc = useQueryClient();
  return (kind: "spend" | "income" | "fund", ids: string[], message: string) =>
    toast.success(message, {
      duration: 6000,
      action: {
        label: "Undo",
        onClick: async () => {
          for (const id of ids) await api.remove(kind, id).catch(() => null);
          await qc.invalidateQueries();
          toast("Undone. Nothing was saved.");
        },
      },
    });
}

export function SheetsProvider({ children }: { children: ReactNode }) {
  const [fund, setFund] = useState<FundOpts | null>(null);
  const [log, setLog] = useState<LogOpts | null>(null);
  return (
    <SheetCtx.Provider
      value={{
        openFund: (o) => setFund(o ?? {}),
        openLog: (o) => setLog(o ?? {}),
      }}
    >
      {children}
      {fund && <FundSheet opts={fund} onClose={() => setFund(null)} />}
      {log && <LogSheet opts={log} onClose={() => setLog(null)} />}
    </SheetCtx.Provider>
  );
}

export function Modal({
  title,
  sub,
  onClose,
  children,
  wide,
}: {
  title: string;
  sub?: string;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
}) {
  return (
    <Dialog.Root open onOpenChange={(o) => !o && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-[#06261c]/45 backdrop-blur-[2px] animate-rise" />
        <Dialog.Content
          className={cn(
            "fixed inset-x-0 bottom-0 z-50 max-h-[92dvh] overflow-y-auto rounded-t-3xl border border-line bg-surface p-5 shadow-lift animate-rise",
            "sm:inset-0 sm:m-auto sm:h-fit sm:max-h-[90dvh] sm:w-[min(94vw,520px)] sm:rounded-3xl sm:p-7",
            wide && "sm:w-[min(94vw,640px)]",
          )}
        >
          <div className="mb-5 flex items-start justify-between gap-4">
            <div>
              <Dialog.Title className="font-display text-[1.35rem] font-bold">
                {title}
              </Dialog.Title>
              {sub && (
                <Dialog.Description className="mt-0.5 text-[0.92rem] text-muted">
                  {sub}
                </Dialog.Description>
              )}
            </div>
            <Dialog.Close
              className="btn-ghost -mr-2 -mt-1 p-2"
              aria-label="Close"
            >
              <X size={20} />
            </Dialog.Close>
          </div>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

/** Keeps the Save button on screen while a long form scrolls (mainly on phones). */
function SaveBar({ children }: { children: ReactNode }) {
  return (
    <div className="sticky -bottom-5 z-10 -mx-5 mt-5 border-t border-line bg-surface px-5 pb-5 pt-3 sm:-bottom-7 sm:-mx-7 sm:px-7 sm:pb-7">
      {children}
    </div>
  );
}

// ------------------------------------------------------------------ add to / take from the fund
function FundSheet({ opts, onClose }: { opts: FundOpts; onClose: () => void }) {
  const qc = useQueryClient();
  const undo = useUndo();
  const today = useToday();
  const home = qc.getQueryData<any>(["home"]);
  const goal = home?.goal;
  const [dir, setDir] = useState<"add" | "take">(opts.direction ?? "add");
  const [amt, setAmt] = useState(opts.amount ? String(opts.amount) : "");
  const [date, setDate] = useState(opts.date ?? today);
  const [note, setNote] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const value = parseAmount(amt);
  const firstChoice: number[] = [];
  if (goal?.state === "behind" && goal.schedule?.behind_by)
    firstChoice.push(goal.schedule.behind_by);
  if (goal?.week?.left) firstChoice.push(goal.week.left);
  const suggested: number[] = Array.from(
    new Set<number>([...firstChoice, 10, 20, 50]),
  ).slice(0, 5);

  const save = async () => {
    if (!value) return setErr("Type an amount.");
    setBusy(true);
    setErr("");
    try {
      const r = await api.fund({
        amount: value,
        direction: dir,
        date,
        note: note || undefined,
      });
      await qc.invalidateQueries();
      undo(
        "fund",
        [r.id],
        dir === "add"
          ? `${money(value)} added to ${goal?.name ?? "your fund"}`
          : `${money(value)} taken out of your fund`,
      );
      onClose();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      title={dir === "add" ? "Add to your fund" : "Take from your fund"}
      sub={
        goal
          ? `${goal.name}: ${money(goal.saved)} of ${money(goal.target)}`
          : undefined
      }
      onClose={onClose}
    >
      <div className="mb-5 grid grid-cols-2 gap-1 rounded-xl bg-sunken p-1">
        {(["add", "take"] as const).map((d) => (
          <button
            key={d}
            onClick={() => setDir(d)}
            className={cn(
              "flex items-center justify-center gap-2 rounded-lg py-2 text-sm font-semibold text-muted",
              dir === d && "bg-surface text-ink shadow-sm",
            )}
          >
            {d === "add" ? <Plus size={16} /> : <Minus size={16} />}{" "}
            {d === "add" ? "Add money" : "Take money out"}
          </button>
        ))}
      </div>
      <label className="label" htmlFor="fund-amt">
        Amount
      </label>
      <MoneyField id="fund-amt" value={amt} onChange={setAmt} autoFocus large />
      {dir === "add" && (
        <div className="mt-3 flex flex-wrap gap-2">
          {suggested.map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => setAmt(String(s))}
              className={cn("pick num", value === s && "pick-on")}
            >
              {money(s)}
            </button>
          ))}
        </div>
      )}
      <div className="mt-5">
        <span className="label">When</span>
        <DayPicker value={date} onChange={setDate} today={today} />
      </div>
      <div className="mt-5">
        <label className="label" htmlFor="fund-note">
          Note <span className="font-normal text-faint">(optional)</span>
        </label>
        <input
          id="fund-note"
          className="field"
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder={dir === "add" ? "Tips from Saturday" : "Car repair"}
          maxLength={80}
        />
      </div>
      {err && (
        <p className="mt-4 rounded-xl bg-berry-soft px-3 py-2 text-[0.9rem] text-berry">
          {err}
        </p>
      )}
      <SaveBar>
        <button
          onClick={save}
          disabled={busy}
          className={cn(
            "h-12 w-full",
            dir === "add" ? "btn-primary" : "btn-quiet",
          )}
        >
          <PiggyBank size={18} />{" "}
          {dir === "add"
            ? `Add ${value ? money(value) : ""} to fund`
            : `Take out ${value ? money(value) : ""}`}
        </button>
      </SaveBar>
    </Modal>
  );
}

// ------------------------------------------------------------------ log spending / money in
type Row = {
  amount: string;
  category: string | null;
  note: string;
  date: string;
  payment: "account" | "card";
};

function LogSheet({ opts, onClose }: { opts: LogOpts; onClose: () => void }) {
  const qc = useQueryClient();
  const undo = useUndo();
  const today = useToday();
  const { data: st } = useQuery({ queryKey: ["state"], queryFn: api.state });
  const pay = st?.default_payment ?? "account";
  const [tab, setTab] = useState<"spend" | "income">(opts.tab ?? "spend");
  const [rows, setRows] = useState<Row[]>(
    (opts.items?.length ? opts.items : [{}]).map((i) => ({
      amount: i.amount ? String(i.amount) : "",
      category: i.category ?? null,
      note: i.note ?? "",
      date: i.date ?? today,
      payment: (i.payment as Row["payment"]) ?? pay,
    })),
  );
  const [inc, setInc] = useState({
    amount: opts.income?.amount ? String(opts.income.amount) : "",
    note: opts.income?.note ?? "",
    date: opts.income?.date ?? today,
  });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const cats = st?.categories ?? [];
  const set = (i: number, p: Partial<Row>) =>
    setRows((r) => r.map((x, j) => (j === i ? { ...x, ...p } : x)));
  const total = rows.reduce((s, r) => s + (parseAmount(r.amount) ?? 0), 0);

  const save = async () => {
    setErr("");
    if (tab === "income") {
      const v = parseAmount(inc.amount);
      if (!v) return setErr("Type how much came in.");
      setBusy(true);
      try {
        const r = await api.income({
          amount: v,
          date: inc.date,
          note: inc.note || undefined,
        });
        await qc.invalidateQueries();
        undo("income", [r.id], `${money(v)} logged as money in`);
        onClose();
      } catch (e) {
        setErr((e as Error).message);
      } finally {
        setBusy(false);
      }
      return;
    }
    const bad = rows.findIndex((r) => !parseAmount(r.amount) || !r.category);
    if (bad >= 0)
      return setErr(
        rows.length > 1
          ? `Purchase ${bad + 1} needs an amount and a category.`
          : "Add an amount and pick a category.",
      );
    setBusy(true);
    try {
      const r = await api.spend(
        rows.map((x) => ({
          amount: parseAmount(x.amount)!,
          category: x.category!,
          note: x.note || undefined,
          date: x.date,
          payment: x.payment,
        })),
      );
      await qc.invalidateQueries();
      undo(
        "spend",
        r.ids,
        rows.length > 1
          ? `${rows.length} purchases saved (${money(r.total)})`
          : `${money(r.total)} saved`,
      );
      onClose();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      title={tab === "spend" ? "Log spending" : "Log money in"}
      wide
      sub={
        tab === "spend"
          ? "Tap a category. It takes five seconds."
          : "Paychecks, gigs, tips, gifts — any money that came in."
      }
      onClose={onClose}
    >
      <div className="mb-5 grid grid-cols-2 gap-1 rounded-xl bg-sunken p-1">
        {(["spend", "income"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={cn(
              "rounded-lg py-2 text-sm font-semibold text-muted",
              tab === t && "bg-surface text-ink shadow-sm",
            )}
          >
            {t === "spend" ? "Spent" : "Money in"}
          </button>
        ))}
      </div>

      {tab === "spend" ? (
        <div className="space-y-5">
          {rows.map((r, i) => (
            <div
              key={i}
              className={cn(
                rows.length > 1 && "rounded-2xl border border-line p-4",
              )}
            >
              {rows.length > 1 && (
                <div className="mb-3 flex items-center justify-between">
                  <span className="eyebrow">Purchase {i + 1}</span>
                  <button
                    className="btn-ghost p-1.5"
                    onClick={() => setRows((x) => x.filter((_, j) => j !== i))}
                    aria-label="Remove"
                  >
                    <Trash2 size={16} />
                  </button>
                </div>
              )}
              <div className="grid gap-3 sm:grid-cols-[1fr_1.3fr]">
                <div>
                  <span className="label">Amount</span>
                  <MoneyField
                    value={r.amount}
                    onChange={(v) => set(i, { amount: v })}
                    autoFocus={i === 0 && !r.amount}
                  />
                </div>
                <div>
                  <span className="label">
                    What for{" "}
                    <span className="font-normal text-faint">(optional)</span>
                  </span>
                  <input
                    className="field"
                    value={r.note}
                    maxLength={60}
                    onChange={(e) => set(i, { note: e.target.value })}
                    placeholder="Lunch, gas, Target…"
                  />
                </div>
              </div>
              <span className="label mt-4">Category</span>
              <div className="flex flex-wrap gap-2">
                {cats.map((c) => (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => set(i, { category: c.id })}
                    className={cn(
                      "pick py-1.5 pl-1.5",
                      r.category === c.id && "pick-on",
                    )}
                  >
                    <CatIcon id={c.id} size={13} /> {c.label}
                  </button>
                ))}
              </div>
              <div className="mt-4 grid gap-4 sm:grid-cols-[1fr_auto]">
                <div>
                  <span className="label">When</span>
                  <DayPicker
                    value={r.date}
                    onChange={(d) => set(i, { date: d })}
                    today={today}
                  />
                </div>
                <div>
                  <span className="label">Paid with</span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => set(i, { payment: "account" })}
                      className={cn(
                        "pick",
                        r.payment === "account" && "pick-on",
                      )}
                    >
                      <Landmark size={15} /> Debit/cash
                    </button>
                    <button
                      type="button"
                      onClick={() => set(i, { payment: "card" })}
                      className={cn("pick", r.payment === "card" && "pick-on")}
                    >
                      <CreditCard size={15} /> Credit
                    </button>
                  </div>
                </div>
              </div>
            </div>
          ))}
          <button
            className="btn-ghost px-2 text-forest"
            onClick={() =>
              setRows((x) => [
                ...x,
                {
                  amount: "",
                  category: null,
                  note: "",
                  date: x[x.length - 1].date,
                  payment: x[x.length - 1].payment,
                },
              ])
            }
          >
            <Plus size={16} /> Add another purchase
          </button>
        </div>
      ) : (
        <div className="space-y-5">
          <div>
            <span className="label">Amount</span>
            <MoneyField
              value={inc.amount}
              onChange={(v) => setInc({ ...inc, amount: v })}
              autoFocus
              large
            />
          </div>
          <div>
            <span className="label">From</span>
            <div className="mb-2 flex flex-wrap gap-2">
              {["Paycheck", "Gig", "Tips", "DoorDash", "Side job", "Gift"].map(
                (n) => (
                  <button
                    key={n}
                    type="button"
                    onClick={() => setInc({ ...inc, note: n })}
                    className={cn("pick", inc.note === n && "pick-on")}
                  >
                    {n}
                  </button>
                ),
              )}
            </div>
            <input
              className="field"
              value={inc.note}
              maxLength={60}
              onChange={(e) => setInc({ ...inc, note: e.target.value })}
              placeholder="Or type where it came from"
            />
          </div>
          <div>
            <span className="label">When</span>
            <DayPicker
              value={inc.date}
              onChange={(d) => setInc({ ...inc, date: d })}
              today={today}
            />
          </div>
        </div>
      )}
      {err && (
        <p className="mt-4 rounded-xl bg-berry-soft px-3 py-2 text-[0.9rem] text-berry">
          {err}
        </p>
      )}
      <SaveBar>
        <button
          onClick={save}
          disabled={busy}
          className="btn-primary h-12 w-full"
        >
          {tab === "spend"
            ? `Save${total ? ` ${money(total)}` : ""}`
            : `Save money in${parseAmount(inc.amount) ? ` ${money(parseAmount(inc.amount))}` : ""}`}
        </button>
      </SaveBar>
    </Modal>
  );
}
