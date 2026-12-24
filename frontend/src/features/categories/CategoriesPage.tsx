// The Categories page: a sliding switch at the top picks Income or Expense (the owner's choice, 2026-12-20), then that
// kind's categories by name with each one's note as the row's second line. The switch stays under the top bar while a
// long list scrolls (the owner's choice, 2026-12-24). Envelopes are apart from categories and live on the Envelopes
// page. No month and no figures. A row opens its sheet (Edit, Delete;
// https://claude.ai/artifact/SKHj94hshuGeEv12xioze7, option B); the line after each list adds one.
import { useState } from "react";
import { Link, useSearchParams } from "react-router";

import { Chips } from "../../components/Chips";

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

const KINDS = [
  { value: "income", label: "Income" },
  { value: "expense", label: "Expense" },
] as const;

/** One kind's list: its rows in one card, and the line after them that adds one. */
function KindList({ kind, onOpen }: { kind: Kind; onOpen: (row: Row, kind: Kind) => void }) {
  const view = useCategories(kind);
  const page = view.data;
  const title = kind === "income" ? "Income" : "Expense";
  const back = kind === "income" ? "/categories" : "/categories?kind=expense";
  const add = `/categories/new?root=${kind}&back=${encodeURIComponent(back)}`;
  return (
    <section aria-label={title}>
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
  // The switch's place is kept in the address (?kind=expense), so Back and a reload land on the same list.
  const [params, setParams] = useSearchParams();
  const kind: Kind = params.get("kind") === "expense" ? "expense" : "income";
  const show = (row: Row, kind: Kind) => {
    setOpen({ row, kind });
  };
  return (
    <>
      <InBar>
        <h1>Categories</h1>
      </InBar>
      <div className={`${styles.catBar} ${styles.pinned}`}>
        <Chips
          label="Kind of category"
          options={KINDS}
          value={kind}
          onChange={(next) => {
            setParams(next === "income" ? {} : { kind: next }, { replace: true });
          }}
        />
      </div>
      <KindList key={kind} kind={kind} onOpen={show} />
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
