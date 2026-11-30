// The Categories page: Spending or Earning, the categories by name, each with its note as the row's second line. No
// month and no figures: the Budgets page has them (the owner's choice, 2026-11-30, mock-ups
// https://claude.ai/artifact/MeLHp64iAQwr8aXPwteqxx). The + by the title adds one; the tab lives in the address.
import { Link, useSearchParams } from "react-router";

import { CategoryIconTile } from "../../components/CategoryIcon";
import { Chips } from "../../components/Chips";
import { Icon } from "../../components/Icon";
import { LoadError } from "../../components/LoadError";
import look from "../../components/Page.module.css";
import styles from "../../components/Rows.module.css";
import { type CategoriesView, useCategories } from "./queries";

const TABS = [
  { value: "expense", label: "Spending" },
  { value: "income", label: "Earning" },
] as const;

function Rows({ view }: { view: CategoriesView }) {
  const back = encodeURIComponent(view.tab === "income" ? "/categories?tab=income" : "/categories");
  return (
    <div className={styles.tile}>
      {view.rows.map((r) => (
        <Link key={r.id} className={styles.row} to={`/categories/${r.id}?back=${back}`}>
          <CategoryIconTile name={r.icon} />
          <span className={styles.main}>
            <span className={styles.name}>{r.name}</span>
            {r.details && <span className={styles.rowSub}>{r.details}</span>}
          </span>
        </Link>
      ))}
    </div>
  );
}

export function CategoriesPage() {
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "income" ? "income" : "expense";
  const view = useCategories(tab);
  const page = view.data;
  const add = `/categories/new?root=${tab}`;
  return (
    <>
      <div className={look.pageHead}>
        <h1>Categories</h1>
        <Link className={look.addButton} to={add} aria-label="Add category">
          <Icon name="plus" />
        </Link>
      </div>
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
      {page &&
        (page.rows.length ? (
          <Rows view={page} />
        ) : (
          <div className={look.empty}>
            <p>No {tab === "income" ? "earning" : "spending"} categories yet.</p>
            <Link className={look.button} to={add}>
              Add a category
            </Link>
          </div>
        ))}
    </>
  );
}
