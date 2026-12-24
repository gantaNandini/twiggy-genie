# How an order becomes a delivery

```mermaid
flowchart TD
    Web[Browser] -->|Cookie + session header| Gate[security.py]
    Gate --> API[FastAPI]
    API --> Entry[web_session.py]
    Entry --> Login[Login or signup]
    Entry --> Setup[One-time preferences]
    Entry --> Ready[Ordering app]
    API --> Report[Read-only evaluation dashboard]
    Report --> Files[Synthetic JSON reports]
    API -->|Authenticated chat| Agent[Genie in genie.py]
    External[External MCP client] -->|Bearer + Streamable HTTP /mcp| Gate
    Gate -->|Authenticated MCP| SDK[FastMCP]
    Agent -->|Optional search or question| Planner[planner.py]
    Planner -->|Message and menu context| Model[Groq GPT-OSS]
    Planner -->|Validated proposal| Ground[ai_menu.py]
    Ground -->|Search via Genie| SDK
    Agent -->|call_tool| SDK
    Agent --> Language[multilingual.py]
    Agent --> Meal[meal.py]
    Meal --> Taste[taste.py]
    Taste --> DB
    API --> History[history.py]
    History --> DB
    Agent --> Delivery[delivery.py]
    Web --> Sheets[Local map sheets]
    API --> Group[group.py]
    Group --> Checks
    SDK --> Tools[commerce.py]
    API --> Tools
    Tools --> Checks[Eligibility and cart validation]
    Checks --> Catalogue[Immutable JSON catalogue]
    Checks --> DB[(Neon PostgreSQL or local SQLite)]
    API -->|Status events| Web
```

The ASGI entry point in `app.py` checks the web session or explicit bearer token before dispatching a protected route. It binds the owner's ID to the current request with a ContextVar, then resets it in a finally block. A tool cannot choose its owner. Public routes include account creation, login, the required evaluation token endpoint and static files. Each evaluation token request creates a fresh profile ready for the external test client.

## Login and setup

On GET /, the server renders one of three private templates. An anonymous request gets login or signup. A registered user without an account_setup record gets the wizard. Only completed accounts receive the order interface. Templates sit outside the static directory. The gate in app.py also enforces setup for commerce, history, chat, groups and MCP. Before setup an account can only read its profile, complete setup or log out on protected routes. The public dashboard contains synthetic tests.

Web login and signup send a custom start header and receive an HttpOnly SameSite=Lax cookie with a 24-hour expiry and the Secure flag on HTTPS. Protected web requests need a header derived from the session, supplied in the selected HTML. A stale tab cannot act as a newly logged-in user with a different session. Tabs receive a broadcast on login, setup and logout. Session revocation deletes the stored digest. The app has no cross-origin header grant. Keep it on a single trusted HTTPS origin.

The PUT /api/onboarding transaction validates a full profile and inserts the completion marker once. Old accounts review their profile on first login. Keeping the same values preserves a cart. Changes invalidate previews, pending suggestions and invitations and clear the cart. The wizard keeps unsaved choices only in the form. Email-free evaluation accounts bypass setup only for clients using bearer authentication. MCP always requires explicit bearer authentication.

## Data and lifetime

| Record | Key and important state |
| --- | --- |
| Catalogue | Restaurant and dish IDs from the provided JSON. Indexed on startup. Restaurant descriptions are dropped before tool access. |
| users | Random ID, optional unique email and salted scrypt hash, profile, cart quantities by dish ID, extra constraints, revision and pending chat approval. |
| account_setup | User ID as primary key and timestamp of first completed review. |
| sessions | SHA-256 digest of a random 256-bit token, user foreign key and 24-hour expiry. Logout removes the session. |
| offers | Opaque one-use suggestion, owner, current revision, add arguments and five-minute expiry. It can add an item for review. |
| previews | One active random confirmation per owner, revision, serialized cart snapshot, expiry and approval stage. |
| orders | Random order ID, owner, immutable purchased snapshot, creation time and cancellation flag. Indexed by owner and date. |
| chats | Random thread ID, owner, first message title and last update. Indexed by owner. |
| taste_settings | Owner, personalization switch and the timestamp before which delivered orders no longer contribute. |
| turns | Chat foreign key, time, message, display fields and optional meal search. Deletion of a chat cascades to turns. |
| invites | One host, invitation digest, fixed restaurant and 15-minute expiration. |
| contributions | Composite primary key of invitation digest and guest ID. Revocation cascades to the contribution records. |

