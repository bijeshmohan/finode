// The Categories views as the server answers them, for the tests.
import type { CategoriesView, CategoryFormView, CategoryView } from "./queries";

export const ids = {
  food: "00000000-0000-4000-8000-00000000f00d",
  groceries: "00000000-0000-4000-8000-00000000f001",
  rent: "00000000-0000-4000-8000-00000000f0f0",
};

export function categories(over: Partial<CategoriesView> = {}): CategoriesView {
  return {
    tab: "expense",
    rows: [
      { id: ids.food, name: "Food", icon: "utensils", details: null, built_in: false },
      { id: ids.rent, name: "Rent", icon: "house", details: "Flat in Indiranagar, paid on the 5th", built_in: false },
      { id: ids.groceries, name: "Uncategorised", icon: "circle-dashed", details: null, built_in: true },
    ],
    ...over,
  };
}

export function category(over: Partial<CategoryView> = {}): CategoryView {
  return {
    id: ids.food,
    name: "Food",
    icon: "utensils",
    details: null,
    kind: "spending",
    built_in: false,
    closed_on: null,
    month: "2026-11",
    is_current: true,
    total: "350.00",
    can_delete: true,
    new_transaction_url: `/transactions/new?category=${ids.food}&back=/categories/${ids.food}`,
    entries: [],
    budget: {
      assigned: "500.00",
      activity: "350.00",
      available: "150.00",
      overspent_last_month: "0.00",
      of: "500.00",
      percent: 70,
      over: false,
    },
    ...over,
  };
}

export function categoryForm(over: Partial<CategoryFormView> = {}): CategoryFormView {
  return {
    editing: false,
    kind: "spending",
    name: "",
    details: null,
    icon: null,
    icon_fixed: false,
    tint: null,
    tints: ["amber", "orange", "rose", "violet", "blue", "cyan", "olive", "slate"],
    ...over,
  };
}
