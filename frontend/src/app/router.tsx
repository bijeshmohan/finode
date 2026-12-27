// Every address the app answers. Inside the layout a session is guaranteed (SessionProvider); sign-in stands outside.
// A screen's `handle` names the browser tab (backend/finode/title.tsx); "/" has none, it only leads on.
import { Navigate, Outlet, type RouteObject, useLocation } from "react-router";

import { EntryRoute } from "../features/entry/EntryRoute";
import { CrashPage, PlainCrashPage } from "./CrashPage";
import { NotFound } from "./NotFound";
import { TransactionsPage } from "../features/transactions/TransactionsPage";
import { AccountForm } from "../features/accounts/AccountForm";
import { AccountPage } from "../features/accounts/AccountPage";
import { AccountsPage } from "../features/accounts/AccountsPage";
import { EnvelopeForm } from "../features/envelopes/EnvelopeForm";
import { ToSortPage } from "../features/sort/ToSort";
import { EnvelopePage } from "../features/envelopes/EnvelopePage";
import { EnvelopesPage } from "../features/envelopes/EnvelopesPage";
import { ComingUpPage } from "../features/budget/ComingUpPage";
import { CategoriesPage } from "../features/categories/CategoriesPage";
import { CategoryForm } from "../features/categories/CategoryForm";
import { CategoryPage } from "../features/categories/CategoryPage";
import { ForgiveForm } from "../features/contacts/ForgiveForm";
import { OpeningForm } from "../features/contacts/OpeningForm";
import { ContactsPage } from "../features/contacts/ContactsPage";
import { ContactForm } from "../features/contacts/ContactForm";
import { ContactPage } from "../features/contacts/ContactPage";
import { ConsentPage } from "../features/consent/ConsentPage";
import { AssistantsPage } from "../features/settings/AssistantsPage";
import { DataPage } from "../features/settings/DataPage";
import { SettingsPage } from "../features/settings/SettingsPage";
import { TagsPage } from "../features/tags/TagsPage";
import { Forgot } from "../features/auth/Forgot";
import { Reset } from "../features/auth/Reset";
import { SignIn } from "../features/auth/SignIn";
import { SignUp } from "../features/auth/SignUp";
import { DeleteAccountPage } from "../features/legal/DeleteAccountPage";
import { HelpPage } from "../features/legal/HelpPage";
import { PrivacyPage } from "../features/legal/PrivacyPage";
import { Layout } from "./Layout";
import { CrashWatch } from "../hooks/crashes";
import { SessionProvider } from "../hooks/session";
import { TabTitle } from "../hooks/title";
import { ToastProvider } from "../hooks/toast";

/** An old address (/login, /signup), kept so bookmarks and mails still work. */
function MovedTo({ path }: { path: string }) {
  const { search } = useLocation();
  return <Navigate to={path + search} replace />;
}

/** Contacts were called People until 2026-12-27: an old /people address opens the same page under /contacts. */
function PeopleMoved() {
  const { pathname, search } = useLocation();
  return <Navigate to={pathname.replace(/^\/people/, "/contacts") + search} replace />;
}

/** "/" is where the app opens and where signing in leads: the first page, Envelopes (Home is put off for the first
 * release, 2026-12-23). What was handed over in the navigation (a toast) goes along. */
function Start() {
  const { state } = useLocation() as { state: unknown };
  return <Navigate to="/envelopes" state={state} replace />;
}

function SignedIn() {
  return (
    <SessionProvider>
      <CrashWatch />
      <Outlet />
    </SessionProvider>
  );
}

/** Toasts outlive the page that raised them, the sign-in screen included ("Your account was deleted"); the tab's title
 * follows every screen. */
function WithToasts() {
  return (
    <ToastProvider>
      <TabTitle>
        <Outlet />
      </TabTitle>
    </ToastProvider>
  );
}

