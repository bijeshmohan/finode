// The Transactions page's server data: a month's list a page at a time.
import { keepPreviousData, useInfiniteQuery } from "@tanstack/react-query";

import { data } from "../../api/client";
import { useApi } from "../../api/context";
import { VIEWS } from "../../api/views";

/** What the list is narrowed to, as the address holds it. */
export interface ListFilters {
  month?: string;
  account?: string;
  category?: string;
  merchant?: string;
  tag?: string;
  q?: string;
  kind?: string;
}

/** How many entries a page of the list asks for (a page can hold more: a day is never split). */
const PAGE_SIZE = 25;

export function useTransactionsPages(filters: ListFilters) {
  const api = useApi();
  return useInfiniteQuery({
    queryKey: [...VIEWS, "transactions", filters],
    queryFn: ({ pageParam }) =>
      data(
        api.GET("/api/views/transactions", {
          params: { query: { ...filters, offset: pageParam, limit: PAGE_SIZE } },
        }),
      ),
    initialPageParam: 0,
    // A page holds whole days: the next one starts after the rows already shown.
    getNextPageParam: (last, pages) => {
      const shown = pages.reduce((n, page) => n + page.rows.length, 0);
      return shown < last.total && last.rows.length > 0 ? shown : undefined;
    },
    // Another month or filter shows the last answer until the new one is in (no flash of "No transactions", and the
    // filters the page shows stay those in use).
    placeholderData: keepPreviousData,
  });
}