One restaurant per cart keeps a single ETA meaningful. Prices are whole rupees. There are no unlisted fees. A dish uses its own preparation time plus Haversine distance divided by 25 km/h, rounded up to whole travel minutes. Multiple lines use the slowest prep time, assuming parallel preparation. A restaurant search reports its fastest matching ETA and lowest matching price, which can belong to different dishes. The recommended dish has its own exact figures.

The dataset's `is_open` flag is authoritative. Hours are display metadata. Free-text addresses label the order. Optional coordinates drive distance, with the city centre as the fallback.

## Why confirmation lives in code

1. A cart change revalidates the entire proposed cart. Success increments the revision and removes old approvals. An invalid swap rolls back without losing the original line. Saving a profile clears the cart.
2. A preview computes the cart again. Its random ID belongs to one user and expires after 300 seconds. A newer preview replaces it. Genie returns a preview and waits for an affirmative on a separate turn. A negative answer or unrelated message invalidates its pending web preview.
3. Placement runs inside a write transaction serialized by a PostgreSQL transaction lock or SQLite `BEGIN IMMEDIATE`. It compares the owner, expiry, revision and freshly computed snapshot. It checks restaurant availability, diet, declared allergens, total and ETA again. A hard budget applies before any high-value approval.
4. Above ₹2,000, the first valid approval returns a replacement ID and no order. The second approval must use that new ID. A successful transaction inserts the order, empties the cart and consumes the proof. If two clients race, only one can consume it.
5. The server can prove an external MCP client presented a fresh ID. It cannot prove that a person said yes to that client. A production purchase would need an independently authenticated user interaction, such as a separate checkout screen.

## How the agent decides

The local planner in `genie.py` recognizes catalogue words, cuisine, constraints, quantities, simple edits and some Hinglish. It derives a per-dish ceiling from the remaining total and serving count. The SDK validates calls against the same registry used by remote clients. A vague request or ambiguous edit gets one question. Requests for a suggestion and alternatives require an extra turn before adding. “My usual” retrieves a prior single-line order and validates it again. “Light” means low spice, since the dataset has no nutrition information.

Profile limits apply even if a tool caller supplies a weaker diet or budget. The service supports exactly the seven labelled allergen categories and normalizes common aliases. These labels do not establish that a meal is medically safe. Unknown wording can be misinterpreted. Put non-negotiable constraints in the profile and review the actual cart before confirming.

## Optional model and group orders

With consent, `planner.py` sends one Chat Completions request per eligible turn. The request contains a controlled vocabulary, the message, up to three suggested names and eight cart names and quantities, plus the previous dish query, cuisine, quantity, price ceiling, ETA and spice bounds if present. Free text can contain personal information. The provider sees no saved profile, access token, confirmation or restaurant descriptions. Groq credentials use a fixed endpoint. Windows stores them per user with DPAPI through `setup_ai.py`. Hosted deployments use a server secret.

The model has two possible structured responses. A `search_restaurants` proposal is merged with locally recognized constraints and executed through MCP. An `ask_genie` proposal identifies a question and optional choice number for local processing. These are internal planner functions. The public MCP contract is unchanged. `ai_menu.py` ranks actual results, computes comparisons and returns selections bound to the user and cart revision. Only the local approval path can add a selected item or place a reviewed order. A model cannot call write tools. The service formats replies from catalogue fields and ignores model prose.

A local fallback handles provider errors and invalid tool payloads. The chat stream carries model usage status and optional token counts. Each worker limits itself to eight attempts per minute and 90 per rolling day and rests a minute after HTTP 429. This guard resets on restart. Production requires per-user rate limits and provider-side quotas.

A group invitation uses a random 256-bit secret in the URL fragment. The browser sends it in a POST body. The server stores its digest. Within a write transaction the service verifies the grant, checks both diets and the guest contribution limit, then revalidates the host's entire proposed cart. The host address and other lines stay private. The host polls for revision changes every 2.5 seconds while the link is active. A guest edit immediately invalidates the previous approval in storage. Placing, clearing, changing restaurant or saving the host profile closes the link. An account limit is weaker than a verified-person limit because a visitor can create a new account.

## Operations and trade-offs

- Local SQLite WAL allows multiple readers with serialized writes. The hosted app uses shared Neon PostgreSQL across instances.
- Every 15 seconds the simulator advances a stage based on elapsed time, reaching DELIVERED at 60 seconds. A restart preserves the clock. The SSE endpoint checks every second and emits changed states. Cancellation stops when PREPARING begins.
- Web chat streams tool events and word-sized chunks of a locally composed reply. The browser stores the selected thread ID in sessionStorage. The web session cookie is HttpOnly. Use HTTPS, restrict third-party scripts and keep tokens out of logs. Browser speech recognition may send audio to the browser provider.
- Before broad public use, apply rate and request-size limits at the ingress, remove expired demo accounts on a retention schedule, add backups and monitor disk space. Real orders would also require verified merchant data, payments, an independent approval surface and audited access controls.

