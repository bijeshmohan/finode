# The app: conventions, look and motion

How the finode app (`frontend/`, React + TypeScript + Vite) is built and how it looks and moves: amounts, signs, tiles, sheets, dark mode, the design system. Dates in headings are when a decision was made; most were made on the server-rendered pages the app replaced on 2026-11-17 and carried over unchanged. The rules summary is in `AGENTS.md`.

## How the app is put together

- **One address.** The app is static files served by the `web` container (nginx); the API answers on the same address (Traefik sends `/api`, `/mcp`, `/.well-known` and the API docs to the `app` container). The app calls `/api/...` on its own origin with the session cookie and `X-Finode: 1`; nothing else is built in.
- **Data.** Every screen reads its view endpoint (`/api/views/…`) through TanStack Query (`useApi()`, `data()`); cached views share the key prefix `["views"]` and a change to the books refreshes them all. Rows, totals, words and signs come from the server (`services/transaction_rows.py` and the `*_view.py` services); the app does no ledger arithmetic.
- **Layout** (`frontend/src/app/Layout.tsx`): on phones a slim top bar and a bottom tab bar of four tabs (Home, Budgets, Accounts, Categories) with the **"+" docked in the middle** (nothing floats over the page). Transactions has no tab: it is reached from "View all" on Home and from the sidebar. From 60rem a fixed sidebar (the new-entry button, the four sections, Transactions last, Settings at the foot) replaces the tab bar, and the page is one calm column. **The top bar's left side is the page's own** (option B of https://claude.ai/artifact/3K1JhtWgR85CTmKz8bj2kw, the owner's choice, 2026-12-01; `components/TopBar`: a page wraps it in `<InBar>`): a main page (Budgets, Accounts, Categories, Transactions, Settings) puts its title there, and Home its greeting; nothing else shares the title's line (Accounts' and Categories' add lines follow their lists, the owner's choice, 2026-12-01); a page opened from another puts its **back link** there and keeps its own title on the page, so no page spends a row on the way back. The right side is the to-do bell and Settings. The name finode is only in the sidebar. From 60rem the bar stays over the page's column with just the page's side (the bell and Settings are in the sidebar). A month pill is too wide to share the bar on a phone: Home and Budgets keep it at their hero's top right (the owner's choice, 2026-12-01), Transactions and a category's page on a row of its own at the right (`look.pillRow`). The "+" stays on every screen, the Add and Edit screens included (2026-11-16). On an account's or a category's page the "+" starts an entry for it and comes back there (`frontend/src/app/newEntry.tsx`).
- **Scrolling** (2026-12-06): a page opened from another starts at its top, and Back returns to where you were (`<ScrollRestoration />` in the layout). Before it, a page kept the last page's scroll, and on iOS Safari a shorter page showed as a blank screen until you scrolled up. A navigation that only opens a sheet over the page (`?open=`, `features/transactions/useOpenEntry.ts`) passes `preventScrollReset`, so the list stays put behind it. Guarded by `backend/tests/e2e/test_scroll.py`.
- **The tab's title** is the screen's name and "finode" ("Accounts · finode"): each route's `handle: { title }` in `frontend/src/app/router.tsx`, or, once loaded, the name of the account, category, person or budget group shown (`useTabTitle`, `frontend/src/app/title.tsx`). Home is plain "finode". A new screen gets a title; `frontend/src/app/title.test.tsx` lists the routes without one.
- **Forms** end in one full-width primary button with no Cancel (the back link is the cancel; sheets keep theirs). A screen opened from several places takes `back`, passed through `lib/safeNext.ts` (only an address inside the app).

## Amount fields

`AmountField` and `lib/amount.ts`: as it is typed or pasted an amount keeps only digits, commas and **one** decimal point (none for a currency without decimals), and no more decimals than the currency keeps (rupees 2, yen 0); zeros in front are dropped. When the field is left it is written out whole (`tidyAmount`: `1.` is 1.00, `.5` is 0.50; empty stays empty). The server checks again (`check_places`). Amounts are strings end to end, never `Number`.

On a new entry the amount takes the focus only on a computer (`(hover: hover) and (pointer: fine)`); on a phone the grey 0.00 stays until the first digit, since focusing would raise the keypad over the screen. The rupee sign sits right against the digits and the field is as wide as what is typed, with no box or ring around it.

## Lakhs and crores

For INR the whole part of an amount is grouped the Indian way (`12,34,567.00`), every other currency in thousands (`1,234,567.00`): `groupingFor` in the app, `formatting.grouping_for` on the server for the few sentences it words itself. `backend/tests/format_cases.json` holds both to the same answers. Only the rupee is grouped this way.

## The rupee sign and what was added automatically

For INR the unit is the rupee sign, **in front**; in a large figure (`components/Figure`: Home, Budgets' Ready to assign, an account's balance) it is smaller (0.62 of the digits), muted and raised. Other currencies keep their code after the amount. Lists and the Accounts page carry the unit too, signed (below). The sign comes from our own fonts (both IBM Plex files carry U+20B9). What an assistant or a recurring rule added is **violet** (`--auto`) in the details sheet ("Added by Claude", "Recurring"); list rows do not say it (they have two lines, below).

## Signs and the pace notch

**Amounts are signed, the sign before the currency** (the owner's choice, 2026-12-07, replacing "no minus on ordinary spending"): `+₹1,200.00` for money coming in, `−₹500.00` for money going out, `₹250.00` (no sign) for a move between one's own accounts (`components/SignedAmount` in lists, `lib/money.signedMoney` in sentences). The sign and the ₹ sit close together: in a list they are drawn in the text face, not as monospace figures, so they do not each take a digit's width; in a large figure the sign is small and muted with the ₹, so the digits lead (option A of the owner's spacing choice, 2026-12-07). Every transaction list does it: Home and Transactions (by the row's `kind`), the Upcoming card and Coming up (their `kind`), an account's or a category's page (the server's `inflow` / `outflow`: on a spending category a refund comes in, on an earning one what is given back goes out). The Accounts page signs every balance as it stands for the person: what an account holds `+`, what a card or a loan owes `−` (`owed` on the card), the type totals the same, net worth by its own sign (`Figure` with `sign`: `+₹54,700.00`), and the hero's line ("+₹4,460.00 in your accounts · −₹300.00 on cards"). **Green still means money coming in** and only income rows are green; a minus is plain ink, and red stays for a real negative (an overspent category's "left"). Other large figures (Home, Budgets, an account's balance) keep the rupee before a minus (`₹−1,200.00`). The server decides each row's sign (`kind`, `inflow`, `outflow`, `owed`).

Every progress bar is **3 px thick**, from the one token `--bar-h`: change it there, never per bar. Bars of the current month carry a **pace notch** (a small triangle under the bar) at how far through the month today is (`pace`, from `clock.month_progress`; none for other months).

## The "i" beside Home's and Budgets' figure

A round, faint `i` (`components/CalcInfo`) beside **Left to spend** (Home) and **Ready to assign** (Budgets) opens, under the figure, the sum behind it with the person's own numbers. Home: carried in + assigned this month − spent = left. Budgets: money in the accounts − set aside for card bills − left in the categories − assigned to later months = ready to assign (the panel shows the true figure; the headline stays at zero). Every line shows even at zero so the column adds up; a negative line flips its sign. If the budget's arithmetic changes, change these lines and their tests.

## Offline and failed saves

`frontend/src/app/Offline.tsx` shows "You're offline…" while the device has no connection. A save that cannot reach the server says "finode can't be reached" and a server failure "Something went wrong"; the server's own words show only when it gave them as JSON (`api/messages.ts`). **A form is never cleared on failure.** There is no offline queue: nothing is saved until the connection is back. Browser tests: `backend/tests/e2e/test_states.py`. Empty states are a short sentence and one next step (`components/EmptyState`).

## The hero card and plain lists (2026-11-24)

**A page's hero is its one card; everything under it is plain** (look A of three, the owner's choice: https://claude.ai/artifact/CaUTCDdFdir8yjpRyMnnYH). The hero, the page's figure and what explains it, is a white card (`--surface`, a `--tile-border` hairline, `--radius`): `look.hero` on Budgets, Categories, Coming up, People and Accounts ("In your accounts", with what is owed on the cards apart), Home's month at a glance (the same card, so its month pill and Budgets' sit on one line), and `look.heroCard` around an account's, a category's or a person's balance (a card's bill sits inside it, past a hairline). The lists under it sit on the page itself: no box, rows parted by a `--border` hairline (between rows led by an icon tile it starts at the text, `--tile-inset` in, so the tiles stand in a clear column: the owner's choice, 2026-11-29, https://claude.ai/artifact/TGUcqJ1egHMmvxCEg5yW86), day headings and section heads as before, the add line ("+ Add category", "+ Add account") after the list (on Accounts one, after the last list: the owner's choice, 2026-12-01). What is dated ahead folds into a plain line between hairlines. Empty states are plain too. A page with no hero (Transactions, Recurring, Tags) has no card at all. Settings keeps its sections in tiles, and notices (Budgets' first-time intro, an overspent warning) keep their tint. `backend/tests/e2e/test_hero_cards.py` counts the cards on each page.

## Contrast (2026-11-04)

`--muted` is `#5a6560` in light (5.3 : 1 on the paper, 5.9 : 1 on a tile, 4.8 : 1 on a grey chip) and `#949eb0` in dark; `--faint` (3.7 : 1) is for placeholders and glyphs, not sentences. `frontend/src/styles/tokens.test.ts` fails if `--muted` drops under 4.5 : 1 in either theme.

## The Ledger look (2026-11-21)

Replaced the passbook look (2026-11-07) on the owner's pick of three directions (proposal: https://claude.ai/artifact/7G2Jcdo9rEDwWyLARcPzCy). **Ink on near-white paper, and no brand colour**: the page is `--bg` `#f4f5f2`, tiles are white (`--surface`) with a hairline (`--tile-border`), text is ink (`--text` `#16181d`), and **whatever you can act on is the same ink** (`--accent`: the primary button, the docked "+", the chosen switcher chip, focus and every progress bar). Dark is the mirror: a near-black page (`#0e0f11`), off-white ink (`#eceee9`) for text and actions. Because the interface itself has no colour, **green (money in) and red (a real negative) are the only colours on a screen**, and violet only marks what was added automatically.

**Type** is IBM Plex (OFL), self-hosted in `frontend/src/styles/fonts/` (`README.txt` says how each file was cut; about 40 KB for all three): **IBM Plex Sans** (variable, weight 400–700) for text (`--font-sans`), and **IBM Plex Mono** (500 and 600) for amounts (`--font-figure`), so every figure in a list lines up at the decimal point like a passbook column. The big figures (Home, Budgets, Accounts, an account, the Add screen's amount) are Mono 500 at 2.5rem with tight tracking: a monospaced figure is wide, so do not make it bigger, or a crore no longer fits a phone. That figure is the one loud thing on a screen; keep everything else quiet.

**Labels** over a figure, a day's heading in a list, the Add screen's "Paid from" / "Spent on" and Settings' section names are small **uppercase** labels (0.72–0.75rem, weight 600, `letter-spacing: 0.07em`, `--muted`).

**Corners** follow what a thing is: tiles and sheets `--radius` (14px), fields `--radius-sm` (10px), buttons `--radius-button` (10px), the docked "+" a rounded square (`--radius`); chips and switchers stay fully round.

## Category icons (2026-11-24)

A category's icon is a plain line drawing in `--muted`, 20 point, stroke 1.75, with nothing filled in behind it (the owner chose this over a tinted circle: mock-ups https://claude.ai/artifact/8eGK2R8VkPXdhZfb1htNXZ). `components/CategoryIcon` draws it from `category-icons.json` (a name the build does not know draws `tag`); the shared `Row` takes `icon` and puts it in a **rounded square tile** before the name (`CategoryIconTile`, built on `IconTile`: `--tile` (44 point) with a `--tile-icon` (24 point) icon, a 1px `--field-border` border, `--radius-sm` corners, nothing filled in, centred on the row's text; the owner's choices, 2026-11-29: option A of https://claude.ai/artifact/XKCsATyEgYMPap7giequBM, made larger by option A of https://claude.ai/artifact/TGUcqJ1egHMmvxCEg5yW86), so names line up; Categories and Budgets use the same tile, so Home, Transactions, Categories and Budgets draw it alike, the tiles of a list in one column. The Categories add line leads with the same tile, dashed, around its "+", so "Add category" lines up with the names (`backend/tests/e2e/test_icon_tiles.py` measures all of it). The pickers and the Add screen's chosen category (16 point) use the same drawing without a tile. The server says which icon a row leads with. `components/IconPicker` is the Icon field: the chosen icon and its name (or "Choose an icon"), opening a sheet with the groups as headings and a six-column grid; the chosen one is filled in ink. The Upcoming card keeps its date block as its lead and shows no icon.

**Account type icons** (2026-11-24) use the same drawing, from the `icon` the views send: in the tile that leads every account row (Accounts, Pinned, a group's rows; the type's heading on Accounts is a quiet label without one since 2026-11-30, option D of https://claude.ai/artifact/7ptcgQ5kZL7HoRoajMvqwe), 20 point beside an account's name on its page, and above the label in the account form's and the "New account" sheet's **Kind** chips (`Chips` options take an `icon`; with icons the chips stand taller and wrap their labels, icons lined up at the top). Settings' order of types reads them from `category-icons.json` `types`.

## Colours and dark mode

Every colour is a token in `frontend/src/styles/tokens.css`. Both dark blocks (the automatic `prefers-color-scheme` one and the chosen `data-theme="dark"` one) define the same tokens (`frontend/src/styles/tokens.test.ts`). The look (auto, light, dark) is chosen on Settings and kept in this browser (`lib/theme.ts`); `index.html` applies it before the first paint. Form fields use `--field-border`, stronger than the hairline `--border` in dark. `favicon.svg` and `apple-touch-icon.png` follow the ink palette (`favicon.svg` in both themes); the phone's status bar takes the page's own colour (`theme-color`).

## One design system (2026-10-23)

Every screen is made of the same parts (`frontend/src/components/`), so none looks like it came from another app:

- **Switcher** (`Chips`): one segmented control for every "which list" (Spending · Earning on Categories, the Add screen's Expense · Income · Transfer).
- **Row** (`Row`): a title, a quiet second line, the figure at the right, and **never a third line** (no "Recurring", "Added by…", "Posts…" or "Repeats" under it: the sheet says those), so every row's icon tile sits the same way (the owner's choice, 2026-11-29). An entry with no payee leads with where the money went. A transaction's second line is the server's (`row_line`, drawn by `components/RowLine`; see ui-pages.md, "A row's second line"). Rows open a screen or a sheet; destructive actions live there, never on rows, and deleting is for good (the app asks first).
- **Head** (`components/Page.module.css`): the title (in the top bar; the month pill, `MonthPill`, in the hero or on its own row where the screen has a month), a label over one large figure (`Figure`) and one quiet line under it; Accounts, Categories and Budgets open the same way.
- **Month pill** (`MonthPill`): ‹ Nov 2026 › as plain text, with the native month picker laid invisibly over the name.
- **Empty state** (`EmptyState`): a sentence and one pill button.
- **Day labels** in transaction lists carry what was spent that day at the right, on a day with more than one entry.

New screens reuse these parts, not draw their own. **Undo was removed** with the history (see [removed.md](removed.md)): a toast is a message only. **What needs a decision** sits under the bell (`features/todo`).

## Sheets and the wide screen

`components/Sheet` is a modal `<dialog>`: it slides up from the edge on phones and rises gently on wide screens, Escape and a tap on the dim area close it, and focus goes back to what opened it. **A press that starts inside a sheet never closes it**, even when the sheet moves under the finger, and **a press that starts on its Save saves** wherever the finger lifts inside the sheet (the keyboard closing moves it; without this, Save took a second tap). While a field in a bottom sheet has focus the sheet sits above the soft keyboard (`--kb`, and on an iPhone or iPad `--kb-bar` for Safari's form bar). Pickers are our own sheets (`components/lines/Picker`: a search, group headings, a balance beside an account, the other side's account greyed, "＋ New"), the same on iOS and Android.

From 60rem with a mouse (`(min-width: 60rem) and (hover: hover)`), a transaction's details open as a **panel beside the list** (`panelOnWide`: not modal, with a close button; another row replaces it). Phones, touch screens and narrower windows keep the bottom sheet.

## Motion

Sheets slide (CSS `@starting-style` on the dialog) and toasts rise in and fade. Reduced motion turns movement off; the browser tests run with reduced motion so measured positions never catch a screen mid-move.
