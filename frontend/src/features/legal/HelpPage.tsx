// Help: how to reach whoever runs finode, and the questions people ask first. The app stores' support address.
import { Link } from "react-router";

import { WithOptions } from "../../components/WithOptions";
import { Contact, LegalPage } from "./LegalPage";

export function HelpPage() {
  return (
    <WithOptions>
      {(options) => (
        <LegalPage title="Help">
          <p>
            For a question or a problem, write to <Contact options={options} />. Say which phone or browser you use, and
            what you expected to happen.
          </p>

          <h2>I can&apos;t sign in</h2>
          {options.reset_enabled ? (
            <p>
              <Link to="/forgot">Choose a new password</Link> with the link finode emails you.
            </p>
          ) : (
            <p>Write to the address above to get back in.</p>
          )}

          <h2>Something I recorded isn&apos;t on my other phone</h2>
          <p>
            Open finode on the phone where you recorded it, with an internet connection. What waits there is sent, and
            the other phone shows it the next time you open finode on it.
          </p>

          <h2>I want a copy of my data</h2>
          <p>In Settings, choose Back up everything, or export a file for a spreadsheet.</p>

          <h2>Is finode connected to my bank?</h2>
          <p>
            No. finode shows only what you enter. It does not hold or move money, and nothing in it is financial advice.
          </p>
        </LegalPage>
      )}
    </WithOptions>
  );
}
