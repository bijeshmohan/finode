// Adding or editing an envelope (a spending category) or an income category: its name, its icon, its colour and a
// note. An edit sends only what changed. Opened with `back` (Envelopes, an envelope's page, the Categories page's sheet
// and +, a category's page) it goes back there; otherwise to Envelopes or Categories. Since 2026-12-19 a spending
// category is called an envelope everywhere (docs/developer/envelopes.md); under the hood it is the same row.
import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";

import { messageOf } from "../../api/messages";
import { useToast } from "../../app/toast";
import { ColourPicker } from "../../components/ColourPicker";
import { Icon } from "../../components/Icon";
import { InBar } from "../../components/TopBar";
import { IconPicker } from "../../components/IconPicker";
import { LoadError } from "../../components/LoadError";
import look from "../../components/Page.module.css";
import form from "../../components/Forms.module.css";
import { useAddCategory } from "../../components/lines/queries";
import { safeNext } from "../../lib/safeNext";
import { useTabTitle } from "../../app/title";
import { type CategoryFormView, type CategoryUpdate, useCategoryChange, useCategoryForm } from "./queries";

function FormBody({
  view,
  categoryId,
  from,
}: {
  view: CategoryFormView;
  categoryId: string | undefined;
  from: string | null;
}) {
  const toast = useToast();
  const navigate = useNavigate();
  const add = useAddCategory();
  const change = useCategoryChange();
  const remove = useCategoryChange();
  const editing = view.editing;
  const [name, setName] = useState(view.name);
  const [note, setNote] = useState(view.details ?? "");
  const [icon, setIcon] = useState<string | null>(view.icon ?? null);
  const [tint, setTint] = useState<string | null>(view.tint ?? null);
  const [problem, setProblem] = useState<string | null>(null);
  const earning = view.kind === "earning";
  const noun = earning ? "category" : "envelope";
  const Noun = earning ? "Category" : "Envelope";
  const home = earning ? "/categories" : "/envelopes";
  const back = from ? safeNext(from) : home;
  useTabTitle(editing ? `Edit ${noun}` : `Add ${noun}`);
  const backName =
    back.startsWith("/categories?") || back === "/categories"
      ? "Categories"
      : back === "/envelopes"
        ? "Envelopes"
        : view.name;

  const submit = () => {
    setProblem(null);
    const details = note.trim() || null;
    const failed = (e: unknown) => {
      setProblem(messageOf(e));
    };
    if (!editing) {
      if (!icon) {
        setProblem("Choose an icon");
        return;
      }
      add.mutate(
        { name: name.trim(), kind: view.kind, icon, tint, details },
        {
          onSuccess: () => {
            toast(`${Noun} added`);
            void navigate(back, { replace: true });
          },
          onError: failed,
        },
      );
      return;
    }
    const changes: CategoryUpdate = {};
    if (name.trim() !== view.name) changes.name = name.trim();
    if (details !== view.details) changes.details = details;
    if (icon && icon !== view.icon && !view.icon_fixed) changes.icon = icon;
    if (tint !== (view.tint ?? null) && !view.icon_fixed) changes.tint = tint;
    if (!categoryId || Object.keys(changes).length === 0) {
      void navigate(back);
      return;
    }
    change.mutate(
      { action: "update", id: categoryId, body: changes },
      {
        onSuccess: () => {
          toast(`${Noun} updated`);
          void navigate(back);
        },
        onError: failed,
      },
    );
  };

  return (
    <>
      <InBar>
        <Link className={look.back} to={back}>
          <Icon name="back" />
          {backName}
        </Link>
      </InBar>
      <h1 className={form.title}>{editing ? `Edit ${noun}` : `Add ${noun}`}</h1>
      <form
        className={form.form}
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        <label>
          Name
          <input
            type="text"
            maxLength={40}
            required
            placeholder={view.kind === "spending" ? "e.g. Groceries" : "e.g. Salary"}
            value={name}
            onChange={(event) => {
              setName(event.target.value);
            }}
          />
        </label>
        {!view.icon_fixed && (
          <IconPicker
            value={icon}
            onChange={(chosen) => {
              setIcon(chosen);
              setProblem(null);
            }}
          />
        )}
        {!view.icon_fixed && <ColourPicker tints={view.tints} value={tint} icon={icon} onChange={setTint} />}
        <details className={form.note} open={view.details ? true : undefined}>
          <summary>{view.details ? "Note" : "+ Add a note"}</summary>
          <label>
            <input
              type="text"
              maxLength={200}
              aria-label="Notes"
              value={note}
              onChange={(event) => {
                setNote(event.target.value);
              }}
            />
          </label>
        </details>
        {problem && (
          <p className={form.error} role="alert">
            {problem}
          </p>
        )}
        <div>
          <button
            type="submit"
            className={form.primary}
            disabled={add.isPending || change.isPending}
            aria-busy={add.isPending || change.isPending}
          >
            {editing ? "Save changes" : `Add ${noun}`}
          </button>
        </div>
      </form>
      {editing && categoryId && (
        <section className={form.danger}>
          {remove.isError && (
            <p className={form.error} role="alert">
              {messageOf(remove.error)}
            </p>
          )}
          <button
            type="button"
            className={form.dangerButton}
            disabled={remove.isPending}
            onClick={() => {
              if (!window.confirm(`Delete ${noun} '${view.name}'?`)) return;
              remove.mutate(
                { action: "delete", id: categoryId },
                {
                  onSuccess: () => {
                    toast(`${Noun} deleted`);
                    void navigate(home, { replace: true });
                  },
                },
              );
            }}
          >
            <Icon name="trash" />
            Delete {noun}
          </button>
          <p className={form.dangerHint}>
            {earning ? "A category" : "An envelope"} that was never used is removed for good. One with entries stays in
            your history and reports, but leaves your lists and pickers.
          </p>
        </section>
      )}
    </>
  );
}

/** /categories/new (?root=, ?back=) and /categories/:categoryId/edit (?back=). */
export function CategoryForm() {
  const { categoryId } = useParams();
  const [params] = useSearchParams();
  const query: { category_id?: string; root?: string } = categoryId ? { category_id: categoryId } : {};
  const root = params.get("root");
  if (!categoryId && root) query.root = root;
  const view = useCategoryForm(query);
  if (view.isError) return <LoadError error={view.error} onRetry={() => void view.refetch()} />;
  if (!view.data) return <h1 className="sr-only">{categoryId ? "Edit" : "Add"}</h1>;
  return <FormBody key={JSON.stringify(query)} view={view.data} categoryId={categoryId} from={params.get("back")} />;
}
