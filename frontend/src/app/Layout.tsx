// The frame of every signed-in screen: on phones a top bar and a tab bar with the "+" docked in the middle; from 60rem a
// sidebar instead of the tab bar. The top bar's left side is the page's own (components/TopBar: its title or its back
// link), its right side its own "…" menu, then the bell and Settings (your initial), all three the same round button; the name finode stays only in the sidebar.
import { useState } from "react";
import { NavigationType, NavLink, Outlet, ScrollRestoration, useLocation, useNavigationType } from "react-router";

import { Icon, type IconName } from "../components/Icon";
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
const BUDGETS: Page = { to: "/budget", label: "Budgets", icon: "budget" };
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
  const newEntry = useNewEntryUrl();
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  const [actions, setActions] = useState<HTMLElement | null>(null);
  return (
    <BarSlotProvider slot={slot} actions={actions}>
      <header className={styles.topbar} aria-label="Top bar">
        <div className={styles.slot} ref={setSlot} />
        <div className={styles.pageActions} ref={setActions} />
        <div className={styles.global}>
          <TodoBell place="bar" />
          <NavLink to="/settings" className={styles.avatar} aria-label="Settings">
            <Initial />
          </NavLink>
        </div>
      </header>

      <aside className={styles.sidebar}>
        <NavLink to="/" className={styles.brand}>
          finode
        </NavLink>
        <NavLink to={newEntry} className={styles.sidebarNew}>
          <Icon name="plus" />
          <span>New transaction</span>
        </NavLink>
        <nav className={styles.sidenav} aria-label="Sidebar">
          {[HOME, BUDGETS, ACCOUNTS, CATEGORIES, TRANSACTIONS, PEOPLE].map((page) => (
            <PageLink key={page.to} page={page} />
          ))}
          <TodoBell place="side" />
          <PageLink page={{ to: "/settings", label: "Settings", icon: "gear" }} />
        </nav>
      </aside>

      <Offline />

      <main className={styles.main}>
        <div key={pathname} className={styles.screen} data-motion={arrival.motion}>
          <Outlet />
        </div>
      </main>

      <nav className={styles.tabbar} aria-label="Tab bar">
        <PageLink page={HOME} />
        <PageLink page={BUDGETS} />
        <NavLink to={newEntry} className={styles.fab} aria-label="New transaction">
          <Icon name="plus" />
        </NavLink>
        <PageLink page={ACCOUNTS} />
        <PageLink page={CATEGORIES} />
      </nav>
    </BarSlotProvider>
  );
}
