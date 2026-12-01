import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowRight,
  MessageCircle,
  Package,
  PiggyBank,
  Plane,
  ReceiptText,
  Shield,
  Sparkles,
  TrendingUp,
  type LucideIcon,
} from "lucide-react";
import { api } from "@/lib/api";
import { cn, longDay, money } from "@/lib/format";
import {
  Logo,
  MoneyField,
  addDays,
  addMonths,
  parseAmount,
} from "@/components/ui";
import { useToday } from "@/components/Sheets";

// Deliberately broad. Each name also has to read well in a sentence later, because it
// becomes the goal's name: "Travel is behind schedule", "Add $20 to Savings".
const GOALS: { name: string; icon: LucideIcon; hint: string }[] = [
  { name: "Savings", icon: PiggyBank, hint: "Building money up" },
  { name: "Safety net", icon: Shield, hint: "For surprise costs" },
  { name: "Travel", icon: Plane, hint: "A trip, a flight home" },
  { name: "Something big", icon: Package, hint: "A car, a laptop, a move" },
  { name: "Investing", icon: TrendingUp, hint: "Cash to invest later" },
];

const WHEN = [
  { id: "1m", label: "1 month", months: 1 },
  { id: "3m", label: "3 months", months: 3 },
  { id: "6m", label: "6 months", months: 6 },
  { id: "pick", label: "Pick a date", months: 0 },
];
const AMOUNTS = [250, 500, 1000, 5000];
const dayCount = (from: string, to: string) =>
  Math.round(
    (Date.parse(to + "T12:00") - Date.parse(from + "T12:00")) / 86_400_000,
  );

