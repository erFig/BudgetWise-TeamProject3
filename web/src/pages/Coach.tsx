import { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { toast } from "sonner";
import {
  ArrowUp,
  Check,
  MessageCircle,
  PencilLine,
  RotateCcw,
  Sparkles,
} from "lucide-react";
import {
  api,
  type Action,
  type ChatMsg,
  type ChatReply,
  type Draft,
} from "@/lib/api";
import { CatIcon } from "@/lib/categories";
import { longDay, money } from "@/lib/format";
import { Dots } from "@/components/ui";
import { useSheets, useUndo } from "@/components/Sheets";

const SUGGESTIONS = [
  "How am I doing on my goal?",
  "Where does most of my money go?",
  "Can I afford a $60 dinner this weekend?",
  "How can I save a bit more each week?",
];

export default function Coach() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["chat"], queryFn: api.chatHistory });
  const [params, setParams] = useSearchParams();
  const [pending, setPending] = useState<string | null>(null);
  const [text, setText] = useState("");
  const sentQ = useRef<string | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const msgs = data?.messages ?? [];

  const send = async (t: string) => {
    const q = t.trim();
    if (!q || pending) return;
    setPending(q);
    setText("");
    try {
      await api.chat(q);
    } catch (e) {
      toast.error((e as Error).message);
    }
    await qc.invalidateQueries({ queryKey: ["chat"] });
    setPending(null);
  };

  useEffect(() => {
    const q = params.get("q");
    if (q && sentQ.current !== q) {
      sentQ.current = q;
      setParams({}, { replace: true });
      void send(q);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params]);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [msgs.length, pending]);

  return (
    <div className="mx-auto flex min-h-[calc(100dvh-180px)] max-w-[820px] flex-col">
      <div className="mb-4 flex items-end justify-between gap-3">
        <div>
          <p className="eyebrow">Coach</p>
          <h1 className="text-[1.9rem] font-bold leading-tight">
            Ask, or tell me what happened
          </h1>
        </div>
        {msgs.length > 0 && (
          <button
            className="btn-ghost text-[0.85rem]"
            onClick={async () => {
              await api.clearChat();
              await qc.invalidateQueries({ queryKey: ["chat"] });
            }}
          >
            <RotateCcw size={15} /> New chat
          </button>
        )}
      </div>

      <div className="flex-1 space-y-4">
        {msgs.length === 0 && !pending && (
          <div className="card p-6 text-center sm:p-8">
            <span className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-forest-soft text-forest">
              <MessageCircle size={22} />
            </span>
            <h2 className="mt-3 text-[1.25rem] font-bold">
              Your coach knows your real numbers
            </h2>
            <p className="mx-auto mt-1 max-w-[34rem] text-muted">
              Ask anything about saving and spending. Or just type what
              happened, like “spent $14 on lunch” or “got $90 in tips”, and I'll
              fill in the form for you to check.
            </p>
            <div className="mt-5 flex flex-wrap justify-center gap-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  onClick={() => void send(s)}
                  className="rounded-full border border-line bg-surface px-3.5 py-2 text-[0.88rem] text-muted hover:border-forest/40 hover:text-ink"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {msgs.map((m) =>
          m.role === "user" ? (
            <UserBubble key={m.id} text={m.text} />
          ) : (
            <Reply key={m.id} m={m} onRetry={send} />
          ),
        )}
        {pending && (
          <>
            <UserBubble text={pending} />
            <div className="flex items-center gap-3 text-muted">
              <Avatar /> <Dots />{" "}
              <span className="text-[0.9rem]">Looking at your numbers…</span>
            </div>
          </>
        )}
        <div ref={end} />
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          void send(text);
        }}
        className="sticky bottom-[76px] mt-5 rounded-2xl border border-forest/40 bg-surface p-1.5 shadow-soft md:bottom-4"
      >
        <div className="relative">
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={600}
            disabled={!!pending}
            placeholder="Ask anything, or type “$12 lunch”"
            className="field h-12 border-0 pr-12 shadow-none focus:ring-0"
            aria-label="Message"
          />
          <button
            type="submit"
            disabled={!!pending || !text.trim()}
            aria-label="Send"
            className="absolute right-1.5 top-1.5 grid h-9 w-9 place-items-center rounded-lg bg-forest text-white disabled:opacity-40 dark:text-canvas"
          >
            <ArrowUp size={18} />
          </button>
        </div>
      </form>
    </div>
  );
}

