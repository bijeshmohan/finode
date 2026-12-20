// A category's sheet on the Categories page: its icon, name, kind and note, then Edit (the category form, which comes
// back to Categories) and Delete (asked first; never for the built-in Uncategorised). Option B of
// https://claude.ai/artifact/SKHj94hshuGeEv12xioze7, the owner's choice, 2026-11-30: the Categories page is for adding,
// changing and removing categories; what each one took is on its own page.
import { Link } from "react-router";

import { messageOf } from "../../api/messages";
import { useToast } from "../../app/toast";
import { CategoryIconTile } from "../../components/CategoryIcon";
import { Icon } from "../../components/Icon";
import { Sheet } from "../../components/Sheet";
import styles from "./CategorySheet.module.css";
import { type CategoriesView, useCategoryChange } from "./queries";

type Row = CategoriesView["rows"][number];

export function CategorySheet({ row, tab, onClose }: { row: Row; tab: "expense" | "income"; onClose: () => void }) {
  const change = useCategoryChange();
  const toast = useToast();
  const back = encodeURIComponent(tab === "expense" ? "/categories?kind=expense" : "/categories");
  return (
    <Sheet open onClose={onClose} title={row.name} showTitle={false}>
      <div className={styles.head}>
        <CategoryIconTile name={row.icon} tint={row.tint} />
        <h2>{row.name}</h2>
      </div>
      <dl className={styles.facts}>
        <div>
          <dt>Kind</dt>
          <dd>{tab === "income" ? "Income" : "Expense"}</dd>
        </div>
        {row.details && (
          <div>
            <dt>Note</dt>
            <dd>{row.details}</dd>
          </div>
        )}
      </dl>
      {change.isError && (
        <p className={styles.error} role="alert">
          {messageOf(change.error)}
        </p>
      )}
      <div className={styles.actions}>
        <Link className={styles.edit} to={`/categories/${row.id}/edit?back=${back}`}>
          <Icon name="edit" />
          Edit
        </Link>
        {!row.built_in && (
          <button
            type="button"
            className={styles.delete}
            disabled={change.isPending}
            onClick={() => {
              const ask =
                `Delete ${row.name}? If there are entries, they stay in your history and reports, but it leaves ` +
                "your lists and pickers.";
              if (!window.confirm(ask)) return;
              change.mutate(
                { action: "delete", id: row.id },
                {
                  onSuccess: () => {
                    toast("Category deleted");
                    onClose();
                  },
                },
              );
            }}
          >
            <Icon name="trash" />
            Delete
          </button>
        )}
      </div>
    </Sheet>
  );
}
