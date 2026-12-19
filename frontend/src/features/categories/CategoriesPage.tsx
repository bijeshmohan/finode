// The Categories page: the income categories by name, each with its note as the row's second line. Spending categories
// are envelopes since 2026-12-19 (the owner's choice, docs/developer/envelopes.md) and live on the Envelopes page, so the
// Spending/Earning switcher went. No month and no figures. A row opens its sheet (Edit, Delete;
// https://claude.ai/artifact/SKHj94hshuGeEv12xioze7, option B); the line after the list adds one.
import { useState } from "react";
import { Link } from "react-router";

import { CategoryIconTile } from "../../components/CategoryIcon";
import { Icon } from "../../components/Icon";
import { InBar } from "../../components/TopBar";
import { LoadError } from "../../components/LoadError";
import { Skeleton } from "../../components/Skeleton";
import look from "../../components/Page.module.css";
import styles from "../../components/Rows.module.css";
import { CategorySheet } from "./CategorySheet";
import { type CategoriesView, useCategories } from "./queries";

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
  const tab = "income";
  const view = useCategories(tab);
  const page = view.data;
  const [open, setOpen] = useState<Row | null>(null);
  const add = `/categories/new?root=income&back=${encodeURIComponent("/categories")}`;
  return (
    <>
      <InBar>
        <h1>Categories</h1>
      </InBar>
      <p className={look.muted}>
        What money comes in as. Spending goes in your <Link to="/envelopes">envelopes</Link>.
      </p>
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
            <p>No income categories yet.</p>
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
