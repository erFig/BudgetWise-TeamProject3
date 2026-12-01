import { useEffect, useState, type ReactNode } from "react";
import { cn, money } from "@/lib/format";

export function Logo({ className = "" }: { className?: string }) {
  return (
    <span className={cn("flex items-center gap-2.5", className)}>
      <svg
        className="brand-mark"
        width="27"
        height="27"
        viewBox="0 0 64 64"
        aria-hidden
      >
        <path
          className="brand-mark-primary"
          d="M5 48 24 28 36 38 57 12"
          stroke="rgb(var(--forest))"
          strokeWidth="5"
          fill="none"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path
          d="M43 12h14v14"
          stroke="rgb(var(--marigold))"
          strokeWidth="5"
          fill="none"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <span className="font-display text-[1.18rem] font-bold tracking-tight">
        BudgetWise
      </span>
    </span>
  );
}

export function Card({
  title,
  aside,
  children,
  className = "",
  pad = true,
}: {
  title?: ReactNode;
  aside?: ReactNode;
  children: ReactNode;
  className?: string;
  pad?: boolean;
}) {
  return (
    <section
      className={cn("card animate-rise", pad && "p-5 sm:p-6", className)}
    >
      {title && (
        <div className="mb-4 flex items-center justify-between gap-3">
          <h2 className="text-[1.12rem] font-bold">{title}</h2>
          {aside && <div className="text-[0.85rem] text-muted">{aside}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return (
    <div className={cn("animate-pulse rounded-xl bg-sunken", className)} />
  );
}

export function Big({
  value,
  className = "",
}: {
  value: number;
  className?: string;
}) {
  const s = money(Math.abs(value));
  const dot = s.lastIndexOf(".");
  return (
    <span
      className={cn("num font-display font-bold tracking-tight", className)}
    >
      {value < 0 ? "−" : ""}
      {s.slice(0, dot)}
      <span className="text-[0.55em] opacity-70">{s.slice(dot)}</span>
    </span>
  );
}

export function Progress({
  percent,
  className = "",
  tone = "forest",
}: {
  percent: number;
  className?: string;
  tone?: "forest" | "gold" | "white";
}) {
  const bar =
    tone === "gold"
      ? "bg-marigold"
      : tone === "white"
        ? "bg-[#f5be54]"
        : "bg-forest";
  return (
    <div
      className={cn(
        "h-3 overflow-hidden rounded-full",
        tone === "white" ? "bg-white/15" : "bg-sunken",
        className,
      )}
      role="progressbar"
      aria-valuenow={percent}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <div
        className={cn("h-full origin-left rounded-full animate-grow", bar)}
        style={{
          width: `${Math.max(percent > 0 ? 2 : 0, Math.min(percent, 100))}%`,
        }}
      />
    </div>
  );
}

/** A money field that understands "about 1900", "$2,678" or "2.5k". */
export function MoneyField({
  value,
  onChange,
  placeholder = "0.00",
  autoFocus,
  id,
  large,
}: {
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  autoFocus?: boolean;
  id?: string;
  large?: boolean;
}) {
  const parsed = parseAmount(value);
  return (
    <div>
      <div className="relative">
        <span
          className={cn(
            "pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 font-semibold text-faint",
            large && "text-xl",
          )}
        >
          $
        </span>
        <input
          id={id}
          inputMode="decimal"
          autoFocus={autoFocus}
          value={value}
          placeholder={placeholder}
          aria-invalid={!!value && parsed === null}
          onChange={(e) => onChange(e.target.value)}
          className={cn(
            "field num pl-8",
            large && "h-14 font-display text-2xl font-bold",
          )}
        />
      </div>
      {value &&
        parsed !== null &&
        String(parsed) !== value.replace(/[$,\s]/g, "") && (
          <p className="num mt-1 text-[0.82rem] font-medium text-forest">
            = {money(parsed)}
          </p>
        )}
      {value && parsed === null && (
        <p role="alert" className="mt-1 text-[0.82rem] font-medium text-berry">
          Numbers only, like 25 or 25.50
        </p>
      )}
    </div>
  );
}

/** Reads what is typed in a money box: 25, 25.50, 1,250.00, $40, .50 or 2.5k. Anything else
 *  ("0abd", "1o0", "1.2.3") is null, so the box can say what's wrong instead of guessing.
 *  0 is a real answer (nothing set aside yet); callers that need more than 0 check for that. */
export function parseAmount(text: string): number | null {
  const t = text
    .trim()
    .toLowerCase()
    .replace(/^\$\s*/, "")
    .replace(/\s+/g, "");
  if (!t) return null;
  const m = t.match(/^(\d{1,3}(?:,\d{3})+|\d+)?(?:\.(\d{0,2}))?$/);
  if (m && (m[1] || m[2])) {
    const v = parseFloat(`${(m[1] ?? "0").replace(/,/g, "")}.${m[2] || "0"}`);
    return Math.round(v * 100) / 100;
  }
  const k = t.match(/^(\d+(?:\.\d+)?)k$/);
  return k ? Math.round(parseFloat(k[1]) * 1000 * 100) / 100 : null;
}

const iso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const todayIso = () => iso(new Date());
/** Same day n months later, or the month's last day when it is shorter: Nov 30 + 3 months is Feb 28. */
export const addMonths = (isoDay: string, n: number) => {
  const [y, m, d] = isoDay.split("-").map(Number);
  const last = new Date(y, m - 1 + n + 1, 0).getDate();
  return iso(new Date(y, m - 1 + n, Math.min(d, last)));
};
export const addDays = (isoDay: string, n: number) => {
  const [y, m, d] = isoDay.split("-").map(Number);
  return iso(new Date(y, m - 1, d + n));
};

/** Exactly one of Today / Yesterday / a picked date is selected at a time. */
export function DayPicker({
  value,
  onChange,
  today,
}: {
  value: string;
  onChange: (v: string) => void;
  today: string;
}) {
  const y = addDays(today, -1);
  const custom = value !== today && value !== y;
  return (
    <div className="flex flex-wrap items-center gap-2">
      <button
        type="button"
        className={cn("pick", value === today && "pick-on")}
        onClick={() => onChange(today)}
      >
        Today
      </button>
      <button
        type="button"
        className={cn("pick", value === y && "pick-on")}
        onClick={() => onChange(y)}
      >
        Yesterday
      </button>
      <input
        type="date"
        value={value}
        max={addDays(today, 1)}
        onChange={(e) => e.target.value && onChange(e.target.value)}
        className={cn(
          "field h-[42px] w-auto rounded-full py-1.5 text-[0.9rem]",
          custom && "border-forest ring-2 ring-forest/30",
        )}
        aria-label="Pick a date"
      />
    </div>
  );
}

export function useDebounced<T>(value: T, ms = 250) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

export function Dots() {
  return (
    <span className="inline-flex gap-1" aria-label="Working">
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className="h-1.5 w-1.5 rounded-full bg-current animate-pulseDot"
          style={{ animationDelay: `${i * 0.18}s` }}
        />
      ))}
    </span>
  );
}