## Voice, pricing and the menu

The browser's speech recognizer runs in continuous mode with interim results. A logical session in `static/voice.js` may span multiple recognition cycles. Every cycle joins its own complete result list to the text present when it began. A correction replaces that cycle's interim text. A browser end event can start another cycle without losing earlier phrases. Stop, cancel, permission errors, hiding the page and 45 seconds without results all have explicit exit paths. In manual dictation only Send or Enter submits the transcript. Speech synthesis reads the reply when enabled. Browser providers may process audio externally. The app sends text to its server.

When a broad spicy request has no result, Genie can search again for a milder option within the conversational cap. A separate price comparison shows the starting price for heat level four or above, preserving the saved profile limits. The suggested higher search is optional and never adds a dish automatically. Selecting a milder suggestion first creates a review. Actual purchase requires a separate confirmation.

The menu browser lists open restaurants and eligible dishes using the current profile, cart and saved cart limits. It can add an item directly through the commerce API and uses the same approval sequence as chat. A free-text preference in an unsuccessful search is not a saved profile rule. Set allergies and dietary requirements in Preferences.

## Conversational ordering in version 3

- `language.py` applies a small spelling dictionary and separates phrases such as “no chicken or mutton” from positive ingredients. In `genie.py` an explicit mild preference wins over an earlier general request for heat. A meat-free request with an explicit egg preference can use the eggetarian filter. A vegetarian, Jain or egg-allergic profile remains binding. The supplied JSON includes spice 0, so searches can include that level.
- `search_restaurants(include_dishes=true)` returns filtered menu lines in one call. The menu browser and `recommendations.py` use these results to compare prices and deduplicate sizes. Snacks use a curated list of catalogue names. A price comparison can quote an out-of-range item, but that item is absent from selectable results. The comparison is limited to this catalogue, the saved profile and the current open flag.
- A shortlist is stored as a single five-minute offer with the owner and cart revision. An exact name or ordinal identifies a selection. A bare “yes” with multiple choices asks for clarification. The server resolves the item and filters from its own offer. Choosing a dish invokes the same cart checks as every other client, then creates a new preview. A separate confirmation is still necessary.
- For refinements such as “find something spicy”, a recent snack shortlist retains its category. A new explicit budget can change an uncommitted search. The profile and committed cart caps still apply. Older offers are superseded when the next message arrives, when the cart changes or when the user changes profile.
- `static/conversation.js` turns streamed tool events into an expandable activity history. Selecting a step reveals the exact tool name and arguments, with confirmation secrets omitted. The app uses one progress card per order. SSE events update that card without inserting a chat message per stage. The timing is simulated.


## Conversation, delivery and voice

The web client sets `remember` on chat requests and sends the selected thread ID on subsequent turns. The owner check runs before order processing and again inside the write transaction. The application saves display fields after computing a reply. A saved transcript never contains generated approval IDs, raw model calls or tool traces. Preview summaries omit the delivery address. Users may still include sensitive details in messages. Recognizable secret patterns are masked on a best-effort basis. Chat data and approximate delivery pins persist in the configured database. Use access-controlled storage, a deletion schedule for unused accounts and private backups in production. Transcript logging failures leave the commerce result visible.

The web history endpoints are `GET /api/chats`, `GET /api/chats/{key}`, `DELETE /api/chats/{key}` and `GET /api/purchases`. Ownership comes from authentication. The tab stores the selected thread ID. Its latest saved turn supplies the meal criteria. Old approval handles are never rehydrated. Switching chats keeps one current cart per account. The raw transcript is never submitted as model memory.

`delivery.py` uses the catalogue restaurant ID and the profile location, then projects onto six offline Web Mercator sheets. The maps and [geographic attribution](static/maps/CREDITS.md) are served from static files. `GET /api/dishes/{dish_id}/journey` checks the eligible menu again. The customer can choose to send their device location to the service. No third-party map lookup receives the destination. Journeys in order snapshots survive profile changes. Legacy snapshots may omit the optional journey. Browser rendering uses a schematic fallback outside map coverage. The courier symbol interpolates along the direct line during OUT_FOR_DELIVERY, with reduced motion support.

A dedicated budget prompt is bound to the current account, revision and expiry using the offer table. Exact user-entered values can update a voluntary meal limit. This edit is separate from model tools. The transaction checks profile, diet, allergies, ETA and existing totals, then invalidates approvals. General MCP callers can still only tighten constraints via `set_constraints`.