export default function Welcome() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const today = useToday();
  const [step, setStep] = useState(0);
  const [name, setName] = useState("");
  const [custom, setCustom] = useState(false);
  const [target, setTarget] = useState("");
  const [when, setWhen] = useState<string | null>(null);
  const [picked, setPicked] = useState("");
  const [saved, setSaved] = useState("0");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const deadline =
    when === "none" || !when
      ? null
      : when === "pick"
        ? picked || null
        : addMonths(today, WHEN.find((w) => w.id === when)!.months);
  const tgt = parseAmount(target);
  const have = parseAmount(saved);
  const days = deadline ? dayCount(today, deadline) : 0;
  const perWeek =
    tgt && days > 0 ? Math.ceil((tgt / days) * 7 * 100) / 100 : null;

  const next = () => {
    setErr("");
    if (step === 0 && !name.trim())
      return setErr("Pick one, or type your own.");
    if (step === 1) {
      if (target.trim() && tgt === null)
        return setErr("Type the amount in numbers, like 500 or 1,200.");
      if (!tgt) return setErr("Type how much you need.");
      if (!when)
        return setErr("Pick when you need it by, or choose 'No date'.");
      if (when === "pick" && (!picked || picked <= today))
        return setErr("Pick a date after today.");
    }
    setStep((s) => s + 1);
  };

  const finish = async () => {
    setErr("");
    if (have === null)
      return setErr(
        "Type how much you've set aside, in numbers. Type 0 if nothing yet.",
      );
    if (have > (tgt ?? 0))
      return setErr(
        "That's already more than your goal. Raise the goal amount first.",
      );
    setBusy(true);
    try {
      await api.createGoal({
        name: name.trim(),
        target: tgt!,
        deadline,
        saved: have ?? 0,
      });
      await qc.invalidateQueries();
      nav("/", { replace: true });
    } catch (e) {
      setErr((e as Error).message);
      setBusy(false);
    }
  };

  const sample = async () => {
    setBusy(true);
    await api.sample();
    await qc.invalidateQueries();
    nav("/", { replace: true });
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-[minmax(0,0.95fr)_minmax(0,1.05fr)]">
      <aside className="hero relative hidden overflow-hidden p-12 lg:flex lg:flex-col">
        <Logo />
        <div className="my-auto max-w-[30rem]">
          <p className="eyebrow text-white/60">Your savings coach</p>
          <h1 className="mt-3 text-[2.9rem] font-bold leading-[1.05]">
            Reach your goal, one small step at a time.
          </h1>
          <p className="mt-4 text-[1.05rem] text-white/80">
            Put money in whenever you can. BudgetWise learns how you spend and
            shows you, in plain words, what gets you there.
          </p>
          <ul className="mt-9 space-y-4">
            {[
              [
                PiggyBank,
                "Add any amount, any time",
                "No schedule to stick to. Gig money counts too.",
              ],
              [
                ReceiptText,
                "Log spending in seconds",
                "Tap a category, or just type “$12 lunch”.",
              ],
              [
                MessageCircle,
                "A coach that knows your numbers",
                "Advice from your real spending, not a guess.",
              ],
            ].map(([Icon, t, s]) => {
              const I = Icon as LucideIcon;
              return (
                <li key={t as string} className="flex gap-3.5">
                  <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-white/10">
                    <I size={19} />
                  </span>
                  <span>
                    <span className="block font-semibold">{t as string}</span>
                    <span className="block text-[0.92rem] text-white/70">
                      {s as string}
                    </span>
                  </span>
                </li>
              );
            })}
          </ul>
        </div>
        <p className="text-[0.8rem] text-white/50">
          Your data stays on this computer. No bank login needed.
        </p>
      </aside>

      <section className="flex flex-col px-5 py-8 sm:px-10 lg:px-16 lg:py-12">
        <div className="flex items-center justify-between lg:hidden">
          <Logo />
        </div>
        <div className="mx-auto my-auto w-full max-w-[34rem] pt-8 lg:pt-0">
          <div className="mb-8 flex gap-2">
            {[0, 1, 2].map((i) => (
              <span
                key={i}
                className={cn(
                  "h-1.5 flex-1 rounded-full bg-sunken transition-colors",
                  i <= step && "bg-forest",
                )}
              />
            ))}
          </div>

          {step === 0 && (
            <div className="animate-rise">
              <p className="eyebrow">Step 1 of 3</p>
              <h2 className="mt-1 text-[2rem] font-bold leading-tight">
                What are you saving for?
              </h2>
              <p className="mt-1.5 text-muted">
                Pick one. You can change it any time.
              </p>
              <div className="mt-6 grid grid-cols-2 gap-3">
                {GOALS.map((g) => {
                  const on = !custom && name === g.name;
                  return (
                    <button
                      key={g.name}
                      onClick={() => {
                        setName(g.name);
                        setCustom(false);
                      }}
                      className={cn(
                        "card flex items-start gap-3 p-4 text-left shadow-none transition-all hover:-translate-y-0.5 hover:border-forest/50",
                        on && "border-forest bg-forest-soft ring-1 ring-forest",
                      )}
                    >
                      <span
                        className={cn(
                          "grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-sunken text-forest",
                          on && "bg-surface",
                        )}
                      >
                        <g.icon size={19} />
                      </span>
                      <span className="min-w-0">
                        <span className="block font-semibold leading-tight">
                          {g.name}
                        </span>
                        <span className="mt-0.5 block text-[0.82rem] text-muted">
                          {g.hint}
                        </span>
                      </span>
                    </button>
                  );
                })}
                <button
                  onClick={() => {
                    setCustom(true);
                    setName("");
                  }}
                  className={cn(
                    "card flex items-start gap-3 p-4 text-left shadow-none transition-all hover:-translate-y-0.5 hover:border-forest/50",
                    custom && "border-forest bg-forest-soft ring-1 ring-forest",
                  )}
                >
                  <span
                    className={cn(
                      "grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-sunken text-marigold",
                      custom && "bg-surface",
                    )}
                  >
                    <Sparkles size={19} />
                  </span>
                  <span className="min-w-0">
                    <span className="block font-semibold leading-tight">
                      Something else
                    </span>
                    <span className="mt-0.5 block text-[0.82rem] text-muted">
                      Name it yourself
                    </span>
                  </span>
                </button>
              </div>
              {custom && (
                <input
                  autoFocus
                  className="field mt-3 h-12"
                  placeholder="Name your goal, like “Concert tickets”"
                  value={name}
                  maxLength={60}
                  onChange={(e) => setName(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && next()}
                />
              )}
            </div>
          )}

          {step === 1 && (
            <div className="animate-rise">
              <p className="eyebrow">Step 2 of 3 · {name}</p>
              <h2 className="mt-1 text-[2rem] font-bold leading-tight">
                How much do you need?
              </h2>
              <div className="mt-5">
                <MoneyField
                  value={target}
                  onChange={setTarget}
                  autoFocus
                  large
                  placeholder="1,000"
                />
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                {AMOUNTS.map((a) => (
                  <button
                    key={a}
                    onClick={() => setTarget(String(a))}
                    className={cn("pick num", tgt === a && "pick-on")}
                  >
                    {money(a, true)}
                  </button>
                ))}
              </div>
              <h3 className="mt-8 text-[1.15rem] font-bold">By when?</h3>
              <p className="text-[0.92rem] text-muted">
                A date helps BudgetWise tell you if you're on track. It's
                optional.
              </p>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                {WHEN.map((w) => (
                  <button
                    key={w.id}
                    onClick={() => setWhen(w.id)}
                    className={cn("pick", when === w.id && "pick-on")}
                  >
                    {w.label}
                  </button>
                ))}
                <button
                  onClick={() => setWhen("none")}
                  className={cn(
                    "px-2 py-2 text-[0.9rem] font-medium text-muted underline-offset-4 hover:text-ink hover:underline",
                    when === "none" && "font-semibold text-forest underline",
                  )}
                >
                  No date
                </button>
              </div>
              {when === "pick" && (
                <input
                  type="date"
                  className="field mt-3 w-auto"
                  min={addDays(today, 1)}
                  value={picked}
                  onChange={(e) => setPicked(e.target.value)}
                />
              )}
              {deadline && (
                <p className="mt-4 rounded-2xl bg-forest-soft px-4 py-3 text-[0.95rem]">
                  <span className="font-semibold text-forest">
                    {longDay(deadline)}
                  </span>
                  {perWeek && (
                    <>
                      {" "}
                      &middot; that works out to about{" "}
                      <span className="num font-semibold text-forest">
                        {money(perWeek)} a week
                      </span>
                      .
                    </>
                  )}
                </p>
              )}
              {when === "none" && (
                <p className="mt-4 text-[0.92rem] text-muted">
                  No date set. BudgetWise will track what you save. Add a date
                  any time on the You tab to get a weekly plan.
                </p>
              )}
            </div>
          )}

          {step === 2 && (
            <div className="animate-rise">
              <p className="eyebrow">Step 3 of 3 · {name}</p>
              <h2 className="mt-1 text-[2rem] font-bold leading-tight">
                How much have you set aside for it so far?
              </h2>
              <p className="mt-1.5 text-muted">
                Starting at $0 is completely fine.
              </p>
              <div className="mt-5">
                <MoneyField
                  id="saved"
                  value={saved}
                  onChange={setSaved}
                  autoFocus
                  large
                />
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                {[0, 25, 50, 100].map((v) => (
                  <button
                    key={v}
                    onClick={() => setSaved(String(v))}
                    className={cn("pick num", have === v && "pick-on")}
                  >
                    {money(v, true)}
                  </button>
                ))}
              </div>
              {tgt && (
                <div className="mt-6 rounded-2xl bg-forest-soft p-4 text-[0.95rem]">
                  <span className="font-semibold text-forest">
                    {money(Math.max(0, tgt - (have ?? 0)))}
                  </span>{" "}
                  to go for {name}
                  {deadline ? <> by {longDay(deadline)}.</> : "."}
                </div>
              )}
            </div>
          )}

          {err && (
            <p className="mt-5 rounded-xl bg-berry-soft px-3 py-2 text-[0.92rem] text-berry">
              {err}
            </p>
          )}
          <div className="mt-8 flex gap-3">
            {step > 0 && (
              <button
                className="btn-line h-12 px-5"
                onClick={() => {
                  setErr("");
                  setStep((s) => s - 1);
                }}
              >
                <ArrowLeft size={17} /> Back
              </button>
            )}
            {step < 2 ? (
              <button className="btn-primary h-12 flex-1" onClick={next}>
                Continue <ArrowRight size={17} />
              </button>
            ) : (
              <button
                className="btn-primary h-12 flex-1"
                onClick={finish}
                disabled={busy}
              >
                Start saving <ArrowRight size={17} />
              </button>
            )}
          </div>
          {step === 0 && (
            <p className="mt-6 text-center text-[0.92rem] text-muted">
              Just looking?{" "}
              <button
                onClick={sample}
                disabled={busy}
                className="font-semibold text-forest underline-offset-4 hover:underline"
              >
                Explore with a sample person
              </button>
            </p>
          )}
        </div>
      </section>
    </div>
  );
}
