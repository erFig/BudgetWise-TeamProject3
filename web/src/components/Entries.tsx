import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { CreditCard, FileSpreadsheet, Trash2 } from "lucide-react";
import { api, type Entry } from "@/lib/api";
import { CatIcon, catInfo } from "@/lib/categories";
import { cn, money, shortDay } from "@/lib/format";

export function EntryRow({
  e,
  showDate = false,
  removable = false,
}: {
  e: Entry;
  showDate?: boolean;
  removable?: boolean;
}) {
  const qc = useQueryClient();
  const remove = async () => {
    const r = await api.remove(e.kind, e.id);
    await qc.invalidateQueries();
    toast(`Deleted ${e.title}`, {
      duration: 6000,
      action: {
        label: "Undo",
        onClick: async () => {
          await api.restore(r.kind, r.row);
          await qc.invalidateQueries();
        },
      },
    });
  };
  const sub =
    e.kind === "fund"
      ? "Goal fund"
      : e.kind === "income"
        ? "Money in"
        : e.refund
          ? `Refund · ${catInfo(e.category).label}`
          : catInfo(e.category).label;
  return (
    <li className="group flex items-center gap-3 py-2.5">
      <CatIcon id={e.kind === "income" ? "income" : e.category} size={16} />
      <div className="min-w-0 flex-1">
        <p className="truncate font-medium leading-tight">{e.title}</p>
        <p className="flex items-center gap-1.5 text-[0.8rem] text-muted">
          {showDate && <span>{shortDay(e.date)} ·</span>}
          <span>{sub}</span>
          {e.payment === "card" && (
            <CreditCard
              size={12}
              className="text-faint"
              aria-label="Credit card"
            />
          )}
          {e.source.includes("csv") && (
            <FileSpreadsheet
              size={12}
              className="text-faint"
              aria-label="From a statement"
            />
          )}
        </p>
      </div>
      <p
        className={cn(
          "num font-semibold",
          (e.kind === "income" || e.refund) && "text-forest",
          e.kind === "fund" && "text-marigold",
        )}
      >
        {e.amount > 0 ? "+" : "−"}
        {money(Math.abs(e.amount))}
      </p>
      {removable && (
        <button
          onClick={() => void remove()}
          aria-label={`Delete ${e.title}`}
          className="btn-ghost p-1.5 opacity-60 hover:text-berry group-hover:opacity-100 sm:opacity-0"
        >
          <Trash2 size={15} />
        </button>
      )}
    </li>
  );
}
