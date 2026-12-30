# finode documentation

finode is a personal finance app built on double-entry bookkeeping, with envelope budgeting: one app in the browser for phones and computers (React, on the same address as its JSON API), native apps for iPhone and Android, and an MCP server for AI assistants.

## Pick your path

| I want to… | Read |
|---|---|
| **use** finode (testers and the owner) | the [user guide](#user-guide) |
| **understand how it is built** | the [architecture](#architecture) |
| **change the code** | the [developer docs](#developer) |
| **set it up or deploy it** | the [README](../README.md) and [Data and operations](architecture/data-and-ops.md) |

## User guide

1. [Getting started](guide/getting-started.md): sign up, the first account, the first expense
2. [Accounts and categories](guide/accounts-and-categories.md)
3. [Transactions](guide/transactions.md): adding, splitting, upcoming
4. [Budgeting](guide/budgeting.md): envelopes, Unallocated, cards
5. [Settings and your data](guide/settings-and-data.md): currency, look, backup, export and import
6. [Contacts: lending, sharing a bill and settling up](guide/contacts.md)
7. [Using finode from an AI assistant](guide/mcp.md)

## Architecture

Read in this order:

1. [Overview](architecture/overview.md): layers, request flow, the pieces around the app
2. [The ledger](architecture/ledger.md): accounts, postings, balancing
3. [The budget](architecture/budget.md): the envelope arithmetic
4. [The app](architecture/web-ui.md): the React app, how a screen gets its data, its tests
5. [The design system](architecture/design.md): the look, the parts every page is made of, motion, the rules behind them
6. [MCP and authentication](architecture/mcp-and-auth.md): sign-in, tokens, OAuth, tools
7. [Data and operations](architecture/data-and-ops.md): schema, migrations, backup, Docker, deployment

## Developer

- [Code map](developer/code-map.md): where everything lives and where to start reading
- [The JSON API](developer/api.md): every route
- Reference, area by area (the detail behind `AGENTS.md`): [ledger](developer/reference/ledger.md), [budget](developer/reference/budget.md), [UI look](developer/reference/ui-look.md), [UI pages](developer/reference/ui-pages.md), [data and operations](developer/reference/data-and-ops.md), [the database schema](developer/reference/schema.md) (every table, column and rule, with diagrams), [observability](developer/reference/observability.md), [assistants](developer/reference/assistants.md), [contacts](developer/reference/contacts.md), [sync with the phones](developer/reference/sync.md), [staying ready for the app stores](developer/reference/stores.md), [if something leaks](developer/reference/if-something-leaks.md), [removed on purpose](developer/reference/removed.md)
- The native apps: [iPhone](../ios/README.md), [Android](../android/README.md), and [the files they share](../shared/README.md)
- [Conventions and how-tos](developer/conventions.md): the rules, adding a page, a tool, a migration, a setting
- [Why it is built this way](developer/decisions.md): the decisions that look odd until you know the reason

## About these docs

- Diagrams are [Mermaid](https://mermaid.js.org/); GitHub renders them.
- `AGENTS.md` in the repository root is the short rulebook for AI coding assistants (`CLAUDE.md` imports it); the detail lives in `developer/reference/`. When behaviour changes, update the matching page here, and `AGENTS.md` only if a rule changed.
- When a doc and the code disagree, the code is right. Please fix the doc.
