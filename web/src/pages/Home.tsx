import { useEffect } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  CalendarCheck2,
  Check,
  Minus,
  PartyPopper,
  PiggyBank,
  Plus,
  ReceiptText,
  Sparkles,
  Wallet,
} from "lucide-react";
import {
  api,
  type Action,
  type Daily,
  type Goal,
  type Home as HomeData,
} from "@/lib/api";
import { CatIcon } from "@/lib/categories";
import { cn, money } from "@/lib/format";
import { Big, Card, Dots, Progress, Skeleton } from "@/components/ui";
import { Composer } from "@/components/Composer";
import { EntryRow } from "@/components/Entries";
import { useSheets } from "@/components/Sheets";

const STATE: Record<Goal["state"], { label: string; cls: string }> = {
  on_track: { label: "On track", cls: "bg-[#bdebd5]/20 text-[#bdebd5]" },
  behind: { label: "Behind", cls: "bg-[#f5be54]/20 text-[#f5be54]" },
  no_date: { label: "No date set", cls: "bg-white/15 text-white" },
  past_deadline: {
    label: "Date passed",
    cls: "bg-[#f47880]/20 text-[#ffb3b8]",
  },
  done: { label: "Reached!", cls: "bg-[#f5be54] text-[#16241d]" },
};

export default function Home() {
  const { data, isLoading } = useQuery({
    queryKey: ["home"],
    queryFn: api.home,
  });
  const { data: st } = useQuery({ queryKey: ["state"], queryFn: api.state });
  if (isLoading || !data)
    return (
      <div className="grid gap-5 lg:grid-cols-12">
        <Skeleton className="h-80 lg:col-span-7" />
        <Skeleton className="h-80 lg:col-span-5" />
      </div>
    );
  return (
    <div className="space-y-5">
      <div>
        <p className="eyebrow">
          {new Date(st!.today + "T12:00").toLocaleDateString("en-US", {
            weekday: "long",
            month: "long",
            day: "numeric",
          })}
        </p>
        <h1 className="text-[1.9rem] font-bold leading-tight sm:text-[2.2rem]">
          {greeting(st?.name)}
        </h1>
      </div>
      <div className="grid items-start gap-5 lg:grid-cols-12">
        <div className="space-y-5 lg:col-span-7">
          {data.goal && <GoalHero g={data.goal} />}
          {data.goal && <ThisWeek g={data.goal} />}
        </div>
        <div className="space-y-5 lg:col-span-5">
          <DailyCard d={data.daily} />
          <QuickAdd data={data} />
          <Card
            title="Recent"
            aside={
              <Link
                to="/spending"
                className="font-semibold text-forest hover:underline"
              >
                See all
              </Link>
            }
          >
            {data.recent.length ? (
              <ul className="-my-1 divide-y divide-line">
                {data.recent.map((e) => (
                  <EntryRow key={e.kind + e.id} e={e} showDate />
                ))}
              </ul>
            ) : (
              <p className="text-muted">
                Nothing yet. What you log shows up here.
              </p>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}

function greeting(name?: string | null) {
  const h = new Date().getHours();
  const part =
    h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
  return name ? `${part}, ${name}` : part;
}

/** The status line under the goal, with the rule written out so anyone can check it. */
function StatusLine({ g }: { g: Goal }) {
  const s = g.schedule;
  let main: React.ReactNode;
  let math: string | null = null;
  if (g.state === "done")
    main = <>You saved {money(g.saved)}. That took real discipline.</>;
  else if (g.state === "no_date")
    main = <>Add a goal date on the You page to get a weekly plan.</>;
  else if (g.state === "past_deadline")
    main = (
      <>
        Your date ({g.deadline_text}) has passed. Pick a new one on the You
        page.
      </>
    );
  else if (s && s.finished_weeks === 0) {
    main = <>You're in week 1, so you can't be behind yet.</>;
  } else if (s && g.state === "behind") {
    main = (
      <>
        <strong className="text-white">{money(s.behind_by)} behind.</strong> By
        now you'd want {money(s.expected)} saved. You have {money(g.saved)}.
      </>
    );
    math = s.math;
  } else if (s) {
    main = (
      <>
        By now you'd want {money(s.expected)} saved. You have {money(g.saved)}.
      </>
    );
    math = s.math;
  }
  return (
    <div className="mt-6 rounded-2xl bg-white/[0.07] px-4 py-3 ring-1 ring-white/10">
      <p className="text-[0.95rem] text-white/85">{main}</p>
      {math && (
        <p className="num mt-0.5 text-[0.78rem] text-white/50">{math}</p>
      )}
    </div>
  );
}

function GoalHero({ g }: { g: Goal }) {
  const { openFund } = useSheets();
  const s = STATE[g.state];
  return (
    <section className="hero relative overflow-hidden rounded-3xl p-6 shadow-soft sm:p-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="eyebrow text-white/60">Your goal</p>
          <h2 className="mt-1 truncate text-[1.6rem] font-bold leading-tight sm:text-[1.9rem]">
            {g.name}
          </h2>
          {g.why && (
            <p className="mt-1 max-w-[36rem] text-[0.95rem] italic text-white/75">
              “{g.why}”
            </p>
          )}
        </div>
        <span className={cn("chip font-semibold", s.cls)}>{s.label}</span>
      </div>

      <div className="mt-7 flex flex-wrap items-end gap-x-3 gap-y-1">
        <Big
          value={g.saved}
          className="text-[3.1rem] leading-none sm:text-[3.6rem]"
        />
        <span className="num pb-1.5 text-[1.05rem] text-white/70">
          of {money(g.target)}
        </span>
      </div>
      <Progress percent={g.percent} tone="white" className="mt-5 h-3.5" />
      <div className="mt-2 flex justify-between text-[0.85rem] text-white/70">
        <span className="num">{g.percent}% saved</span>
        <span className="num">{money(g.to_go)} to go</span>
      </div>

      <StatusLine g={g} />

      {g.deadline_text && (
        <p className="mt-4 flex items-center gap-2 text-[0.9rem] text-white/70">
          <CalendarCheck2 size={16} /> Goal date:{" "}
          <span className="font-semibold text-white">{g.deadline_text}</span>
          {g.days_left != null && g.days_left >= 0 && (
            <span>
              · {g.days_left === 1 ? "1 day" : `${g.days_left} days`} left
            </span>
          )}
        </p>
      )}

      <div className="mt-6 flex flex-wrap gap-2.5">
        {g.state === "done" ? (
          <Link to="/you" className="btn-gold h-12 px-6 text-[1rem]">
            <PartyPopper size={18} /> Start a new goal
          </Link>
        ) : (
          <button
            className="btn-gold h-12 px-6 text-[1rem]"
            onClick={() => openFund({ direction: "add" })}
          >
            <Plus size={18} /> Add to fund
          </button>
        )}
        <button
          className="btn h-12 bg-white/10 px-4 text-white hover:bg-white/15"
          onClick={() => openFund({ direction: "take" })}
        >
          <Minus size={17} /> Take out
        </button>
      </div>
    </section>
  );
}

function ThisWeek({ g }: { g: Goal }) {
  const { openFund } = useSheets();
  const w = g.week;
  const planned =
    w.plan != null && (g.state === "on_track" || g.state === "behind");
  return (
    <Card
      title="This week"
      aside={
        <span className="num">
          Week {w.number}
          {w.of ? ` of ${w.of}` : ""} · {w.dates}
        </span>
      }
    >
      {planned ? (
        <>
          <div className="flex flex-wrap items-end gap-x-2">
            <Big value={w.added} className="text-[2.2rem] leading-none" />
            <span className="num pb-1 text-muted">
              of {money(w.plan)} this week
            </span>
          </div>
          <Progress
            percent={
              w.plan
                ? Math.min(
                    100,
                    Math.floor((Math.max(0, w.added) / w.plan) * 100),
                  )
                : 0
            }
            tone="gold"
            className="mt-4"
          />
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
            {w.done ? (
              <p className="flex items-center gap-1.5 font-semibold text-forest">
                <Check size={18} /> This week's plan is done.
              </p>
            ) : (
              <p className="num text-[0.95rem]">
                <strong>{money(w.left)}</strong> left to put in this week.
              </p>
            )}
            {!w.done && (
              <button
                className="btn-quiet px-4 py-2"
                onClick={() => openFund({ amount: w.left ?? undefined })}
              >
                <PiggyBank size={16} /> Add {money(w.left)}
              </button>
            )}
          </div>
          {w.math && (
            <p className="num mt-3 border-t border-line pt-3 text-[0.8rem] text-faint">
              Your weekly plan: {w.math}.
            </p>
          )}
        </>
      ) : (
        <>
          <div className="flex flex-wrap items-end gap-x-2">
            <Big value={w.added} className="text-[2.2rem] leading-none" />
            <span className="pb-1 text-muted">added this week</span>
          </div>
          {g.state === "no_date" && (
            <p className="mt-3 text-[0.92rem] text-muted">
              <Link
                to="/you"
                className="font-semibold text-forest hover:underline"
              >
                Add a goal date
              </Link>{" "}
              and BudgetWise will tell you how much to put in each week.
            </p>
          )}
        </>
      )}
    </Card>
  );
}

function DailyCard({ d }: { d: Daily }) {
  const qc = useQueryClient();
  const nav = useNavigate();
  const { openFund, openLog } = useSheets();
  const pending = d.kind === "advice" && d.pending;
  useEffect(() => {
    if (pending)
      api
        .dailyAdvice()
        .then(() => qc.invalidateQueries({ queryKey: ["home"] }));
  }, [pending, qc]);
  const answer = async (a: "nothing" | "skip") => {
    await api.dailyAnswer(a);
    await qc.invalidateQueries({ queryKey: ["home"] });
  };
  const run = (a: Action) => {
    if (a.action === "fund") openFund({ amount: a.amount });
    else if (a.action === "log")
      openLog({ items: a.amount ? [{ amount: a.amount }] : undefined });
    else if (a.to) nav(a.to);
  };

  return (
    <section className="card relative overflow-hidden p-5 sm:p-6">
      <span
        className="absolute inset-y-0 left-0 w-1.5 bg-marigold"
        aria-hidden
      />
      <div className="flex items-start gap-3.5">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-marigold-soft text-marigold">
          {d.kind === "question" ? (
            <ReceiptText size={19} />
          ) : (
            <Sparkles size={19} />
          )}
        </span>
        <div className="min-w-0 flex-1">
          <p className="eyebrow">
            {d.kind === "question"
              ? "Daily check-in"
              : "Today's tip from your coach"}
          </p>
          {d.kind === "question" ? (
            <>
              <h3 className="mt-0.5 text-[1.15rem] font-bold">{d.message}</h3>
              <div className="mt-4 flex flex-wrap gap-2">
                <button
                  className="btn-primary px-4 py-2"
                  onClick={() => openLog({ items: [{ date: d.date }] })}
                >
                  Yes, log it
                </button>
                <button
                  className="btn-line px-4 py-2"
                  onClick={() => void answer("nothing")}
                >
                  <Check size={16} /> Nothing yesterday
                </button>
                <button
                  className="btn-ghost px-3 py-2"
                  onClick={() => void answer("skip")}
                >
                  Skip
                </button>
              </div>
            </>
          ) : d.pending ? (
            <div className="mt-2 flex items-center gap-2 text-muted">
              <Dots /> Your coach is looking at your numbers…
            </div>
          ) : (
            <>
              <h3 className="mt-0.5 text-[1.15rem] font-bold">{d.title}</h3>
              <p className="num mt-1 text-[0.97rem] text-muted">{d.message}</p>
              <div className="mt-4 flex flex-wrap items-center gap-3">
                {d.action && (
                  <button
                    className="btn-quiet px-4 py-2"
                    onClick={() => run(d.action!)}
                  >
                    {d.action.label} <ArrowRight size={16} />
                  </button>
                )}
                <span className="text-[0.78rem] text-faint">
                  {d.source === "ai"
                    ? "Written by your AI coach. Every amount checked."
                    : "From your numbers"}
                </span>
              </div>
            </>
          )}
        </div>
      </div>
    </section>
  );
}

function QuickAdd({ data }: { data: HomeData }) {
  const { openLog, openFund } = useSheets();
  return (
    <Card title="What's new?" className="border-forest/30">
      <Composer />
      {data.quick.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {data.quick.map((q) => (
            <button
              key={q.note}
              onClick={() =>
                openLog({
                  items: [
                    { amount: q.amount, category: q.category, note: q.note },
                  ],
                })
              }
              className="pick py-1.5 pl-1.5 text-[0.85rem]"
            >
              <CatIcon id={q.category} size={12} /> {q.note}{" "}
              <span className="num text-muted">{money(q.amount)}</span>
            </button>
          ))}
        </div>
      )}
      <div className="mt-4 grid grid-cols-3 gap-2">
        <button
          className="btn-quiet flex-col gap-1 py-3 text-[0.85rem]"
          onClick={() => openLog({ tab: "spend" })}
        >
          <ReceiptText size={19} /> Spent
        </button>
        <button
          className="btn-quiet flex-col gap-1 py-3 text-[0.85rem]"
          onClick={() => openLog({ tab: "income" })}
        >
          <Wallet size={19} /> Money in
        </button>
        <button
          className="btn-quiet flex-col gap-1 py-3 text-[0.85rem]"
          onClick={() => openFund()}
        >
          <PiggyBank size={19} /> To fund
        </button>
      </div>
    </Card>
  );
}
