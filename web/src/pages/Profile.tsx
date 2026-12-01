import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  Bot,
  CreditCard,
  Database,
  Flag,
  FlaskConical,
  Landmark,
  Trophy,
  Users,
} from "lucide-react";
import { api } from "@/lib/api";
import { cn, longDay, money } from "@/lib/format";
import {
  Card,
  MoneyField,
  Progress,
  Skeleton,
  addDays,
  parseAmount,
} from "@/components/ui";
import type { TestSession } from "@/lib/api";
import { useToday } from "@/components/Sheets";

export default function Profile() {
  const { data, isLoading } = useQuery({
    queryKey: ["profile"],
    queryFn: api.profile,
  });
  if (isLoading || !data) return <Skeleton className="h-96" />;
  return (
    <div className="space-y-5">
      <div>
        <p className="eyebrow">Goal and settings</p>
        <h1 className="text-[1.9rem] font-bold leading-tight">You</h1>
        <p className="text-muted">
          Your goal, your settings and your data. You can change any of it.
        </p>
      </div>
      <div className="grid items-start gap-5 lg:grid-cols-12">
        <div className="space-y-5 lg:col-span-7">
          {data.goal && <GoalEditor g={data.goal} />}
          {data.goals.length > 0 && (
            <Card title="Past goals">
              <ul className="space-y-2">
                {data.goals.map((g: any) => (
                  <li key={g.id} className="flex items-center gap-3">
                    <Trophy
                      size={17}
                      className={
                        g.status === "done" ? "text-marigold" : "text-faint"
                      }
                    />
                    <span className="flex-1 font-medium">{g.name}</span>
                    <span className="num text-[0.9rem] text-muted">
                      {money(g.saved)} of {money(g.target)} ·{" "}
                      {g.status === "done" ? "reached" : "paused"}
                    </span>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
        <div className="space-y-5 lg:col-span-5">
          <Settings data={data} />
          <DataCard data={data} />
          {data.devtools && <TestingCard />}
        </div>
      </div>
    </div>
  );
}

function GoalEditor({ g }: { g: any }) {
  const qc = useQueryClient();
  const nav = useNavigate();
  const today = useToday();
  const [name, setName] = useState(g.name);
  const [target, setTarget] = useState(String(g.target));
  const [deadline, setDeadline] = useState<string>(g.deadline ?? "");
  const [why, setWhy] = useState(g.why ?? "");
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(false);
  useEffect(() => {
    setName(g.name);
    setTarget(String(g.target));
    setDeadline(g.deadline ?? "");
    setWhy(g.why ?? "");
  }, [g]);
  const save = async () => {
    const t = parseAmount(target);
    if (!t || !name.trim())
      return toast.error("The goal needs a name and an amount.");
    setBusy(true);
    try {
      await api.patchGoal(g.id, {
        name: name.trim(),
        target: t,
        why,
        ...(deadline ? { deadline } : { clear_deadline: true }),
      });
      await qc.invalidateQueries();
      toast.success("Goal updated");
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const finish = async () => {
    await api.finishGoal(g.id);
    await qc.invalidateQueries();
    toast.success(
      g.remaining <= 0 ? "Congratulations! Goal reached." : "Goal closed.",
    );
    nav("/welcome");
  };
  return (
    <Card
      title="Your goal"
      aside={<span className="num">{money(g.saved)} saved</span>}
    >
      <Progress percent={g.percent} />
      <div className="mt-5 grid gap-4 sm:grid-cols-2">
        <div>
          <label className="label" htmlFor="gname">
            Name
          </label>
          <input
            id="gname"
            className="field"
            value={name}
            maxLength={60}
            onChange={(e) => setName(e.target.value)}
          />
        </div>
        <div>
          <span className="label">Amount</span>
          <MoneyField value={target} onChange={setTarget} />
        </div>
        <div>
          <label className="label" htmlFor="gdate">
            Goal date
          </label>
          <div className="flex gap-2">
            <input
              id="gdate"
              type="date"
              className="field"
              min={addDays(today, 1)}
              value={deadline}
              onChange={(e) => setDeadline(e.target.value)}
            />
            {deadline && (
              <button className="btn-line px-3" onClick={() => setDeadline("")}>
                No date
              </button>
            )}
          </div>
          {deadline && (
            <p className="mt-1 text-[0.82rem] text-muted">
              {longDay(deadline)}
            </p>
          )}
        </div>
        <div>
          <label className="label" htmlFor="gwhy">
            Why it matters
          </label>
          <input
            id="gwhy"
            className="field"
            value={why}
            maxLength={140}
            onChange={(e) => setWhy(e.target.value)}
            placeholder="Optional"
          />
        </div>
      </div>
      <div className="mt-5 flex flex-wrap items-center gap-2">
        <button
          className="btn-primary"
          onClick={() => void save()}
          disabled={busy}
        >
          Save changes
        </button>
        {!confirm ? (
          <button className="btn-ghost" onClick={() => setConfirm(true)}>
            <Flag size={16} />{" "}
            {g.remaining <= 0
              ? "Celebrate and start a new goal"
              : "Close this goal"}
          </button>
        ) : (
          <span className="flex items-center gap-2 rounded-xl bg-marigold-soft px-3 py-1.5 text-[0.9rem]">
            Close {g.name} and set a new goal?
            <button
              className="btn-primary px-3 py-1"
              onClick={() => void finish()}
            >
              Yes
            </button>
            <button
              className="btn-ghost px-2 py-1"
              onClick={() => setConfirm(false)}
            >
              No
            </button>
          </span>
        )}
      </div>
    </Card>
  );
}

function Settings({ data }: { data: any }) {
  const qc = useQueryClient();
  const [name, setName] = useState(data.name ?? "");
  const [pay, setPay] = useState(data.default_payment);
  const save = async (p: { name?: string; default_payment?: string }) => {
    await api.settings(p);
    await qc.invalidateQueries();
    toast.success("Saved");
  };
  return (
    <Card title="Settings">
      <label className="label" htmlFor="pname">
        Your first name
      </label>
      <div className="flex gap-2">
        <input
          id="pname"
          className="field"
          value={name}
          maxLength={40}
          onChange={(e) => setName(e.target.value)}
          placeholder="Optional"
        />
        <button className="btn-quiet" onClick={() => void save({ name })}>
          Save
        </button>
      </div>
      <span className="label mt-5">Usually pay with</span>
      <div className="flex gap-2">
        {[
          ["account", "Debit/cash", Landmark],
          ["card", "Credit card", CreditCard],
        ].map(([id, l, I]: any) => (
          <button
            key={id}
            onClick={() => {
              setPay(id);
              void save({ default_payment: id });
            }}
            className={cn("pick", pay === id && "pick-on")}
          >
            <I size={15} /> {l}
          </button>
        ))}
      </div>
      <div className="mt-5 flex items-start gap-3 rounded-2xl bg-sunken/60 p-4">
        <Bot size={19} className={data.ai.on ? "text-forest" : "text-faint"} />
        <div className="text-[0.9rem]">
          <p className="font-semibold">
            {data.ai.on
              ? `AI coach is on (${data.ai.model})`
              : "AI coach is off"}
          </p>
          <p className="text-muted">
            {data.ai.on
              ? "The AI only reads a summary of your numbers and writes advice. It can't change your data."
              : "Add NRP_API_KEY and NRP_BASE_URL to a .env file to turn it on. Everything else still works."}
          </p>
        </div>
      </div>
    </Card>
  );
}

function DataCard({ data }: { data: any }) {
  const qc = useQueryClient();
  const nav = useNavigate();
  const [sure, setSure] = useState(false);
  const c = data.counts;
  return (
    <Card title="Your data" aside={<Database size={17} />}>
      <ul className="num space-y-1.5 text-[0.92rem]">
        <li className="flex justify-between">
          <span className="text-muted">Purchases</span>
          <span className="font-semibold">{c.spending}</span>
        </li>
        <li className="flex justify-between">
          <span className="text-muted">Money-in entries</span>
          <span className="font-semibold">{c.income}</span>
        </li>
        <li className="flex justify-between">
          <span className="text-muted">Fund deposits and withdrawals</span>
          <span className="font-semibold">{c.fund}</span>
        </li>
        <li className="flex justify-between">
          <span className="text-muted">Statements uploaded</span>
          <span className="font-semibold">{c.imports}</span>
        </li>
      </ul>
      <p className="mt-4 text-[0.82rem] text-muted">
        Stored in one file on this computer (data/budgetwise.db). Nothing is
        sent anywhere except the short summary the AI coach reads.
      </p>
      {data.devtools && (
        <p className="mt-2 text-[0.82rem] text-muted">
          A copy of this run is saved in <span className="num">testing/</span>{" "}
          before anything is deleted, so no test is ever lost.
        </p>
      )}
      <div className="mt-4 flex flex-wrap gap-2 border-t border-line pt-4">
        <button
          className="btn-line"
          onClick={async () => {
            await api.sample();
            await qc.invalidateQueries();
            nav("/");
          }}
        >
          <Users size={16} /> Load sample person
        </button>
        {!sure ? (
          <button
            className="btn-ghost text-berry hover:text-berry"
            onClick={() => setSure(true)}
          >
            Delete all my data
          </button>
        ) : (
          <button
            className="btn bg-berry text-white hover:bg-berry/90"
            onClick={async () => {
              await api.reset();
              await qc.invalidateQueries();
              nav("/welcome");
            }}
          >
            Yes, delete everything
          </button>
        )}
      </div>
    </Card>
  );
}

function TestingCard() {
  const qc = useQueryClient();
  const nav = useNavigate();
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const { data } = useQuery({ queryKey: ["testing"], queryFn: api.testing });

  const save = async (clear: boolean) => {
    setBusy(true);
    try {
      const { session } = await api.snapshot(note, clear);
      setNote("");
      await qc.invalidateQueries();
      const where = clear
        ? "The app is now empty."
        : "The app was left as it is.";
      if (session.saved)
        toast.success(`Saved as session ${session.number}`, {
          description: where,
        });
      else
        toast.info("Nothing to save", {
          description: `The app was already empty. ${where}`,
        });
      if (clear) nav("/welcome");
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const sessions = [...(data?.sessions ?? [])].reverse();
  return (
    <Card title="Testing tools" aside={<FlaskConical size={17} />}>
      <p className="text-[0.88rem] text-muted">
        Save this run, then start the app fresh for the next test. Every run is
        kept, so you can compare them later. Only you see this card.
      </p>
      <label className="label mt-4" htmlFor="tnote">
        Label for this run
      </label>
      <input
        id="tnote"
        className="field"
        value={note}
        maxLength={60}
        placeholder="Optional, e.g. panel test 1"
        onChange={(e) => setNote(e.target.value)}
      />
      <div className="mt-3 flex flex-wrap gap-2">
        <button
          className="btn-primary"
          disabled={busy}
          onClick={() => void save(true)}
        >
          Save and start fresh
        </button>
        <button
          className="btn-line"
          disabled={busy}
          onClick={() => void save(false)}
        >
          Save a copy only
        </button>
      </div>
      <p
        className={cn(
          "mt-3 text-[0.82rem]",
          data?.dev_log_on ? "text-muted" : "text-berry",
        )}
      >
        {data?.dev_log_on
          ? "Developer log is on, so the AI's turns are recorded with every run."
          : "Developer log is off, so these runs will have no AI numbers. Set BUDGETWISE_DEVLOG=1 before starting the app."}
      </p>

      <div className="mt-4 border-t border-line pt-4">
        <p className="label">Saved runs, newest first</p>
        {sessions.length === 0 ? (
          <p className="text-[0.88rem] text-muted">
            None yet. The first one is saved the next time you start fresh.
          </p>
        ) : (
          <ul className="space-y-3">
            {sessions.map((s) => (
              <SessionRow key={s.folder} s={s} />
            ))}
          </ul>
        )}
        {data && (
          <p className="mt-4 text-[0.82rem] text-muted">
            Kept in <span className="num">{data.folder}</span>. Each folder has
            a summary.md, and README.md lines up every run.
          </p>
        )}
      </div>
    </Card>
  );
}

function SessionRow({ s }: { s: TestSession }) {
  const entries =
    (s.data.counts.spending ?? 0) +
    (s.data.counts.income ?? 0) +
    (s.data.counts.fund ?? 0);
  const when = new Date(s.saved_at).toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  });
  return (
    <li>
      <div className="flex items-baseline gap-2">
        <span className="num text-[0.82rem] text-faint">{s.number}</span>
        <span className="flex-1 font-medium">{s.note ?? "No label"}</span>
        <span className="num text-[0.82rem] text-muted">{when}</span>
      </div>
      <p className="num text-[0.84rem] text-muted">
        {entries} entries
        {!s.dev_log_was_on
          ? " · log was off"
          : s.ai.turns === 0
            ? " · no AI turns"
            : ` · AI wrote ${s.ai.answered_by_ai} of ${s.ai.turns} · fell back ${s.ai.fell_back} · ${s.ai.rejected} amounts turned down`}
        {s.dev_log_was_on && s.ai.gave_up > 0 && ` · gave up ${s.ai.gave_up}`}
      </p>
    </li>
  );
}