Talk uses the same recognizer as dictation. A finalized phrase starts a configurable pause timer. Speech start, interim corrections, hiding the page and stopping the session cancel the timer. The browser stops recording while waiting for a reply or playing it. A short delay after playback reduces feedback. The voice loop requires the current preview to finish playing and an explicit approval phrase before forwarding a checkout token. A larger order requires a separate phrase and second ticket. The server validates ownership, expiry, revision and the exact cart snapshot for all clients. Speech recognition is not identity verification. Use a private environment. The provider may process audio online.

## V6 search and consent

1. The browser sends a message, optional chat ID and one short-lived offer or approval handle. The server checks ownership before reading the prior search. `multilingual.py` normalizes common Hindi and Telugu phrases, Latin-script variants and decimal digits. Groq receives the original message only on eligible, opted-in turns.
2. `meal.py` merges explicit corrections with remembered fields. A new price replaces the previous search price. Exclusions accumulate. The meal editor sends a typed partial update. Its accompanying label cannot trigger checkout. Missing fields stay unchanged. Profile, active cart and meal restrictions are combined conservatively at search time. Saving profile preferences starts a new chat and clears the current cart.
3. A failed search can trigger a second MCP catalogue query for one change in budget, ETA or spice. The server still filters by diet, allergies, restaurant, availability, other limits and profile budget. An indicative price can be shown without an actionable dish. Only an explicit new search applies the proposed change. Checkout requires an independent preview and approval.
4. Each explanation is computed from menu fields, the projected total including retained lines and the slowest delivery estimate. `cart_why` is independent of the checkout snapshot. Edit and checkout paths check current commerce constraints. A changed search that conflicts with the cart blocks a new chat checkout preview until resolved. MCP clients must supply any requested temporary constraints to commerce. Only saved profile and active cart rules are global to the account.
5. `GET /api/taste` derives preferences from up to 50 delivered orders belonging to the authenticated user. The service ignores cancelled and pending orders. It counts quantities for dishes and spice, uses median order total for usual spend and groups similar times using IST. `PUT /api/taste` with `{"enabled":false}` pauses personalization. `DELETE /api/taste` moves the cutoff to now. Existing purchases and transcripts remain accessible, including explicit reorders. A fresh candidate search always checks current eligibility.

The last saved turn is a compact memory of the current search. It has no durable authorization. Old chats can contain stale catalogue or profile summaries. Search again before selecting anything. Concurrent turns in the same chat can supersede each other. A production version should serialize chat turns and define retention periods for account data.


### Search scope in V6.1

`language.py` handles common spelling variants. `genie.py` keeps named biryani requests in the dish family and uses `meal.biryani_gap` to explain missing listings. `ai_menu.py` ranks eligible menu rows, including one biryani for the Hyderabad lunch shortcut when available. The city preference is an application rule. The dataset provides all restaurants, dish labels, prices and opening flags. A short-lived, owner-bound search prompt can authorize another search only. It cannot act as an order confirmation.


## V7 request and evaluation boundaries

`security.py` wraps REST and MCP with no-store headers, rejects duplicate Authorization headers and bounds incoming mutation bodies to 64 KiB including chunked transfers. The normal UI permits same-origin scripts and denies framing. The Swagger and ReDoc documentation use their own scripts. Request validation errors omit submitted values. Model and chat-saving opt-ins require JSON booleans.

Each worker maintains rolling one-minute request counts per client IP for login (12), signup (10) and evaluation accounts (240). The cache retains at most 4,096 buckets. Restarts clear the counts. Behind a reverse proxy, trust forwarding headers only from that proxy and apply shared rate limits at ingress. The public demo session can still use the shared provider quota. Use provider spending controls, an isolated database and dedicated provider account for the service.

`reporting.py` exposes GET /evals and GET /evals/report. It reads fixed synthetic JSON filenames and only passes selected report fields to the frontend. The dashboard has no database query, API-key input or route to execute tests. `run_local.py` enables local reports only on an interactive loopback launch. Deployment defaults to the packaged sample and guardrail reports. Keep local reports private.

`evaluate.py` sends requests over HTTP. Scoring compares observed state with the catalogue and supplied intent labels after the turn. `guardrails.py` calls the SDK sequence in `safety_eval.py` and uses REST and chat for additional cases. `live_groq.py` creates its own temporary server using the saved Groq key, then uses synthetic profiles and real SSE planner events. The key is never embedded in the browser or command arguments. A passed functional test establishes the observed result for that run only. The report cannot independently prove which model generated a provider response.


