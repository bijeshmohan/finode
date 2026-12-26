// The frame of the public pages the app stores and the phone apps link to: they open without signing in.
import type { ReactNode } from "react";
import { Link } from "react-router";

import type { AuthOptions } from "../../hooks/options";
import styles from "./Legal.module.css";

export function LegalPage({ title, updated, children }: { title: string; updated?: string; children: ReactNode }) {
  return (
    <main className={styles.page}>
      <article className={styles.column}>
        <Link to="/">finode</Link>
        <h1>{title}</h1>
        {updated !== undefined && <p className={styles.updated}>Last updated {updated}</p>}
        {children}
        <nav className={styles.links} aria-label="More about finode">
          <Link to="/privacy">Privacy policy</Link>
          <Link to="/help">Help</Link>
          <Link to="/delete-account">Delete your account</Link>
        </nav>
      </article>
    </main>
  );
}

/** Where to write to whoever runs this finode (FINODE_SUPPORT_EMAIL). */
export function Contact({ options }: { options: AuthOptions }) {
  if (!options.support_email) return <>the person who gave you access to finode</>;
  return <a href={`mailto:${options.support_email}`}>{options.support_email}</a>;
}
