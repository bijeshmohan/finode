# The design system

finode looks the way it does on purpose: **calm, minimal and quick to enter**. This page describes the look, the small set of parts every screen is built from, the motion, and the rules that keep new screens consistent. The parts are React components in `frontend/src/components/`, each with its CSS Module. [The app](web-ui.md) covers how screens get their data.

## Principles

1. **Phones first.** Every page is one column that works on a phone; from 60rem up a fixed sidebar replaces the top bar and tab bar and the column is centred in the space beside it. Nothing floats over the page.
2. **Fewer boxes.** Removing something or adding whitespace is preferred to adding a border, badge or card. A box earns its place only when it groups things that need telling apart.
3. **Colour means money.** Green and red appear only for money coming in or going out (and for an envelope gone short or an error). Actions are plain ink (`#16181d` in light, off-white in dark), with no brand colour, and so are the progress bars. The other colours are quiet marks: a category's soft tint, blue for the budget and grey for the rest beside the account types, and a kind's own round mark (Expense red, Income green, Transfer yellow), and violet for tags.
4. **One of each part.** There is one switcher, one row, one tile, one sheet, one empty state. New pages reuse them; they do not draw their own.
5. **Calm motion.** Short, quiet transitions that explain a change (a chip gliding, a sheet rising). All of it switches off under `prefers-reduced-motion`.
6. **Nothing is lost on a failed save.** Forms are never cleared on an error, and the page says the entry is still there.

## Tokens

The tokens are CSS variables in `frontend/src/styles/tokens.css`, loaded first by `main.tsx`. Style with tokens only, never literal colours (the white switch knob is the one exception).

