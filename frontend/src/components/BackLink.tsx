// A page's way back to the one it was opened from: a real link (it can open in a new tab), which returns to that page as
// it was left, at the same place in its list (hooks/trail).
import type { ComponentProps } from "react";
import { Link } from "react-router";

import { useGoBack } from "../hooks/trail";

export function BackLink({ to, ...rest }: Omit<ComponentProps<typeof Link>, "to" | "onClick"> & { to: string }) {
  const goBack = useGoBack();
  return (
    <Link
      {...rest}
      to={to}
      onClick={(event) => {
        if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        goBack(to);
      }}
    />
  );
}
