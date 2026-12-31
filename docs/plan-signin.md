# Plan: sign-in providers (user management as a module)

Status: plan written and decisions settled 2026-12-03 (see "Decisions"). Phase 1 built 2026-12-03 and released 2026-12-23 in harbor 0.3.1. Phase 2 (Tailscale sign-in) built 2026-12-30 and released in harbor 0.10.0, against a stand-in for `tailscale serve` written from its source (`tests/fake_serve.py`). A check on a real tailnet is still to do before relying on it.

## What was asked

- "User management as a module", for **other sign-in methods**, not just a smaller core (decided 2026-12-03). Today's passwords stay. The first new method is Tailscale identity, so harbor can be used from other devices on the tailnet without a harbor password.
- Permission checks stay in the core: `current_user()`, `can(permission)`, `guest_may`, `check_reach`.

## How sign-in works today

`HarborSignIn` is the shared server's `auth`. `user(headers)` tries, in order: a reader token (HTTP Basic), an extension token (`X-Harbor-Token`), then the session cookie. `public()` and `allows()` decide what is open signed out and what a token may reach. Users, roles, sessions and tokens all live in `Accounts` (`harbor.db`).

## Tailscale identity: what it gives

From Tailscale's docs ([Serve](https://tailscale.com/kb/1312/serve), "Identity headers"; checked 2026-12-03):

- `tailscale serve` proxies HTTPS from the tailnet to a service on `http://127.0.0.1` and adds `Tailscale-User-Login` (such as `alice@example.com`) and `Tailscale-User-Name`. It removes those headers from incoming requests, so a tailnet client can't send its own.
- They are added only for users. Tagged devices get none, and neither does Funnel (public) traffic. Users of other tailnets who accepted a share of the device do get them.
- Values may be RFC 2047 "Q"-encoded when they aren't ASCII.
- Tailscale's own advice: the service should listen on localhost only. Anyone who can reach it directly can set these headers.

## Design

### A sign-in interface in the core

- `HarborSignIn` becomes a chain of **providers**, each with `name` and `user(headers) -> user | None`. The first one that names a user wins. Today's three ways become the `local` provider, which is always there while accounts are on.
- A provider only says *who* the request is. The user record, role, permissions, prefs, audit and every check after that stay as they are. So a Tailscale user is an ordinary harbor account, with a role and permissions.
- A request carrying a harbor token or reader credentials is answered by `local` alone. If the credential doesn't work, no later provider is asked.
- No per-request address check. With `HARBOR_TRUST_PROXY` on, the shared server reports the forwarded client (a tailnet address), not the connection. What makes a trusted header safe is that harbor **listens only on loopback**, which `check_reach` enforces at start-up: every connection then comes from this machine (Tailscale Serve, or a local process that could read `harbor.db` anyway). The `HARBOR_LOCAL_PORT` listener is 127.0.0.1 too.

### The Tailscale provider (`HARBOR_TAILSCALE_SIGNIN=true`)

- It trusts `Tailscale-User-Login` only while `HARBOR_HOST` is a loopback address. `check_reach` refuses to start otherwise, because anyone on the LAN could send the header.
- The header's login must be linked to a harbor account (decision 1). An account that is disabled stays disabled.
- No session cookie. The proxy sends the identity with every request, so "Sign out" doesn't apply. The page hides it and says "Signed in through Tailscale as alice@example.com".
- Ambient like a cookie: a website you visit can make your browser send requests through Serve with your identity attached. Harbor's existing Origin and JSON-only checks on every POST are what stop that, as they do for the cookie today. GETs have no side effects.
- `check_reach` gets a Tailscale case: Serve gives HTTPS, so harbor itself stays on plain HTTP on 127.0.0.1. `HARBOR_ALLOWED_HOSTS` must name the `*.ts.net` host so the Host and Origin checks accept it. Tests in `tests/test_reach.py`.
- **What Serve sends** (read 2026-12-30 in Tailscale's `ipn/ipnlocal/serve.go`, not yet seen on a real tailnet): the browser's `Host` unchanged, and `X-Forwarded-Host`, `-Proto` (`https`) and `-For`, each overwriting what the client sent. So `HARBOR_TRUST_PROXY` should fit as it is, the Origin check included. The identity headers are removed from the client's request before Serve adds its own.
- **Funnel can be told apart:** Serve marks a Funnel request with `Tailscale-Funnel-Request: ?1`, strips a forged one, and sends no login with it. The provider should never sign such a request in. The advice in decision 3 stays.
- Audited: the first request after harbor starts from each linked login (`signed in (tailscale)`), and changes to links.
- The Games server stays on 127.0.0.1 only. Playing over Tailscale is the separate "Games remote play" item.

## Phases

1. **The provider interface** (built). `HarborSignIn(providers=)` takes providers after `local` (`LocalSignIn`, today's code). Nothing changes for users. `ProviderTests` in `tests/test_accounts.py`.
2. **Tailscale sign-in.** A migration links users to a Tailscale login. The Admin page's Users tab gets a "Tailscale login" field (`users.manage`, audited). The provider, the `check_reach` rules, README instructions for `tailscale serve`, and tests with forged headers from a non-loopback address and from a disabled account.
3. **(Optional) local accounts as a module.** Users, roles, passwords and tokens move behind the interface so they could be swapped out. Only if a later provider needs it.

## Decisions (settled 2026-12-03)

1. **An admin links each Tailscale login to an account**, on the Admin page. An unlinked login is refused with "ask an admin to link alice@example.com"; no accounts appear by themselves. Not chosen: creating an account on first visit.
2. **Passwords still work alongside Tailscale.** Nothing changes on this computer or in the Chrome extension, and a linked user can still sign in with a password. Not chosen: Tailscale only for remote requests.
3. **Never Funnel.** Funnel traffic carries no identity headers, and Tailscale's docs don't say whether Serve strips forged ones on Funnel. Harbor can't tell Funnel from Serve, so the README says plainly not to put harbor on Funnel with Tailscale sign-in. Not chosen: testing Funnel on a real tailnet first.
