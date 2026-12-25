// The Categories page: a sliding switch at the top picks Income or Expense (the owner's choice, 2026-12-20), then that
// kind's categories by name, each a name, an icon and a colour with no note (the owner's choice, 2026-12-24). The switch stays under the top bar while a
// long list scrolls (the owner's choice, 2026-12-24). Envelopes are apart from categories and live on the Envelopes
// page. No month and no figures. A row opens the category's own page, the only place it is changed or deleted (the
// owner's choice, 2026-12-24); the line after each list adds one.
import { Link, useSearchParams } from "react-router";

import { Chips } from "../../components/Chips";

import { CategoryIconTile } from "../../components/CategoryIcon";
import { Icon } from "../../components/Icon";
import { InBar } from "../../components/TopBar";
import { LoadError } from "../../components/LoadError";
import { EmptyAction, EmptyState } from "../../components/EmptyState";
import { Skeleton } from "../../components/Skeleton";
import look from "../../components/Page.module.css";
import styles from "../../components/Rows.module.css";
import { type CategoriesView, useCategories } from "./queries";

function Rows({ view }: { view: CategoriesView }) {
  return (
    <div className={styles.tile} data-list-card="">
      {view.rows.map((r) => (
        <Link key={r.id} className={styles.row} to={`/categories/${r.id}`}>
          <CategoryIconTile name={r.icon} tint={r.tint} />
          <span className={styles.main}>
            <span className={styles.name}>{r.name}</span>
          </span>
        </Link>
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
function KindList({ kind }: { kind: Kind }) {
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
            <Rows view={page} />
            {/* One add line after the list, not by the title (the owner's choice, 2026-12-01). */}
            <Link className={look.addRow} to={add}>
              <Icon name="plus" />
              Add {kind} category
            </Link>
          </>
        ) : (
          <EmptyState
            icon="tag"
            title={`No ${kind} categories`}
            action={<EmptyAction to={add}>Add category</EmptyAction>}
          >
            {kind === "income"
              ? "Say where money comes from, such as Salary."
              : "Say what money went on, such as Food."}
          </EmptyState>
        ))}
    </section>
  );
}

export function CategoriesPage() {
  // The switch's place is kept in the address (?kind=expense), so Back and a reload land on the same list.
  const [params, setParams] = useSearchParams();
  const kind: Kind = params.get("kind") === "expense" ? "expense" : "income";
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
      <KindList key={kind} kind={kind} />
    </>
  );
}
