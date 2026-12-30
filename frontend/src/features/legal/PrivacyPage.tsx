// The privacy policy. It says what finode really does: a change to what is kept, who else handles it or how long it
// stays changes this page and its date (docs/developer/reference/data-and-ops.md).
import { Link } from "react-router";

import { WithOptions } from "../../components/WithOptions";
import { Contact, LegalPage } from "./LegalPage";

export function PrivacyPage() {
  return (
    <WithOptions>
      {(options) => (
        <LegalPage title="Privacy policy" updated="27 December 2026">
          <p>
            This policy covers the finode website and the finode apps for iPhone and Android.
            {options.operator_name ? ` finode is run by ${options.operator_name}.` : ""} finode keeps what you record so
            you can see your own money. It has no ads and no tracking, and your data is never sold.
          </p>

          <h2>What finode keeps</h2>
          <ul>
            <li>
              <strong>Your sign-in:</strong> your email address, and your password in a scrambled form that nobody can
              read back. With two-step sign-in, also the key your authenticator app makes its codes from.
            </li>
            <li>
              <strong>Your profile:</strong> your name if you give one, your currency and your settings.
            </li>
            <li>
              <strong>Your books:</strong> the accounts, transactions, categories, envelopes, tags and notes you enter.
              finode does not connect to your bank and never asks for bank passwords or card numbers.
            </li>
            <li>
              <strong>Contacts you add:</strong> the names and details you type to keep track of what you share, lend or
              borrow. finode never reads your phone&apos;s contacts and does not contact them.
            </li>
            <li>
              <strong>Technical records:</strong> the server logs each request: when it came, which kind it was, how
              long it took, whether it worked or which rule stopped it, which finode app and version sent it and which
              account made it, never what you entered. When a request is refused, such as a wrong password, it also logs
              the internet address. This keeps finode running and slows down password guessing. If finode uses a
              monitoring service, it gets these records without the account and the internet address.
            </li>
            <li>
              <strong>Crash reports, only if you allow them:</strong> when a finode app stops working, it can say which
              part of the code failed, the app&apos;s version, the version of your phone&apos;s system or your browser,
              and the phone&apos;s model. A report never says what you entered or who sent it, and is kept only in the
              technical records. This is off until you turn it on, on each device, and you can turn it off at any time
              in Settings.
            </li>
          </ul>

          <h2>What it is used for</h2>
          <p>
            Only to run finode for you: signing you in, showing your books, keeping your devices in step, and fixing
            what goes wrong.
          </p>

          <h2>Who else handles it</h2>
          <ul>
            <li>
              <strong>Supabase</strong> provides the database and the sign-in, and a hosting company runs the server.
              Copies of the database&apos;s backups may be kept with a storage company, encrypted so that it can&apos;t
              read them. An email service delivers the codes and links finode emails you. They handle the data only to
              provide those services, and must protect it as this policy does.
            </li>
            <li>
              <strong>AI assistants, only if you connect one.</strong> An assistant you connect can read or change your
              books as far as you allowed. What it reads is then covered by that assistant&apos;s own policy. You can
              disconnect it at any time in Settings.
            </li>
            <li>
              <strong>Authorities,</strong> if the law requires it.
            </li>
          </ul>
          <p>The people who run the server can technically reach the data. They look at it only to fix a problem.</p>

          <h2>On your phone</h2>
          <p>
            The phone apps work without an account. Your books are then only on your phone, and nothing you enter is
            sent to finode. When you turn on sync, the phone keeps a copy and finode&apos;s server has your books too.
            Turning sync off leaves your books on the phone and in your account. If your phone makes backups with Apple
            or Google, your books are in them; your sign-in is not. Removing the app deletes what it keeps on the phone.
            Face ID, fingerprint and screen lock checks are done by your phone; finode never sees them.
          </p>

          <h2>How long it is kept</h2>
          <p>
            Your data stays until you delete it. When you erase your books or delete your account, the data is removed
            from finode straight away. Backup copies of the database are kept for a limited time, normally 14 days, and
            then deleted.
          </p>

          <h2>Your choices</h2>
          <p>
            You can see and correct everything in the app, download all of it in Settings, and{" "}
            <Link to="/delete-account">delete your account</Link>. You can also write to <Contact options={options} />{" "}
            to ask about your data, withdraw your consent or make a complaint.
          </p>

          <h2>Security</h2>
          <p>
            Data travels over an encrypted connection, and each contact can reach only their own books. No service can
            promise perfect security, so use a password you use nowhere else.
          </p>

          <h2>Children</h2>
          <p>finode is meant for adults, and is not for anyone under 18.</p>

          <h2>Changes</h2>
          <p>If this policy changes, the new version appears here with a new date.</p>
        </LegalPage>
      )}
    </WithOptions>
  );
}
