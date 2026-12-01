import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  House,
  MessageCircle,
  Moon,
  ReceiptText,
  Sun,
  UserRound,
} from "lucide-react";
import { api } from "@/lib/api";
import { cn } from "@/lib/format";
import { Logo } from "./ui";

const NAV = [
  { to: "/", label: "Home", icon: House, end: true },
  { to: "/spending", label: "Spending", icon: ReceiptText },
  { to: "/coach", label: "Coach", icon: MessageCircle },
  { to: "/you", label: "You", icon: UserRound },
];

function useTheme() {
  const [dark, setDark] = useState(() =>
    document.documentElement.classList.contains("dark"),
  );
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    try {
      localStorage.setItem("bw-theme", dark ? "dark" : "light");
    } catch {
      /* private mode */
    }
  }, [dark]);
  return { dark, toggle: () => setDark((d) => !d) };
}

function DemoNotice() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["state"], queryFn: api.state });
  if (!data?.demo) return null;
  return (
    <div className="mb-5 flex items-center justify-between gap-3 rounded-2xl border border-marigold/35 bg-marigold-soft px-4 py-2.5 text-[0.9rem]">
      <span>
        <strong>Sample mode:</strong>{" "}
        <span className="sm:hidden">Maya's made-up data.</span>
        <span className="hidden sm:inline">
          you're looking at Maya, a student who delivers for DoorDash and
          tutors. Nothing here is real.
        </span>
      </span>
      <button
        onClick={async () => {
          await api.reset();
          await qc.invalidateQueries();
        }}
        className="btn shrink-0 bg-surface px-3 py-1.5 text-[0.85rem] text-ink hover:bg-sunken"
      >
        Start my own
      </button>
    </div>
  );
}

export default function Layout() {
  const { dark, toggle } = useTheme();
  const loc = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [loc.pathname]);
  const ThemeIcon = dark ? Sun : Moon;
  return (
    <div className="min-h-screen">
      <header className="brand-header sticky top-0 z-30 flex min-h-[64px] items-center justify-between gap-3 border-b border-white/10 px-4 py-2 shadow-sm sm:px-8">
        <NavLink to="/" aria-label="BudgetWise home">
          <Logo />
        </NavLink>
        <nav className="hidden items-center gap-1.5 md:flex" aria-label="Main">
          {NAV.map(({ to, label, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                cn(
                  "rounded-xl px-4 py-2 text-sm font-semibold transition-colors",
                  isActive
                    ? "bg-white/15 text-white"
                    : "text-white/75 hover:bg-white/10 hover:text-white",
                )
              }
            >
              {label}
            </NavLink>
          ))}
        </nav>
        <button
          onClick={toggle}
          className="grid h-10 w-10 place-items-center rounded-xl text-white/80 hover:bg-white/10 hover:text-white"
          aria-label={dark ? "Light mode" : "Dark mode"}
        >
          <ThemeIcon size={18} />
        </button>
      </header>
      <main className="min-w-0 px-4 pb-28 pt-5 sm:px-8 md:pb-12 lg:pt-7">
        <div className="mx-auto max-w-[1240px]">
          <DemoNotice />
          <Outlet />
        </div>
      </main>
      <nav
        className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t border-line bg-surface/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden"
        aria-label="Main"
      >
        {NAV.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) =>
              cn(
                "flex flex-col items-center gap-0.5 py-2.5 text-[0.72rem] font-medium text-muted",
                isActive && "text-forest",
              )
            }
          >
            <Icon size={21} strokeWidth={2.1} /> {label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