function Avatar() {
  return (
    <span className="grid h-8 w-8 shrink-0 place-items-center rounded-xl bg-forest text-white dark:text-canvas">
      <Sparkles size={15} />
    </span>
  );
}

function UserBubble({ text }: { text: string }) {
  return (
    <div className="flex justify-end">
      <p className="max-w-[80%] rounded-2xl rounded-br-md bg-forest px-4 py-2.5 text-white dark:text-canvas">
        {text}
      </p>
    </div>
  );
}

function Reply({ m, onRetry }: { m: ChatMsg; onRetry: (t: string) => void }) {
  const nav = useNavigate();
  const { openFund, openLog } = useSheets();
  const meta = m.meta as ChatReply | null;
  const run = (a: Action) => {
    if (a.action === "retry" && a.text) onRetry(a.text);
    else if (a.action === "fund") openFund({ amount: a.amount });
    else if (a.action === "log")
      openLog({ items: a.amount ? [{ amount: a.amount }] : undefined });
    else if (a.to) nav(a.to);
  };
  return (
    <div className="flex gap-3">
      <Avatar />
      <div className="min-w-0 flex-1">
        <div className="card rounded-tl-md px-4 py-3 shadow-none">
          <div className="prose-chat num text-[0.97rem]">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{m.text}</ReactMarkdown>
          </div>
          {meta?.type === "draft" && meta.draft && (
            <DraftCard d={meta.draft} id={m.id} />
          )}
        </div>
        {(meta?.actions?.length ?? 0) > 0 && (
          <div className="mt-2 flex flex-wrap gap-2">
            {meta!.actions.map((a, i) => (
              <button
                key={i}
                onClick={() => run(a)}
                className="rounded-full border border-forest/30 bg-forest-soft/60 px-3.5 py-1.5 text-[0.85rem] font-semibold text-forest hover:bg-forest-soft"
              >
                {a.label}
              </button>
            ))}
          </div>
        )}
        {meta && meta.source !== "draft" && meta.source !== "unclear" && (
          <p className="mt-1.5 text-[0.75rem] text-faint">
            {meta.source === "ai"
              ? `AI coach · amounts checked against your data${meta.seconds ? ` · ${meta.seconds}s` : ""}`
              : meta.source === "calculated"
                ? "Worked out from your numbers"
                : meta.source === "guide"
                  ? "From the guide library (AI is off)"
                  : meta.source === "guardrail"
                    ? "Safety check"
                    : ""}
            {meta.sources?.length
              ? ` · Based on the guide ${meta.sources.map((s) => (s.includes(" (") ? `“${s.replace(" (", "” (")}` : `“${s}”`)).join(", ")}`
              : ""}
          </p>
        )}
      </div>
    </div>
  );
}

