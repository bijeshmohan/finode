# If something leaks

What to do when someone may have reached the server, a key or a person's books. Read it before the first people join, not
on the day. The commands run in finode's folder on the server; `$URL` is the database's address (`FINODE_DATABASE_URL`
without `+psycopg`). Do the steps in this order.

## 1. Stop it, and keep the evidence

```bash
docker compose stop app web                    # nobody reaches finode; the phone apps go on with the books on the phone
mkdir -m 700 ~/incident && docker compose logs --timestamps --no-color > ~/incident/finode.log
docker compose run --rm -e BACKUP_ONCE=1 backup   # the books and logins as they are now
```

Copy Supabase's sign-in log at once (Logs › Auth): the free plan keeps one day. Grafana keeps about two weeks. Write down
when you noticed, and what.

If the server itself may be broken into, don't clean it: take the logs, stop it in the provider's console, and set up a new
one with new keys.

## 2. Close the way in

- **Sign-up:** take `FINODE_SIGNUP_CODE` out of `.env` and set `FINODE_OPEN_SIGNUP=false`.
- **Keys:** replace each one that may have been seen. When the server or its `.env` was, that is all of them.

| Key | Where a new one is made | Then |
|---|---|---|
| `FINODE_SUPABASE_SERVICE_ROLE_KEY` (reads and changes everything) | Supabase › Project Settings › API Keys: create a new secret key, put it in `.env`, then delete the old one. An old `service_role` key can't be replaced alone: move both keys to the new kind, then disable the old ones there | step 4 |
| The database password, in `FINODE_DATABASE_URL` | Supabase › Database › Settings, "Reset database password" | step 4 |
| `RESTIC_PASSWORD` | `docker compose run --rm --entrypoint restic backup key passwd` asks for the new one | `.env` and your password manager. Whoever copied the store before can still open that copy with the old one |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | Backblaze › Application Keys: add a new one for the bucket, delete the old one | `.env` |
| `OBSERVE_OTLP_AUTHORIZATION` | Grafana Cloud › Access policies | `.env` |
| `FINODE_SIGNUP_CODE` | `openssl rand -base64 24`, when sign-up opens again | give it only to the next people |

- **Accounts of your own:** the password and two-step sign-in of Supabase, GitHub, the server's provider and Backblaze, when
  one of them may be how it happened.

## 3. Sign everyone out

```bash
psql "$URL" -c 'delete from auth.sessions'                                       # every browser, phone and connected app
psql "$URL" -c 'update api_tokens set revoked = now() where revoked is null'     # assistants' tokens
psql "$URL" -c 'update oauth_grants set revoked = now() where revoked is null'   # connected apps
```

A session that was already open keeps its short-lived pass for up to an hour. To end those too, in Supabase › Project
Settings › JWT Keys choose **Rotate keys**, then **Revoke** the previous one. Supabase hands out the old key for about 10
minutes more, so start finode (step 4) after that.

If password hashes may have been read (the database, the service key or the off-server copy with its password), ask everyone
to choose a new password with "Forgot password", and to change it anywhere else they used it.

## 4. Start again

```bash
docker compose up -d            # reads the new .env
docker compose run --rm -e BACKUP_ONCE=1 backup   # both lines: "backup ok" and "copied off the server"
```

Sign in yourself and look at the log before telling people it is back.

## 5. Tell people

Everyone whose data may have been seen, the same day and in plain words: what happened, when, what of theirs could be seen
(email address, books, contacts' names), what you did, what they should do now, and where to ask. Say what you don't know.

Indian law has duties here too: CERT-In's 2022 directions ask service providers to report an incident within 6 hours, and
the data protection rules (from May 2027) ask that the Data Protection Board and the people are told. Whether they bind a
small test is a question for a lawyer; nobody has checked it for finode.

## Rehearse it

Steps 2 to 4 can be tried on the development server at any time. They were written from the code and Supabase's
documentation on 2026-12-30 and have not been run from start to end.
