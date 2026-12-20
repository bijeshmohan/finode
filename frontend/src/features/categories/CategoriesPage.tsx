// The Categories page: two lists, Income and Expense (the owner's choice, 2026-12-20), each category by name with its
// note as the row's second line. Envelopes are apart from categories and live on the Envelopes page. No month and no
// figures. A row opens its sheet (Edit, Delete; https://claude.ai/artifact/SKHj94hshuGeEv12xioze7, option B); the line
// after each list adds one.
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

type Kind = "income" | "expense";

/** One kind's list: its heading, its rows in one card, and the line after them that adds one. */
function KindList({ kind, onOpen }: { kind: Kind; onOpen: (row: Row, kind: Kind) => void }) {
  const view = useCategories(kind);
  const page = view.data;
  const title = kind === "income" ? "Income" : "Expense";
  const add = `/categories/new?root=${kind}&back=${encodeURIComponent("/categories")}`;
  return (
    <section aria-labelledby={`categories-${kind}`}>
      <div className={look.sectionHead}>
        <h2 id={`categories-${kind}`}>{title}</h2>
      </div>
      {view.isError && <LoadError error={view.error} onRetry={() => void view.refetch()} />}
      {!page && !view.isError && <Skeleton hero={false} />}
      {page &&
        (page.rows.length ? (
          <>
            <Rows
              view={page}
              onOpen={(row) => {
                onOpen(row, kind);
              }}
            />
            {/* One add line after the list, not by the title (the owner's choice, 2026-12-01). */}
            <Link className={look.addRow} to={add}>
              <Icon name="plus" />
              Add {kind} category
            </Link>
          </>
        ) : (
          <div className={look.empty}>
            <p>No {kind} categories yet.</p>
            <Link className={look.button} to={add}>
              Add {kind === "income" ? "an income" : "an expense"} category
            </Link>
          </div>
        ))}
    </section>
  );
}

export function CategoriesPage() {
  const [open, setOpen] = useState<{ row: Row; kind: Kind } | null>(null);
  const show = (row: Row, kind: Kind) => {
    setOpen({ row, kind });
  };
  return (
    <>
      <InBar>
        <h1>Categories</h1>
      </InBar>
      <p className={look.muted}>
        What money came in as and went out on. Which part of your budget paid is in your{" "}
        <Link to="/envelopes">envelopes</Link>.
      </p>
      <KindList kind="income" onOpen={show} />
      <KindList kind="expense" onOpen={show} />
      {open && (
        <CategorySheet
          row={open.row}
          tab={open.kind}
          onClose={() => {
            setOpen(null);
          }}
        />
      )}
    </>
  );
}