| Group | Tokens |
|---|---|
| Surfaces and text | `--bg`, `--surface`, `--surface-2`, `--text`, `--muted`, `--faint` |
| Lines | `--border`, `--field-border` (stronger in dark so empty fields show), `--tile-border` |
| Action | `--accent`, `--accent-hover`, `--accent-soft`, `--on-accent` |
| Meaning | `--positive`, `--negative`, `--danger`, `--danger-soft`, `--warn`, `--warn-soft` |
| Marks | `--tint-*` (category tiles, the budget's blue and grey), `--auto` (violet: tags), `--expense-dot`, `--income-dot`, `--transfer-dot` (the kinds) |
| Shape and size | `--radius` (14px, cards and sheets), `--radius-sm` and `--radius-button` (10px, fields and buttons), `--tap` (44px), `--topbar-h`, `--tabbar-h`, `--sidebar-w`, `--bar-h` (3px, every progress bar) |
| Type, space, motion | `--text-*` (one type scale), `--space-*` (one spacing scale), `--motion-*` and `--ease-out` |

**Dark mode.** There are three blocks: the light tokens on `:root`, an automatic `prefers-color-scheme: dark` block, and a manual `[data-theme="dark"]` block. The two dark blocks must define the same tokens (a test compares them). The choice is per browser (`lib/theme.ts`, in `localStorage`), applied by `index.html` before the first paint. `favicon.svg` is the app icon, light or dark with the browser; `apple-touch-icon.png` is the light one (`scripts/app-icon.py` draws them all).

**Type.** Inter for text and amounts (its tabular digits for amounts, so they line up), self-hosted (`frontend/src/styles/fonts/`, Latin plus the rupee sign; the `@font-face` rules are in `styles/base.css`, and the build gives the files hashed names). See "The Ledger look" in `reference/ui-look.md`. Text inputs are 16px or more so iOS does not zoom.

## Page anatomy

A page opens the same way:

1. **Title row** (`components/Page.module.css`): the title, with its quiet line under it where it has one. The page starts the same distance under it on every page (`--title-gap`), so titles and first cards line up; the month pill shares the line under the name (`PeriodLine`).
2. **Switcher** (full width, `Chips`): only Categories (Income or Expense; it stays under the top bar while the list scrolls) and Contacts (whom to show) have one.
3. **Hero**: a card with a small label above one large figure and what explains it: net worth on Accounts, the balance on an account's and an envelope's page. Envelopes, Categories and Transactions have none.
4. **The list**, in cards.
5. **A quiet "+ Add …" line** under it where something can be added.

Navigation is a bottom tab bar on phones (Envelopes, Accounts, Categories, Tags, with the "+" docked in the middle) and a sidebar from 60rem (new-transaction button, the same links, Transactions, Contacts, the to-do bell and Settings). The "+" stays on every screen but Add and Edit, which fill the screen.

## The parts

| Part | What it is |
|---|---|
| **Tile** | A soft rounded white slip (a hairline border in dark only) with a hairline between rows. One tile per day in transaction lists, per type on Accounts, per section in Settings. |
| **Row** (`Row`) | A name, at most one quiet second line, the figure at the right. An entry leads with its category's bare icon, a category with its tile; an envelope's row has a bar and no icon; an account's is its name and balance only. Rows open a screen or a sheet; destructive actions live there, not on rows. |
| **Month pill** (`MonthPill`) | `October ⌄` as plain text (`March 2025 ⌄` outside this year); tapping it opens a sheet of years and months. Screens that never look ahead grey the months after this one. A card's cycles use `CyclePill`, the same look. |
| **Months as bars** (`PeriodBars`) | A page's last six months under its title or at the foot of its card, older ones a swipe away; a tap goes to one. |
| **Bottom sheet** (`Sheet`) | A `<dialog>` that slides up (a transaction's details, filling and moving envelopes, the Filter, the pickers), above the soft keyboard while a field in it has focus. A press that starts inside never closes it. On a wide screen with a mouse a transaction's details are a panel beside the list. |
| **Toast** | A short message after saving or deleting. |
| **Empty state** (`EmptyState`) | A symbol, a title, a sentence and at most one button, without a box. |
| **Form** | Boxed fields in one card and **one full-width primary button, no Cancel** (the back link is the cancel; sheets keep theirs). |
| **Progress bar** | 3 px (`--bar-h`): on an envelope's row, what is left of its last fill. |
| **How it is worked out** (`CalcInfo`) | A small caret beside Net worth opens, in place, the sum behind the figure with the person's own numbers. |

## The Add screen

The Add screen (`features/entry`, described in full in `reference/ui-pages.md`) is the most used and the most designed:

- A large **amount** at the top, a bare figure: its width follows what is typed and the rupee sign sits right against it. A new entry starts there, on the device's own number pad, which shows only while an amount is typed. **+ Payee** sits right under it, and becomes the field, then the name.
- The kind, **Expense**, **Income** or **Transfer**, is at the top with its small round mark, the only colour of its own on the page: a tap changes it. The kind only narrows the account pickers.
- **Labelled rows** in one card: the accounts, the contacts of a shared bill, the category and the envelope. The category and the envelope are optional. Several of one kind each have an amount, and the last takes the rest.
- The **date** has a second card, and nothing optional takes room before it is used: a split, tags, a note and the rest wait in one quiet line (a floating toolbar on the phones), and become a row once said.
- **Payee suggestions** only while typing, one row on any width.

## Amounts

- **Typed amounts are cleaned as they are typed** (`lib/amount.ts`): digits, commas, one decimal point; leading zeros dropped; decimals stop at what the currency keeps. They are grouped as typed (`1,24,500` for rupees) with the cursor staying after the same digits; the app sends them without commas and the server checks again.
- **Shown amounts**: in lists and net worth the sign comes before the currency (`−₹1,200` spent, `+₹1,200` in and green, a transfer plain), drawn small with the `₹` so the digits lead (`SignedAmount`, `Figure`). A minus for spending is plain ink; only a real negative is red. Decimals show only when the amount has them (`₹1,200`, `₹1,870.50`). On an account's own page green and `+` mean what raises an asset or pays into a liability. For INR the whole part is grouped as lakhs and crores and large figures carry `₹` in front; other currencies are grouped in thousands with the code after.
- Amounts that touch the system's Opening Balances are muted and name only the other account.

## Motion

All in CSS, all off under reduced motion:

| What | How |
|---|---|
| Sheets | A sheet slides up with a fading dim area (`@starting-style` on the dialog); on a wide screen it rises gently. |
| Toasts | A toast rises in and fades out. |
| Switchers | The chosen pill glides to its new place (Income and Expense on Categories). |
| Chevrons | A fold's chevron turns as it opens. |
| Pages and figures | A page slides in from the side it was opened from, a tab fades in, a figure's digits roll to a new value. |

The browser tests run with reduced motion so measured positions never catch a screen mid-move.

## Offline and failure

`frontend/src/app/Offline.tsx` shows "You’re offline…" while the device has no connection, and a page not read yet says it opens by itself once it is back. A save that cannot reach the server or that the server fails says so in plain words, and the form keeps what was typed; the server's own words show only when it gave them as JSON. There is no offline queue: that is the phone apps', which keep their own books.

## Adding to the design

1. Reuse a part from the table above; if none fits, ask whether the page needs the new thing at all.
2. Use tokens, and define any new token in all three blocks of `tokens.css`.
3. Keep tap targets at `--tap` and text inputs at 16px.
4. Put anything that needs a real browser under a browser test in `backend/tests/e2e/` (run Chromium and WebKit; WebKit is the closest to iOS Safari); the rest is Vitest beside the component.
5. Update this page and `docs/developer/reference/ui-look.md` when a part changes.

Next: [MCP and authentication](mcp-and-auth.md).
