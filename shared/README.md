# shared/

Files that more than one part of finode reads. No code lives here, and nothing that only one part uses.

| Folder or file | What | Read by |
|---|---|---|
| `icons/` | `icons.json`: the apps' stroke icons. `category-icons.json`: the fixed set a category picks from, with its tints and the account types' icons (from Lucide, `category-icons.LICENSE`) | the web app, Android, iPhone (the category set); the server's tests hold its own list (`backend/finode/category_icons.py`) to it |
| `currencies.json` | the currencies a person can choose: code, name, decimals and sign | Android, iPhone; a server test holds its own list (`backend/finode/currencies.py`) to it |
| `api/` | `openapi.json`: the JSON API's schema, written by `npm --prefix frontend run gen:api` | the web app's types are generated from it; a server test fails when it is out of date |
| `examples/` | `format_cases.json`: how amounts and dates are written. `worked/`: sets of books and what the server answers for every page on them, written by `make worked-examples` (`docs/developer/reference/sync.md`) | the tests of the server and of every app that works the same thing out |

A change here can change every app: the iPhone's and Android's checks run on it too.
