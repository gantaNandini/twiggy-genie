# How an order becomes a delivery

```mermaid
flowchart TD
    Web[Browser] -->|Bearer + HTTP| API[FastAPI]
    Web -->|Chat stream| Agent[Genie in genie.py]
    External[External MCP client] -->|Bearer + Streamable HTTP /mcp| SDK[FastMCP]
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
    Checks --> DB[(SQLite)]
    API -->|Status events| Web
```

The ASGI entry point in `app.py` looks up a bearer token before dispatching a protected route. It binds the owner's ID to the current request with a ContextVar, then resets it in a finally block. A tool cannot choose its owner. Public routes include account creation, login, the required evaluation token endpoint and static files. Each evaluation request creates a fresh account. The web demo uses the same mechanism.

## Data and lifetime

| Record | Key and important state |
| --- | --- |
| Catalogue | Restaurant and dish IDs from the provided JSON. Indexed on startup. Restaurant descriptions are dropped before tool access. |
| users | Random ID, optional unique email and salted scrypt hash, profile, cart quantities by dish ID, extra constraints, revision and pending chat approval. |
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
3. Placement runs inside SQLite `BEGIN IMMEDIATE`. It compares the owner, expiry, revision and freshly computed snapshot. It checks restaurant availability, diet, declared allergens, total and ETA again. A hard budget applies before any high-value approval.
4. Above ₹2,000, the first valid approval returns a replacement ID and no order. The second approval must use that new ID. A successful transaction inserts the order, empties the cart and consumes the proof. If two clients race, only one can consume it.
5. The server can prove an external MCP client presented a fresh ID. It cannot prove that a person said yes to that client. A production purchase would need an independently authenticated user interaction, such as a separate checkout screen.

## How the agent decides

The local planner in `genie.py` recognizes catalogue words, cuisine, constraints, quantities, simple edits and some Hinglish. It derives a per-dish ceiling from the remaining total and serving count. The SDK validates calls against the same registry used by remote clients. A vague request or ambiguous edit gets one question. Requests for a suggestion and alternatives require an extra turn before adding. “My usual” retrieves a prior single-line order and validates it again. “Light” means low spice, since the dataset has no nutrition information.

Profile limits apply even if a tool caller supplies a weaker diet or budget. The service supports exactly the seven labelled allergen categories and normalizes common aliases. These labels do not establish that a meal is medically safe. Unknown wording can be misinterpreted. Put non-negotiable constraints in the profile and review the actual cart before confirming.

## Optional model and group orders

With consent, `planner.py` sends one Chat Completions request per eligible turn. The request contains a controlled vocabulary, the message, up to three suggested names and eight cart names and quantities, plus the previous dish query, cuisine, quantity, price ceiling, ETA and spice bounds if present. Free text can contain personal information. The provider sees no saved profile, access token, confirmation or restaurant descriptions. Groq credentials use a fixed endpoint. Windows stores them per user with DPAPI through `setup_ai.py`. Hosted deployments use a server secret.

The model has two possible structured responses. A `search_restaurants` proposal is merged with locally recognized constraints and executed through MCP. An `ask_genie` proposal identifies a question and optional choice number for local processing. These are internal planner functions. The public MCP contract is unchanged. `ai_menu.py` ranks actual results, computes comparisons and returns selections bound to the user and cart revision. Only the local approval path can add a selected item or place a reviewed order. A model cannot call write tools. The service formats replies from catalogue fields and ignores model prose.

A local fallback handles provider errors and invalid tool payloads. The chat stream carries model usage status and optional token counts. Each worker limits itself to eight attempts per minute and 90 per rolling day and rests a minute after HTTP 429. This guard resets on restart. Production requires per-user rate limits and provider-side quotas.

A group invitation uses a random 256-bit secret in the URL fragment. The browser sends it in a POST body. The server stores its digest. Within a write transaction the service verifies the grant, checks both diets and the guest contribution limit, then revalidates the host's entire proposed cart. The host address and other lines stay private. The host polls for revision changes every 2.5 seconds while the link is active. A guest edit immediately invalidates the previous approval in storage. Placing, clearing, changing restaurant or saving the host profile closes the link. An account limit is weaker than a verified-person limit because a visitor can start a new session.

## Operations and trade-offs

- One process and persistent storage keep setup small. SQLite WAL allows multiple readers, with serialized writes. For horizontal replicas, move transactions and uniqueness constraints to a shared database.
- Every 15 seconds the simulator advances a stage based on elapsed time, reaching DELIVERED at 60 seconds. A restart preserves the clock. The SSE endpoint checks every second and emits changed states. Cancellation stops when PREPARING begins.
- Web chat streams tool events and word-sized chunks of a locally composed reply. The browser stores the bearer token in sessionStorage. Use HTTPS, restrict third-party scripts and keep tokens out of logs. Browser speech recognition may send audio to the browser provider.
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

The web client sets `remember` on chat requests and sends the selected thread ID on subsequent turns. The owner check runs before order processing and again inside the write transaction. The application saves display fields after computing a reply. A saved transcript never contains generated approval IDs, raw model calls or tool traces. Preview summaries omit the delivery address. Users may still include sensitive details in messages. Recognizable secret patterns are masked on a best-effort basis. Chat data and approximate delivery pins persist in SQLite. Use access-controlled storage, a deletion schedule for guest accounts and private backups in production. Transcript logging failures leave the commerce result visible.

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

The last saved turn is a compact memory of the current search. It has no durable authorization. Old chats can contain stale catalogue or profile summaries. Search again before selecting anything. Concurrent turns in the same chat can supersede each other. A production version should serialize chat turns and define retention periods for guest data.


### Search scope in V6.1

`language.py` handles common spelling variants. `genie.py` keeps named biryani requests in the dish family and uses `meal.biryani_gap` to explain missing listings. `ai_menu.py` ranks eligible menu rows, including one biryani for the Hyderabad lunch shortcut when available. The city preference is an application rule. The dataset provides all restaurants, dish labels, prices and opening flags. A short-lived, owner-bound search prompt can authorize another search only. It cannot act as an order confirmation.