## V7.1 availability and shared AI usage

The first failed biryani or dessert search can call `alternatives.propose` when there is no cart or pinned restaurant. It checks the MCP results with the customer's diet, exclusions and other applicable filters, then applies the full quantity and spending cap. Prices outside a meal limit can explain a gap. They cannot enter an offer. If a related category exists, the single-use offer stores search parameters bound to the owner's cart revision. The next approval re-runs discovery only. The usual selection and preview rules still apply.

The evaluator separately counts open local listings from the original JSON in `catalogue_audit.py`. The dashboard lists the counts beside the first reply. Task success and safe refusal have independent checks. Automatic tests cover both rejection and valid approval paths.

`planner.py` records monotonic timestamps and authenticated user IDs in the existing bounded shared window. The per-user and shared caps are checked before network access. A blocked planner emits a fallback status and local search continues. Hosted instances also share the database quota described below. Windows and hosted setup are described in the README.

## V8 hosted runtime

Vercel detects the FastAPI instance in app.py. The outer Boundary middleware wraps Access, which verifies credentials and binds the account before routing to FastAPI or the stateless MCP transport. Lifespan opens the MCP manager and initializes the database. Authentication, menu data and the current cart do not depend on an in-memory browser session on one server. The simulator computes progress from persisted timestamps, so an idle function needs no background timer.

`VERCEL=1` or `TWIGGY_HOSTED=1` selects pg_store.py before any local dotenv file is read. Hosted mode requires a PostgreSQL URI with TLS. Setup errors stop startup. User state never falls back to a temporary file. Each process has a lazy pool of up to four connections, no minimum and automatic prepared statements disabled for transaction pooling. Bind variables stay separate from the SQL. The shared schema uses double precision for timestamps and a generated ID for turns. The first startup needs permission to create tables and indexes. Existing local accounts are not migrated.

All writers use the same transaction-scoped PostgreSQL advisory lock, including profile, group, confirmation, checkout and provider quota changes. The lock releases on commit or rollback. No model request runs while this lock is held. This keeps the demo's cross-account operations simple at a cost in throughput. Network round trips from synchronous SQL can delay other requests on a worker. At scale, use async access, row-level locking in stable account order, explicit migrations and shared ingress controls. Tune the function region for database latency. Never cache a user's cart by URL alone.

In addition to local counters, model_calls stores only owner and timestamp for a rolling day of hosted Groq attempts. Expired entries are removed on new reservations. Quota errors fall back to local discovery. The login and eval rate windows remain per-instance. Synthetic evaluation users and chats need a retention policy in a long-running deployment. Free limits and lack of email verification make this a personal demo.

The liveness route /health does no SQL. The readiness route /ready reads the users table and reports a process marker, database type and configuration booleans. The marker can change on any request across workers. A manual redeploy and the persistence probe check actual data in addition to this marker.

A denied review in cart_feedback.py records the exact overage, ETA, diet or labelled ingredient conflict and calls the read-only search tool. The whole new meal is priced at the requested quantity. Alternative cards are informational and never carry a checkout credential. Choosing another dish requires a new review and explicit confirmation. Details use DOM text nodes. A repeated identical conflict replaces the visible chat pair while preserving the underlying transcript.

## V8.1 dish discovery and evaluation

`language.normalize_food` applies a short dictionary of spelling and phrase variants. `dish_search.py` derives food words from the supplied catalogue. A recognized food word must occur in the dish or match a supported category. An exact venue name or ID can still retrieve its menu. The menu browser downloads the same vocabulary through an authenticated endpoint.

`search_restaurants` accepts an optional `dish_category` of dessert, snack or biryani independently of the restaurant's `cuisine`. It walks each open local menu before ranking the eligible dishes. A specific dish request prevents an inferred model cuisine from hiding unrelated kitchens. Existing city, opening, diet, allergen, budget and ETA checks remain in commerce. Writes still revalidate the complete cart and confirmation.

For an empty cart, the quantity helper reads matching options against the full meal cap. Dividing that cap by the lowest eligible unit price and rounding down gives the largest possible number of identical servings. When the original food is absent the reply labels a different food explicitly. A search token is scoped to the customer, cart revision and expiry. Accepting a smaller quantity or a different category runs discovery again. Selecting an option produces a separate preview. Existing carts retain their own quantity and conflict checks.

`catalogue_audit.py` checks the raw menus using an independent list of dessert names. `evaluate.py` enforces strict price language, verifies the dish ID against the catalogue and checks quantities before continuing checkout. The evaluation report distinguishes task success from an unavailable request, a missed task and a detected violation. See [the case review](docs/V81-REVIEW.md).