function DraftCard({ d, id }: { d: Draft; id: string }) {
  const qc = useQueryClient();
  const undo = useUndo();
  const { openFund, openLog } = useSheets();
  const { data: home } = useQuery({ queryKey: ["home"], queryFn: api.home });
  const key = `bw-saved-${id}`;
  const [saved, setSaved] = useState(() => {
    try {
      return sessionStorage.getItem(key) === "1";
    } catch {
      return false;
    }
  });
  const [busy, setBusy] = useState(false);
  const done = async () => {
    try {
      sessionStorage.setItem(key, "1");
    } catch {
      /* ignore */
    }
    setSaved(true);
    await qc.invalidateQueries();
  };
  const wrap = async (fn: () => Promise<void>) => {
    setBusy(true);
    try {
      await fn();
      await done();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  if (saved)
    return (
      <p className="mt-3 flex items-center gap-1.5 rounded-xl bg-forest-soft px-3 py-2 text-[0.9rem] font-semibold text-forest">
        <Check size={16} /> Saved
      </p>
    );

  const box = (
    children: React.ReactNode,
    save?: () => void,
    edit?: () => void,
  ) => (
    <div className="mt-3 rounded-2xl border border-line bg-canvas/60 p-3.5">
      {children}
      <div className="mt-3 flex gap-2">
        {save && (
          <button
            disabled={busy}
            onClick={save}
            className="btn-primary px-4 py-2"
          >
            <Check size={16} /> Save
          </button>
        )}
        {edit && (
          <button onClick={edit} className="btn-line px-4 py-2">
            <PencilLine size={15} /> Edit
          </button>
        )}
      </div>
    </div>
  );

  if (d.intent === "spend") {
    const ready = d.items.every((i) => i.category);
    return box(
      <ul className="space-y-2">
        {d.items.map((i, k) => (
          <li key={k} className="flex items-center gap-3">
            <CatIcon id={i.category ?? "other"} size={14} />
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium">
                {i.note || i.category_label || "Purchase"}
              </p>
              <p className="text-[0.8rem] text-muted">
                {i.category_label ?? (
                  <span className="text-berry">Pick a category</span>
                )}{" "}
                · {longDay(i.date)}
                {i.payment === "card" ? " · credit card" : ""}
              </p>
            </div>
            <p className="num font-semibold">{money(i.amount)}</p>
          </li>
        ))}
      </ul>,
      ready
        ? () =>
            void wrap(async () => {
              const r = await api.spend(
                d.items.map((i) => ({
                  amount: i.amount,
                  category: i.category!,
                  note: i.note || undefined,
                  date: i.date,
                  payment: i.payment,
                })),
              );
              undo("spend", r.ids, `${money(r.total)} saved`);
            })
        : undefined,
      () =>
        openLog({
          items: d.items.map((i) => ({
            ...i,
            category: i.category ?? undefined,
          })) as any,
        }),
    );
  }
  if (d.intent === "income")
    return box(
      <p className="num">
        <strong className="text-forest">+{money(d.amount)}</strong> from{" "}
        {d.note} · {longDay(d.date)}
      </p>,
      () =>
        void wrap(async () => {
          const r = await api.income({
            amount: d.amount,
            date: d.date,
            note: d.note,
          });
          undo("income", [r.id], `${money(d.amount)} logged`);
        }),
      () =>
        openLog({
          tab: "income",
          income: { amount: d.amount, note: d.note, date: d.date },
        }),
    );
  if (d.intent === "fund_add" || d.intent === "fund_take")
    return box(
      <p className="num">
        {d.intent === "fund_add" ? "Add" : "Take"}{" "}
        <strong>{money(d.amount)}</strong>{" "}
        {d.intent === "fund_add" ? "to" : "from"}{" "}
        {home?.goal?.name ?? "your fund"} · {longDay(d.date)}
      </p>,
      () =>
        void wrap(async () => {
          const r = await api.fund({
            amount: d.amount,
            direction: d.intent === "fund_add" ? "add" : "take",
            date: d.date,
          });
          undo(
            "fund",
            [r.id],
            `${money(d.amount)} ${d.intent === "fund_add" ? "added" : "taken out"}`,
          );
        }),
      () =>
        openFund({
          direction: d.intent === "fund_add" ? "add" : "take",
          amount: d.amount,
          date: d.date,
        }),
    );
  if (d.intent === "goal") {
    const g = home?.goal;
    return box(
      <p className="num">
        {d.name ?? g?.name ?? "Goal"}:{" "}
        <strong>{d.target ? money(d.target) : "amount?"}</strong>
        {d.deadline ? ` by ${longDay(d.deadline)}` : ""}
        <span className="block text-[0.85rem] text-muted">
          This would update your current goal
          {g ? ` (${g.name}, ${money(g.target)})` : ""}. Money already in your
          fund stays.
        </span>
      </p>,
      g && d.target
        ? () =>
            void wrap(async () => {
              await api.patchGoal(g.id, {
                name: d.name ?? undefined,
                target: d.target,
                deadline: d.deadline ?? undefined,
              });
              toast.success("Goal updated");
            })
        : undefined,
    );
  }
  if (d.intent === "unclear")
    return (
      <div className="mt-3 flex flex-wrap gap-2">
        <button
          className="btn-line px-3.5 py-2"
          onClick={() =>
            openLog({
              items: [{ amount: d.amount, date: d.date, note: d.note }],
            })
          }
        >
          I spent {money(d.amount)}
        </button>
        <button
          className="btn-line px-3.5 py-2"
          onClick={() =>
            openLog({
              tab: "income",
              income: { amount: d.amount, date: d.date },
            })
          }
        >
          {money(d.amount)} came in
        </button>
        <button
          className="btn-line px-3.5 py-2"
          onClick={() => openFund({ amount: d.amount, date: d.date })}
        >
          Add it to my fund
        </button>
      </div>
    );
  return null;
}
