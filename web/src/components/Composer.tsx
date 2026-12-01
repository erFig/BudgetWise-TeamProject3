import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowUp } from "lucide-react";
import { api } from "@/lib/api";
import { useSheets } from "./Sheets";
import { Dots } from "./ui";

/** One box for everything. Plain code reads the sentence and opens the right form, already
 * filled in, for the person to check. Only real questions go to the AI coach. */
export function Composer({
  placeholder,
  big = false,
}: {
  placeholder?: string;
  big?: boolean;
}) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const nav = useNavigate();
  const { openFund, openLog } = useSheets();

  const go = async () => {
    const t = text.trim();
    if (!t) return;
    setBusy(true);
    try {
      const d = await api.read(t);
      setText("");
      if (d.intent === "spend")
        openLog({
          tab: "spend",
          items: d.items.map((i) => ({
            ...i,
            category: i.category ?? undefined,
          })) as any,
        });
      else if (d.intent === "income")
        openLog({
          tab: "income",
          income: { amount: d.amount, note: d.note, date: d.date },
        });
      else if (d.intent === "fund_add" || d.intent === "fund_take")
        openFund({
          direction: d.intent === "fund_add" ? "add" : "take",
          amount: d.amount,
          date: d.date,
        });
      else nav(`/coach?q=${encodeURIComponent(t)}`);
    } catch {
      nav(`/coach?q=${encodeURIComponent(t)}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        void go();
      }}
      className="relative"
    >
      <input
        value={text}
        onChange={(e) => setText(e.target.value)}
        maxLength={600}
        placeholder={
          placeholder ?? "“$12 lunch”, “got $80 from a gig”, or ask anything"
        }
        className={big ? "field h-14 pr-14 text-[1.02rem]" : "field h-12 pr-12"}
        aria-label="Tell BudgetWise"
      />
      <button
        type="submit"
        disabled={busy || !text.trim()}
        aria-label="Send"
        className={`absolute grid place-items-center rounded-lg bg-forest text-white disabled:opacity-40 dark:text-canvas ${big ? "right-2 top-2 h-10 w-10" : "right-1.5 top-1.5 h-9 w-9"}`}
      >
        {busy ? <Dots /> : <ArrowUp size={18} />}
      </button>
    </form>
  );
}
