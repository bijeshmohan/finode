// The frame of every signed-in screen: on phones a top bar and a tab bar with the "+" docked in the middle; from 60rem a
// sidebar instead of the tab bar. The top bar's left side is the page's own (components/TopBar: its title or its back
// link), its right side its own "…" menu, then the bell and Settings (your initial), all three the same round button; the name finode stays only in the sidebar.
import { type ReactNode, useRef, useState } from "react";
import {
  NavigationType,
  NavLink,
  Outlet,
  ScrollRestoration,
  useLocation,
  useNavigate,
  useNavigationType,
} from "react-router";

import { Icon, type IconName } from "../components/Icon";
import { type EntryKind, KindSheet } from "../components/KindSheet";
import { BarSlotProvider } from "../components/TopBar";
import { TodoBell } from "../features/todo/TodoBell";
import styles from "./Layout.module.css";
import { useProfile } from "./currency";
import { NewEntryProvider, useNewEntryUrl } from "./newEntry";
import { type Motion, screenMotion } from "./screenMotion";
import { Offline } from "./Offline";
import { useSession } from "./session";

interface Page {
  to: string;
  label: string;
  icon: IconName;
}

const HOME: Page = { to: "/", label: "Home", icon: "home" };
const BUDGETS: Page = { to: "/envelopes", label: "Envelopes", icon: "budget" };
const ACCOUNTS: Page = { to: "/accounts", label: "Accounts", icon: "accounts" };
const CATEGORIES: Page = { to: "/categories", label: "Categories", icon: "tag" };
const TRANSACTIONS: Page = { to: "/transactions", label: "Transactions", icon: "list" };
const PEOPLE: Page = { to: "/people", label: "People", icon: "user" };

function PageLink({ page, className = "" }: { page: Page; className?: string }) {
  return (
    <NavLink to={page.to} end={page.to === "/"} className={className}>
      <Icon name={page.icon} />
      <span>{page.label}</span>
    </NavLink>
  );
}

/** The first letter of your first name (or of your email) for the Settings button; the gear until it is known. */
function Initial() {
  const profile = useProfile();
  const { email } = useSession();
  const name = profile.data?.first_name?.trim() ?? "";
  const letter = (name === "" ? (email ?? "") : name).charAt(0).toUpperCase();
  return letter ? <span aria-hidden="true">{letter}</span> : <Icon name="gear" />;
}

/** The Add and Edit screens fill the screen in their kind's colour, with no bars (2026-12-13, the owner's choice). */
export function isEntryPage(pathname: string): boolean {
  return /^\/transactions\/(new|[^/]+\/edit)\/?$/.test(pathname);
}

/** Where the + leads for a kind: its usual address with ?kind= added. */
export function withKind(url: string, kind: EntryKind): string {
  return `${url}${url.includes("?") ? "&" : "?"}kind=${kind}`;
}

const HOLD_MS = 450;

/** The "+": a tap asks which kind (KindSheet); holding it goes straight to an expense. */
function NewEntryButton({ className, children }: { className: string; children: ReactNode }) {
  const url = useNewEntryUrl();
  const navigate = useNavigate();
  const [asking, setAsking] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const held = useRef(false);
  const go = (kind: EntryKind) => void navigate(withKind(url, kind));
  const stop = () => {
    clearTimeout(timer.current);
  };
  return (
    <>
      <button
        type="button"
        className={className}
        aria-label="New transaction"
        aria-haspopup="dialog"
        onPointerDown={() => {
          held.current = false;
          stop();
          timer.current = setTimeout(() => {
            held.current = true;
            go("expense");
          }, HOLD_MS);
        }}
        onPointerUp={stop}
        onPointerLeave={stop}
        onPointerCancel={stop}
        onContextMenu={(event) => {
          event.preventDefault();
        }}
        onClick={() => {
          if (held.current) {
            held.current = false;
            return;
          }
          setAsking(true);
        }}
      >
        {children}
      </button>
      <KindSheet
        open={asking}
        onClose={() => {
          setAsking(false);
        }}
        onPick={go}
      />
    </>
  );
}

export function Layout() {
  // A page opened from another starts at its top and Back returns to where you were. Without it a page kept the last
  // page's scroll, and on iOS Safari a shorter page showed as a blank screen until you scrolled up.
  return (
    <NewEntryProvider>
      <ScrollRestoration />
      <Frame />
    </NewEntryProvider>
  );
}

function Frame() {
  const { pathname } = useLocation();
  const navigation = useNavigationType();
  // Worked out while rendering, from the address before (React's way to adjust state to a new input).
  const [arrival, setArrival] = useState<{ path: string; motion: Motion }>({ path: pathname, motion: "fade" });
  if (arrival.path !== pathname) {
    setArrival({ path: pathname, motion: screenMotion(arrival.path, pathname, navigation === NavigationType.Pop) });
  }
  const bare = isEntryPage(pathname);
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  const [actions, setActions] = useState<HTMLElement | null>(null);
  return (
    <BarSlotProvider slot={slot} actions={actions}>
      <header className={styles.topbar} aria-label="Top bar" hidden={bare}>
        <div className={styles.slot} ref={setSlot} />
        <div className={styles.pageActions} ref={setActions} />
        <div className={styles.global}>
          <TodoBell place="bar" />
          <NavLink to="/settings" className={styles.avatar} aria-label="Settings">
            <Initial />
          </NavLink>
        </div>
      </header>

      <aside className={styles.sidebar} hidden={bare}>
        <NavLink to="/" className={styles.brand}>
          finode
        </NavLink>
        <NewEntryButton className={styles.sidebarNew}>
          <Icon name="plus" />
          <span>New transaction</span>
        </NewEntryButton>
        <nav className={styles.sidenav} aria-label="Sidebar">
          {[HOME, BUDGETS, ACCOUNTS, CATEGORIES, TRANSACTIONS, PEOPLE].map((page) => (
            <PageLink key={page.to} page={page} />
          ))}
          <TodoBell place="side" />
          <PageLink page={{ to: "/settings", label: "Settings", icon: "gear" }} />
        </nav>
      </aside>

      <Offline />

      <main className={bare ? `${styles.main} ${styles.bare}` : styles.main}>
        <div key={pathname} className={styles.screen} data-motion={arrival.motion}>
          <Outlet />
        </div>
      </main>

      <nav className={styles.tabbar} aria-label="Tab bar" hidden={bare}>
        <PageLink page={HOME} />
        <PageLink page={BUDGETS} />
        <NewEntryButton className={styles.fab}>
          <Icon name="plus" />
        </NewEntryButton>
        <PageLink page={ACCOUNTS} />
        <PageLink page={CATEGORIES} />
      </nav>
    </BarSlotProvider>
  );
}