export const routes: RouteObject[] = [
  {
    element: <WithToasts />,
    errorElement: <PlainCrashPage />,
    children: [
      { path: "/sign-in", element: <SignIn />, handle: { title: "Sign in" } },
      { path: "/login", element: <MovedTo path="/sign-in" /> },
      { path: "/sign-up", element: <SignUp />, handle: { title: "Sign up" } },
      { path: "/signup", element: <MovedTo path="/sign-up" /> },
      { path: "/forgot", element: <Forgot />, handle: { title: "Forgotten password" } },
      { path: "/reset", element: <Reset />, handle: { title: "Reset password" } },
      // Public: the app stores and the phone apps link here.
      { path: "/privacy", element: <PrivacyPage />, handle: { title: "Privacy policy" } },
      { path: "/help", element: <HelpPage />, handle: { title: "Help" } },
      { path: "/delete-account", element: <DeleteAccountPage />, handle: { title: "Delete your account" } },
      {
        element: <SignedIn />,
        children: [
          {
            element: <Layout />,
            errorElement: <CrashPage />,
            children: [
              {
                errorElement: <CrashPage />,
                children: [
                  { path: "/", element: <Start /> },
                  { path: "/transactions", element: <TransactionsPage />, handle: { title: "Transactions" } },
                  { path: "/transactions/new", element: <EntryRoute />, handle: { title: "New transaction" } },
                  {
                    path: "/transactions/:transactionId/edit",
                    element: <EntryRoute />,
                    handle: { title: "Edit transaction" },
                  },
                  { path: "/accounts", element: <AccountsPage />, handle: { title: "Accounts" } },
                  { path: "/accounts/new", element: <AccountForm />, handle: { title: "Add account" } },
                  { path: "/accounts/:accountId/edit", element: <AccountForm />, handle: { title: "Edit account" } },
                  { path: "/envelopes", element: <EnvelopesPage />, handle: { title: "Envelopes" } },
                  { path: "/envelopes/new", element: <EnvelopeForm />, handle: { title: "Add envelope" } },
                  { path: "/envelopes/to-sort", element: <ToSortPage />, handle: { title: "To sort" } },
                  { path: "/envelopes/:envelopeId", element: <EnvelopePage />, handle: { title: "Envelope" } },
                  {
                    path: "/envelopes/:envelopeId/edit",
                    element: <EnvelopeForm />,
                    handle: { title: "Edit envelope" },
                  },
                  // The monthly Budgets page and its Move money went with classic envelopes (2026-12-19): old links land on
                  // the Envelopes page.
                  { path: "/budget/coming-up", element: <ComingUpPage />, handle: { title: "Coming up" } },
                  { path: "/tags", element: <TagsPage />, handle: { title: "Tags" } },
                  { path: "/people/*", element: <PeopleMoved /> },
                  { path: "/contacts", element: <ContactsPage />, handle: { title: "Contacts" } },
                  { path: "/contacts/new", element: <ContactForm />, handle: { title: "Add contact" } },
                  { path: "/contacts/:contactId", element: <ContactPage />, handle: { title: "Contacts" } },
                  { path: "/contacts/:contactId/edit", element: <ContactForm />, handle: { title: "Edit contact" } },
                  {
                    path: "/contacts/:contactId/opening",
                    element: <OpeningForm />,
                    handle: { title: "Opening balance" },
                  },
                  { path: "/contacts/:contactId/forgive", element: <ForgiveForm />, handle: { title: "Forgive" } },
                  {
                    path: "/contacts/:contactId/opening/:transactionId/edit",
                    element: <OpeningForm />,
                    handle: { title: "Edit opening balance" },
                  },
                  // A group's page went with the groups of categories (2026-11-23): old links land on Envelopes.
                  { path: "/categories", element: <CategoriesPage />, handle: { title: "Categories" } },
                  { path: "/categories/new", element: <CategoryForm />, handle: { title: "Add category" } },
                  { path: "/categories/:categoryId", element: <CategoryPage />, handle: { title: "Categories" } },
                  {
                    path: "/categories/:categoryId/edit",
                    element: <CategoryForm />,
                    handle: { title: "Edit category" },
                  },
                  { path: "/accounts/:accountId", element: <AccountPage />, handle: { title: "Accounts" } },
                  { path: "/settings", element: <SettingsPage />, handle: { title: "Settings" } },
                  { path: "/profile/data", element: <DataPage />, handle: { title: "Your data" } },
                  { path: "/profile/assistants", element: <AssistantsPage />, handle: { title: "AI assistants" } },
                  { path: "/oauth/consent", element: <ConsentPage />, handle: { title: "Connect an app" } },
                  { path: "*", element: <NotFound />, handle: { title: "Page not found" } },
                ],
              },
            ],
          },
        ],
      },
    ],
  },
];
