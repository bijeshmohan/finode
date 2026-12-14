// The Categories page: Spending or Earning, the categories by name, each with its note as the row's second line. No
// month and no figures: the Budgets page has them (the owner's choice, 2026-11-30, mock-ups
// https://claude.ai/artifact/MeLHp64iAQwr8aXPwteqxx). The page is for adding, changing and removing categories: a row
// opens its sheet (Edit, Delete; https://claude.ai/artifact/SKHj94hshuGeEv12xioze7, option B), the + by the title adds
// one. The tab lives in the address.
import { useState } from "react";
import { Link, useSearchParams } from "react-router";

import { CategoryIconTile } from "../../components/CategoryIcon";
import { Chips } from "../../components/Chips";
import { Icon } from "../../components/Icon";
import { InBar } from "../../components/TopBar";
import { LoadError } from "../../components/LoadError";
import { Skeleton } from "../../components/Skeleton";
import look from "../../components/Page.module.css";
import styles from "../../components/Rows.module.css";
import { CategorySheet } from "./CategorySheet";
import { type CategoriesView, useCategories } from "./queries";

const TABS = [
  { value: "expense", label: "Spending" },
  { value: "income", label: "Earning" },
] as const;

type Row = CategoriesView["rows"][number];

function Rows({ view, onOpen }: { view: CategoriesView; onOpen: (row: Row) => void }) {
  return (
    <div className={styles.tile} data-list-card="">
      {view.rows.map((r) => (
        <button
          key={r.id}
          type="button"
          className={styles.row}
          onClick={() => {
            onOpen(r);
          }}
        >
          <CategoryIconTile name={r.icon} tint={r.tint} />
          <span className={styles.main}>
            <span className={styles.name}>{r.name}</span>
            {r.details && <span className={styles.rowSub}>{r.details}</span>}
          </span>
        </button>
      ))}
    </div>
  );
}

export function CategoriesPage() {
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "income" ? "income" : "expense";
  const view = useCategories(tab);
  const page = view.data;
  const [open, setOpen] = useState<Row | null>(null);
  const here = tab === "income" ? "/categories?tab=income" : "/categories";
  const add = `/categories/new?root=${tab}&back=${encodeURIComponent(here)}`;
  return (
    <>
      <InBar>
        <h1>Categories</h1>
      </InBar>
      <div className={styles.catBar}>
        <Chips
          label="What to show"
          options={TABS}
          value={tab}
          onChange={(t) => {
            setParams(new URLSearchParams({ tab: t }));
          }}
        />
      </div>
      {view.isError && <LoadError error={view.error} onRetry={() => void view.refetch()} />}
      {!page && !view.isError && <Skeleton hero={false} />}
      {page &&
        (page.rows.length ? (
          <>
            <Rows view={page} onOpen={setOpen} />
            {/* One add line after the list, not by the title (the owner's choice, 2026-12-01). */}
            <Link className={look.addRow} to={add}>
              <Icon name="plus" />
              Add category
            </Link>
          </>
        ) : (
          <div className={look.empty}>
            <p>No {tab === "income" ? "earning" : "spending"} categories yet.</p>
            <Link className={look.button} to={add}>
              Add a category
            </Link>
          </div>
        ))}
      {open && (
        <CategorySheet
          row={open}
          tab={tab}
          onClose={() => {
            setOpen(null);
          }}
        />
      )}
    </>
  );
}
