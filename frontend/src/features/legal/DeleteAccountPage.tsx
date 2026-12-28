// How to delete an account, for anyone, the app installed or not: Google Play asks for a public page that says so.
import { Link } from "react-router";

import { WithOptions } from "../../components/WithOptions";
import { Contact, LegalPage } from "./LegalPage";

export function DeleteAccountPage() {
  return (
    <WithOptions>
      {(options) => (
        <LegalPage title="Delete your finode account">
          {options.can_delete_login ? (
            <>
              <p>You can do this yourself, with or without the app.</p>
              <ol>
                <li>
                  Open <Link to="/profile/data#delete-account">Delete my account</Link> and sign in if asked. In the
                  apps, it is under Settings, Delete your account.
                </li>
                <li>Type your email address to confirm.</li>
                <li>Choose Delete my account.</li>
              </ol>
              <p>
                If you can&apos;t sign in, write to <Contact options={options} /> from the email address of your
                account.
              </p>
            </>
          ) : (
            <p>
              Write to <Contact options={options} /> from the email address of your account and ask for it to be
              deleted.
            </p>
          )}

          <h2>What is deleted</h2>
          <p>
            Everything: your sign-in, your profile, your accounts, transactions, categories, envelopes, tags and
            contacts, and any assistant&apos;s access. It can&apos;t be undone, so download a backup first if you may
            want one.
          </p>

          <h2>What is kept</h2>
          <p>
            Nothing in finode itself. Backup copies of the database are kept for a limited time, normally 14 days, and
            then deleted.
          </p>

          <h2>Only want to start again?</h2>
          <p>
            <Link to="/profile/data#erase">Erase my books</Link> deletes what you recorded and keeps your sign-in.
          </p>
        </LegalPage>
      )}
    </WithOptions>
  );
}
