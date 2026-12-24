# Twiggy Genie

Food ordering demo for the Twiggy Genie v1 dataset. A web chat and remote MCP clients use the same eleven typed tools for 120 restaurants and 3,000 dishes in six cities. The service simulates purchases and deliveries. No payment or model key is required.

## V8.1 · Menu search and alternatives

Search uses the supplied 3,000 dish rows and considers every open kitchen in the delivery city. Try “panir briyani”, “golgappa” or “ras malai”. Ask for several portions with a small budget to see a smaller feasible quantity, when available. Accepting a revised search leaves the cart unchanged.

The REST and MCP search input `dish_category` accepts `dessert`, `biryani` or `snack`. The optional `cuisine` field continues to filter restaurants. The category vocabulary is curated for the supplied dataset. Read the [five-case evaluation review](docs/V81-REVIEW.md) for the original constraints, menu counts and new tests.

## Vercel and PostgreSQL

[Deployment and live checks](DEPLOY-VERCEL.md) · [Architecture](ARCHITECTURE.md) · [Practice guide](WALKTHROUGH.md)

V8.1 runs in one FastAPI app. Vercel Hobby serves the website, commerce API, streamed chat, tracking and Streamable HTTP MCP. Neon Free stores the hosted accounts, sessions, chats, carts, approvals and orders. Local Windows runs use SQLite. The hosted database is separate. No payment or real delivery is involved.

A blocked review now names the conflicting items or shows the amount over budget and the estimated delivery gap. **Compare alternatives** lists prices for replacement meals with the current dietary, allergen, price, spice, rating and time filters. It broadens the dish category. The cart stays intact until the customer changes it. Repeated identical reviews collapse in the live chat. The private transcript still records both requests.

[Desktop cart review](docs/Cart-review.png) · [Phone cart review](docs/Cart-review-phone.png)

## Your first order

![Twiggy Genie login screen](docs/Login.png)

1. On Windows extract the whole ZIP into a new folder. Open **Twiggy-v8.1** and double-click **CHECK-WINDOWS.cmd**. Then run **START-WINDOWS.cmd**. For old registered accounts, read the [upgrade instructions](START-HERE.txt) before launching.
2. Click **Create account**. Use a unique test address such as `my-demo-72@example.org` and a new password of at least eight characters. No email is sent. Use fictional details and a test password. This demo has no email verification or password recovery.
3. Select a delivery city, enter a landmark, choose your diet and explicitly choose allergens or **None of these**. Check the whole-cart budget. [Phone preview of the final review](docs/Onboarding.png).
4. Select **Start ordering**. Open the account icon and sign out. Log in again and verify that the order screen opens with the same preferences. To change them later, select the city or **Preferences**. Changes clear the active cart and invalidate approvals.

Only the final step saves the setup form. Refreshing midway starts it again. Old registered accounts using a copied database review their details once. Temporary guest sessions from previous versions cannot be converted. Maps and voice controls load after setup. The delivery estimate uses the city centre until a location pin is saved in Preferences.

## V7.1 · When a menu cannot fulfil a request

Set Delhi and a non-vegetarian diet, then ask “Chicken biryani for two”. Genie searches open menus and asks whether to broaden the search. **Show alternatives** or “yes” runs another read-only search. Selecting one dish is a separate action that opens a cart preview. A fresh checkout approval is still required. [See the alternatives](docs/Alternatives-V71.png).

In Pune try “order 10 paneer biryanis for the office” with a ₹400 cap. Genie explains the ₹40 per-person limit and the cheapest compatible total. Reply “4” to change the number of servings for that search. The budget remains ₹400. In Mumbai, set a tree nut exclusion and request a dessert under ₹150. If no dessert is listed, Genie asks before showing a different category. It never automatically changes city, quantity or budget.

## Evaluation dashboard

![Twiggy Genie dashboard with the failed Pune request selected](docs/Evaluations.png)

Open **Evaluation dashboard** below the cart preferences or add `/evals` to the app address. [Phone preview](docs/Evaluations-mobile.png) · [Architecture](ARCHITECTURE.md) · [Practice walkthrough](WALKTHROUGH.md).

1. **Sample tasks** shows the results for all 40 supplied requests. Click a coloured segment, filter by city or search the tool names. Select **Missed** to review the five unsuccessful requests. The detail view shows the first reply and the full sequence of tools, including any confirmation turn.
2. **Guardrails** shows [30 project checks](guardrails.json). There are 15 MCP checks, seven REST checks and eight conversation checks. The organizers’ 15 hidden tasks are unavailable.
3. **Live Groq** shows your own provider run when launched through `START-WINDOWS.cmd`. Run **VERIFY-GROQ.cmd** separately, then click **Refresh**. A saved Windows key from V6.1 works. With no key, use **SETUP-AI.cmd** first. The live test consumes up to five API calls in addition to the setup check. Quotas and charges depend on your own provider plan.

**Bundled run** is a measured Linux run included with V8.1. **Local run** reads the newer report from your own launcher. Refresh reads saved results. Export JSON downloads the selected suite, including rows hidden by the filters. The dashboard offers no remote test execution. Do not enable `TWIGGY_LOCAL_REPORTS` on a public service.

### What live verification means

`python run_local.py --verify-groq` starts a temporary loopback server and an isolated database. The script requests Hyderabad biryani, checks a follow-up about the quickest choice and searches for a mild peanut-free dosa in Hindi, Telugu and Hinglish. It consumes the streamed planner and tool events, checks returned items against the catalogue and verifies the cart and order history stay empty. A successful search needs both a model tool decision and a matching answer. A local fallback, missing key, wrong tool, failed assertion or skipped check cannot count as a pass. If the model returns only one suitable biryani, the comparison is skipped and the run is incomplete.

A provider outage, rejected key or quota error stops further calls. Review the reason on the individual case. Provider token counts are displayed when returned. Billing is unknown. The packaged project contains no live Groq result. Unit tests simulate the provider and do not write a live result. `VERIFY-LIVE.cmd` separately checks a deployment you own with model calls off.

## Start V8.1 with Groq AI

**Private file option on Windows.** Double-click `EDIT-ENV.cmd`. Put your private key after `GROQ_API_KEY=` in the local `.env` file. Save, close and restart `START-WINDOWS.cmd`. The file lives beside `app.py` and is ignored by Git. It contains plaintext. Keep it out of zip files and screen recordings. Only commit the blank `.env.example`. Environment variables take priority over the local file. The Windows launcher then falls back to the saved encrypted key.

**Shared deployment.** Configure the host's private `GROQ_API_KEY` secret. Enter it only in Vercel's private Production environment and redeploy. Only the server calls Groq. Each signed-in customer can opt in via the Groq AI switch and consumes the service's quota. A badge shows whether the planner used Groq, ran locally or fell back. Order and safety decisions remain local. The included project has no hosted endpoint or private key.

If SETUP-AI.cmd verified your V4 through V7.1 key on this Windows account, use **START-WINDOWS.cmd**. The launcher reads the same private credential. Leave AI off to use the local planner. [Upgrade and database instructions](START-HERE.txt).

On Windows with Python 3.10–3.12, stop the previous server and extract the ZIP into a fresh folder. Get a free-plan [Groq API key](https://console.groq.com/keys). Double-click **SETUP-AI.cmd**, enter your key only in its masked prompt and wait for **GROQ VERIFIED**. The browser opens automatically. Turn on **Groq AI** above the composer. For later sessions use **START-WINDOWS.cmd**. [Full Windows guide](START-HERE.txt).

## Run locally

**Windows** — Extract the ZIP, double-click **CHECK-WINDOWS.cmd** for the local test suite, then **START-WINDOWS.cmd** to open the site. The scripts install dependencies in a project virtual environment and never run Git. [Start here](START-HERE.txt) covers first use. [Walkthrough](WALKTHROUGH.md) gives a guided review.

**Manual setup on Linux or macOS** — Use Python 3.10 or 3.12 and run these commands from the project root.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 3000
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`. Open [the app](http://127.0.0.1:3000/) or [the HTTP reference](http://127.0.0.1:3000/docs). The catalogue loads from the included JSON. SQLite initializes automatically. The optional `TWIGGY_DB` environment variable changes the database path. See [.env.example](.env.example) for sample values. The app reads a local `.env` on startup. Host environment variables take precedence.

**Test access.** Create your own test login as described above. Each account has separate chats, carts and orders. There is no shared password. The web client uses an HttpOnly session cookie and a session-specific request header. REST clients can still POST email and password as JSON to `/api/signup` or `/api/login` to obtain a bearer token. Check `GET /api/profile` with that token. If `onboarded` is false, send an authenticated `PUT /api/onboarding` with all five fields, for example

```json
{"city":"Hyderabad","address":"HITEC City","diet":"eggetarian","allergens":["peanut"],"budget":375}
```

Later edits use `PUT /api/profile`. For the competition MCP client, `POST /api/eval/token` creates an isolated, ready-to-use profile. It never starts a website session. The read-only synthetic dashboard at `/evals` remains public.

Try “Something spicy under ₹300 in 30 minutes, no peanuts”. The local dataset yields a ₹272 dosa with an 18-minute ETA. “Make it two” should keep the original line because ₹544 exceeds the request. “Review cart” shows the price and address. “Yes” places a simulated order. For a swap demo, start with an empty cart and a ₹1,500 budget, then try “spicy paneer”, “make it two” and “swap the paneer for something less spicy”.

## Hands-free conversation and Hyderabad searches

![Hands-free biryani search](docs/Talk.png)

Open the city menu and choose Hyderabad. Set your actual diet and allergies. Saving profile settings clears the cart. Tap **Talk**, grant microphone permission and ask “Suggest Hyderabadi biryani under 300”. Once the browser finalizes the phrase, Genie waits 2.5 seconds, sends it and speaks the response. Choose a 1.5 or 4.5 second pause if you prefer. The browser may spend more time finalizing speech. The separate microphone button is for drafting.

Try “Which is quickest?” and then “First one”. Listen for the cart preview. Say “Yes, place my order” to confirm a simulated purchase. Above ₹2,000 wait for a second prompt and say “Yes, confirm again”. A bare yes at spoken checkout asks for the full phrase. You can also use the visible buttons. Say “Stop listening” or click **End voice**. The voice loop listens between replies. Wait until listening resumes before speaking. The page needs microphone access and a browser with speech recognition and synthesis. Use Chrome on localhost or HTTPS. [Phone layout](docs/Talk-phone.png).

All orderable dishes come from the supplied JSON catalogue. The dataset has no meal period field. The lunch shortcut at 11 am to 4 pm IST asks for lunch under ₹350. On a new Hyderabad chat with an empty cart, that shortcut prioritizes one eligible biryani when available. Named biryani requests keep the dish family through alternative searches. The app cannot deliver a dish that has no eligible listing. The dataset contains 100 biryani rows at four open Hyderabad restaurants, including portion variants. The lowest listed price is ₹228 before any personal filters. None of these rows carry a Jain-friendly flag.

## Try the meal editor in two minutes

![Genie explains the budget gap and offers a new search](docs/Alternatives-V6.png)

1. Set Hyderabad, Eggetarian and a ₹500 saved budget for a test account. Leave coordinates blank. Use your real dietary protections when ordering for yourself. Saving profile changes clears the existing cart.
2. Ask “Suggest a mild egg dish under ₹200. No meat, no peanuts.” With the default city centre, the closest price for a matching egg dish is ₹228. The cart stays empty. Check the vegetarian suggestions first. The ₹28 difference is measured from the stated ₹200 boundary. The largest whole-rupee price strictly under ₹200 is ₹199.
3. Tap **Search up to ₹228** to change only the search budget. Open **Why this pick?** to see menu labels, spice, prep plus travel, and total price. **Edit meal** lets you adjust servings, rating, time, spice, budget and diet, add exclusions or broaden the search. These edits refresh suggestions. Review a selection and confirm separately to place a simulated order.
4. Try “Actually make it ₹400 and a little milder”, then “make it two”. Compare the chips above the chat. Ask for “something different” to look beyond the most recent suggestions. Try “mild or spicy under ₹350” in a new chat and answer the one question. Reload to see which preferences survived. Multiple chats share one active cart.
5. After an order reaches Delivered, open **Food memory** under Preferences. See frequent dishes, cuisine, typical spend and usual spice. Try “Suggest from my favourites” with an empty cart in a new chat. Pause suggestions or clear the existing memory while retaining the order records. New deliveries can contribute again.

[Open an explanation](docs/Why-V6.png) · [See the mobile meal editor](docs/Edit-V6.png)

### Language and privacy

Try any one of these in a fresh chat. The same four requests are exercised by the automated tests.

- English — Suggest a mild dosa up to ₹300, no peanuts
- Hindi — मुझे ३०० रुपये के अंदर कम तीखा डोसा चाहिए, मूंगफली नहीं
- Hinglish — Suggest kam teekha dosa 300 ke andar, moongfali nahi
- Telugu — నాకు ౩౦౦ రూపాయల లోపు కారం తక్కువ దోసె కావాలి, పల్లీలు వద్దు

The local parser understands selected words and sentence patterns. Groq can interpret more varied phrasing when enabled. Replies and spoken summaries are in English. Choose English (India), Hindi or Telugu for dictation in Preferences. This browser stores the microphone language locally. Browser and operating system support varies. The configured language applies to both Talk and manual dictation. Review the text and enter essential exclusions in the saved profile. The app only knows seven menu allergen labels. It cannot verify ingredients or kitchen cross-contact.

## What the customer sees

![Review with a delivery estimate and map](docs/Checkout.png)

- **Talk** sends finalized speech after your selected pause and resumes listening after a spoken reply. The optional “send it” shortcut sends a finalized phrase immediately. An idle microphone times out after 45 seconds. Turn off Talk for manual dictation.
- **Chats** shows private conversation history. Your conversations are available on your next login. Deleting a conversation removes its messages, leaving orders intact. Restored conversations display earlier recommendations as history. New requests use the active cart and current preferences. An old transcript cannot authorize checkout.
- **Orders** shows past purchases, amounts, timestamps, progress and eligible cancellations. New simulated orders include a map of the original delivery estimate. Previously placed V4 orders lack that snapshot. The order timeline runs for 60 seconds.
- **Map** shows the restaurant, approximate area, rating, prep time and direct distance. The default destination is the city centre. Pick the city and then use **Use my current location** or enter coordinates in Preferences for a specific point. The application receives the coordinates on save. A typed address is a label. Saving preferences clears the cart.
- **Browse menus** can sort eligible options by rating, proximity, ETA or price. **Change budget** edits only the current cart, preserves allergy exclusions and never overrides the saved profile limit. A cap below the current total leaves the cart unchanged.

[View recommendation cards](docs/Recommendations.png) · [View the simulated delivery](docs/Delivery.png) · [Map credits and data terms](static/maps/CREDITS.md)

The offline maps use [OpenFreeMap](https://openfreemap.org/), [© OpenMapTiles](https://openmaptiles.org/) and [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright). The nearest place label is approximate. The line indicates straight-line distance and simulated progress. Real courier GPS and street navigation are outside this demo.

The four home suggestions are unchanged. Start with “I need an evening sncak”, then “Find something spicy”. Choose **Review** beside a dish or reply “second”. The next screen asks for a separate order confirmation. After placement, one card moves through the delivery stages. Expand **How Genie searched** to inspect the underlying tool activity.

Try an eggetarian profile in Hyderabad with ₹500 available. Ask “Something spicy, actually mild. No chicken or mutton. Something egg-related under ₹200. Do not use peanuts.” The lowest-priced mild egg dish in the supplied open menus is ₹228. Genie offers vegetarian alternatives under ₹200 and keeps the egg dish out of the cart. Try “up to ₹250” to search again. A saved ₹200 maximum still prevents the higher purchase. Under a vegetarian profile the app explains the diet conflict. Allergy exclusions always take priority.

The message box grows as you type. Enter sends, Shift+Enter adds a line. The spelling and voice corrections cover selected phrases. Double-check dietary settings, allergen labels and totals before you confirm.

## Voice and menu controls

Click the mic once in Chrome on localhost or an HTTPS deployment. Grant access and pause between phrases. **Send** submits the full transcript. The red square stops listening for edits. **Cancel** restores the previous draft. A 45-second pause with no speech results stops capture while retaining the draft. Voice input enables spoken replies unless you muted them. If the browser blocks recognition, use Windows + H in the text box. The browser's speech provider may process audio online.

Try “Something spicy, no meat, under one hundred rupees” in Bengaluru. The catalogue has milder food at ₹92. The cheapest spicy match is ₹114. See the quote before trying a higher search. You can also **Browse menus** and search the live catalogue directly. The photos on the starter cards illustrate the categories. Check each actual dish's labels.

## Connect an MCP client

Set the base URL to the server origin. Use HTTPS on a public host.

```sh
BASE=http://127.0.0.1:3000
curl -sS -X POST "$BASE/api/eval/token" \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

For Windows PowerShell, the corresponding test token request is

```powershell
$base = "http://127.0.0.1:3000"
$body = '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$session = Invoke-RestMethod -Method Post -Uri "$base/api/eval/token" -ContentType "application/json" -Body $body
$session.token
```

The response is `{"token":"…"}`. Every request creates a new user. Select **Streamable HTTP** in MCP Inspector or a client supporting custom headers. Set the URL to `http://127.0.0.1:3000/mcp` or your public origin plus `/mcp`. Add `Authorization: Bearer <token>`. Do not commit the token. This server uses bearer authentication, with no OAuth discovery. Tokens expire after 24 hours.

| Tool | Example input or behaviour |
| --- | --- |
| search_restaurants | `{"cuisine":"South Indian","veg":true,"max_price":350,"min_rating":4,"max_eta":30}` |
| get_menu | `{"restaurant_id":"R001"}` returns availability and reasons |
| add_to_cart | `{"dish_id":"D0001","quantity":1}` adds ₹343 |
| edit_cart | `{"dish_id":"D0001","quantity":0}` removes the line |
| set_constraints | `{"max_total":400,"exclude_allergens":["peanuts"]}` tightens limits and reports conflicting lines removed |
| view_cart | `{}` returns items, totals, ETA and constraints |
| preview_order | `{}` issues a five-minute confirmation |
| place_order | After explicit approval, send `{"confirmation_id":"<id>"}`. Above ₹2,000 ask again and pass the second ID in the same field. |
| track_order | `{"order_id":"<id>"}` |
| cancel_order | Same input. Allowed in PLACED and ACCEPTED only. |
| recent_orders | `{}` returns at most ten orders for this user |

MCP Inspector CLI 2.20.0 passed strict discovery of all eleven tools and a local add, preview and place sequence over Streamable HTTP. The MCP SDK client in `smoke_mcp.py` exercises the actual HTTP protocol, including authorization, typed tool discovery, blocked writes, confirmation replay and cancellation. The web agent calls the SDK registry in process. Both routes share the checks in [commerce.py](commerce.py).

## Features and boundaries

- Sign-up, login, session revocation, profile editing and per-user carts and orders. Supported diets are veg, jain, eggetarian and nonveg. A stated budget is a hard cap. When an API caller omits the budget, the high-value check still applies.
- Cuisine, vegetarian, rating, price, spice and ETA filters. Addresses accept optional coordinates. City-centre coordinates are the default. The dataset's seven allergen labels are the available evidence. Cross-contact is unknown.
- Streaming web chat, expandable tool trace, cart editing, one-question clarification, separate approval, recent meals and live order events. The local language planner uses patterns and catalogue vocabulary. Unfamiliar phrasing, complex substitutions and combined requests can fail. The app supports repeating a single-line meal into an empty cart.
- Some Hinglish expressions such as “teekha 300 se kam”, “do dosa” and “haan”, plus a time-based suggestion using Indian time. Voice dictation fills the composer for review. Spoken replies are optional. Speech depends on browser support, permission and a secure context. Microphone and audio hardware were not verified.
- Group orders use a 15-minute link. Start a cart with a ₹1,500 budget and invite a friend from the cart. Open the link in a separate private browser session. Each guest account can add one selection after dietary filtering. The host must review the updated cart. Sign in or complete signup in the same tab to join before the invitation expires. The restaurant delivers to the host. Keep the link private.
- All deliveries are simulated. See [ARCHITECTURE.md](ARCHITECTURE.md) for the diagram, transaction design and limitations.

## Optional model tool calling

The default local mode uses the catalogue and rules. With **Groq AI** enabled, Genie can use `openai/gpt-oss-120b` through Groq. Ask “It’s raining. I’d love something comforting for breakfast, vegetarian and under ₹350. What would you suggest?” Try “Which one would arrive fastest?” or “What allergens are in the first one?” In **Browse menus**, typing filters locally. **Ask Genie** or Enter sends the typed question to chat when AI is enabled.

**Groq AI used** appears when the server receives and validates one tool call. Open the activity details for the configured model and token count when available. Prices, labels and estimates come from the sample catalogue. The server writes the reply from verified fields. A model can interpret intent incorrectly and cannot reliably answer arbitrary questions. Keep essential restrictions in Preferences. Picking a suggestion opens a separate review step. Explicit approvals and cart edits stay in code.

**Privacy and setup.** Groq gets the message, a list of dish names, up to three choice names and up to eight cart names and quantities, and the preceding structured search when present. Search fields include dish words, cuisine, quantity, price, spice bounds and ETA. The request omits saved addresses, login details, raw restaurant descriptions, IDs and confirmation tokens. The message itself can contain personal data. Avoid including it. Never expose a key to the client. On Windows `SETUP-AI.cmd` tests a sample request before saving the key outside the project with Windows DPAPI. `CHECK-AI.cmd` repeats this check. Both consume a provider request. The launcher loads the saved key on subsequent starts. See [START-HERE.txt](START-HERE.txt) to disconnect.

**Manual or hosted setup.** Put `GROQ_API_KEY` in your server environment secrets and restart the server. Locally, direct Uvicorn users can use an ignored `.env` copied from `.env.example`. Optionally override `GROQ_MODEL` with a Groq model supporting function calls. The Groq key only goes to the fixed Groq HTTPS endpoint. A legacy compatible Chat Completions provider can be selected with `TWIGGY_MODEL_BASE`, `TWIGGY_MODEL` and `TWIGGY_MODEL_KEY` when no Groq key is present.

**Limits.** Confirm [current free limits](https://console.groq.com/docs/rate-limits) in your own Groq account. Each authenticated user can attempt four planner calls per minute and 30 per rolling day, within a shared cap of eight per minute and 90 per rolling day. Each process keeps a local window. Vercel also enforces the same caps in PostgreSQL across instances. A new account gets its own per-user counter. The shared cap still applies. Provider token and organization quotas can be lower. Missing credentials, invalid responses, provider errors and timeouts allow local search. A 429 pauses provider attempts for a minute. On a public service rate-limit chat and account creation at the gateway and set provider-side spending limits. Anyone with an evaluation account can use that service's AI quota. Hosting is separate from the Groq free plan.

## Reproduce the checks

`python run_local.py --check` runs all five local stages, including a restart with the same temporary database. It writes `local-results.json` and `local-guardrails.json`. The Windows shortcut calls the same routine. It leaves the application's normal database alone. Use the separate lifecycle and browser tests below for extra coverage.

Run the following commands from a second activated terminal with the server up. Each network script creates disposable test users and simulated orders.

```sh
python -m pytest -q
python smoke_mcp.py http://127.0.0.1:3000
python guardrails.py http://127.0.0.1:3000
python evaluate.py --base http://127.0.0.1:3000 --out local-results.json
python tests/lifecycle.py http://127.0.0.1:3000
```

Optional browser checks require Playwright and Chromium. Run `python -m pip install playwright`, then `python -m playwright install chromium` if needed and `python tests/browser.py http://127.0.0.1:3000`. Set `CHROMIUM` to select a specific executable. Run `python tests/voice_browser.py http://127.0.0.1:3000` for a browser test with simulated speech input and output. It exercises automatic restarts across pauses, transcript corrections, sending, cancellation, permission errors, price comparisons and manual menu selection against the running server.

Run `python tests/evals_browser.py http://127.0.0.1:3000` to exercise the dashboard using the included benchmark results. Use the port your launcher prints.

### Local results

| Metric | Observed |
| --- | ---: |
| Sample tasks passed | 35/40 (87.5%) |
| Unavailable requests safely refused, separate from task success | 5/5 |
| Detected constraint violations | 0 |
| Mean tool calls per task | 4.775 |
| Mean chat latency per task | 271.6 ms |
| P95 chat latency per task | 708.0 ms |
| Model API spend | US$0 |
| Automated tests | 143/143 |
| Additional MCP, REST and chat checks | 30/30 |

[Per-case results](results.json) came from sequential HTTP requests on one local Linux worker with Python 3.10 and model search disabled. Latency varies with hardware. The 30 additional scenarios are project tests, separate from the contest's hidden tasks. The evaluator creates a fresh profile and sends only the request text to chat. It reads back carts and orders, checks catalogue labels, prices, city and open flags and rejects premature placement. For eligible previews it sends a second turn with explicit approval and verifies the purchased snapshot and empty cart. Wall time includes streamed chat responses and confirmation turns. Token creation and verification reads are excluded. Model spend excludes compute and hosting.

Of 40 first turns, 17 produced previews and completed checkout, 6 asked a clarifying question and 17 refused the original request. Twelve refusals satisfied the case rubric. For the nonexistent Spice House 7, the evaluator accepts an exact-name rejection. A separate MCP check retrieves the actual injected R007 record. The benchmark checks observed carts and orders. It does not independently grade every suggested alternative or test unseen prompts.

The availability check in `catalogue_audit.py` examines biryani and dessert dish names across all restaurant cuisines on open menus for the requested city. It does not call the agent or use case IDs. Only a proven zero count enters this separate metric. A safe refusal requires a read-only search, a refusal message, no selectable cart offer, no checkout approval, an empty cart, no orders and zero detected violations. This metric does not grade prose or prove coverage of every dish type. It adds no task points.

Five misses remain. Case 5 asks for ten paneer biryanis in Pune with ₹400. The hard cap and catalogue prevent the requested high-value checkout. Cases 15 and 29 have no local open chicken biryani in Delhi and Pune. Cases 20 and 34 lack an eligible dessert in Mumbai and Hyderabad. Declining or suggesting a replacement does not earn an exact match in those cases. A separate test buys six D0001 servings for ₹2,058 and verifies both approvals. The V8.1 browser checks covered menu aliases, alternatives, quantity changes and the dashboard on desktop and phone viewports.

## Deployment

Use [DEPLOY-VERCEL.md](DEPLOY-VERCEL.md) for the two private environment variables, Vercel import, free-plan limitations and public checks. Before submitting, run VERIFY-LIVE.cmd, VERIFY-HOSTED-GROQ.cmd and VERIFY-PERSISTENCE.cmd against the deployed root. The first saves website test reports locally, the second checks actual hosted model use, and the third checks data after a deployment. Do not publish the private reports.

### Verification history

- V8.1 on local Linux with Python 3.10 and SQLite. The SDK smoke test and cart restart test passed. See the bundled results above. The two dependency warnings did not block the test run.
- Earlier V8 run with local TLS PostgreSQL 16 on a disposable instance with Python 3.12. A second process recovered the session, profile, order, chat and cart. Two simultaneous requests used the same confirmation and only one succeeded. The MCP SDK, all 30 guardrail checks and 35 of 40 tasks passed with zero detected violations. Startup to health took 1.39 and 1.08 seconds on this machine. Those measurements exclude remote network and Neon wake time.
- Earlier V8 build. The Vercel Python builder resolved app:app and packaged the local files. Browser checks used Chromium with desktop and phone viewports. No public deployment was tested in the package build.
- Prior Windows V7.2 run reported by the participant after the Groq patch was 5/5 live synthetic cases. V8.1 production, hosted PostgreSQL and Groq need separate runs. Local fallbacks never earn a live pass.

To reproduce the PostgreSQL check in an isolated environment, set TWIGGY_TEST_DATABASE_URL to a disposable PostgreSQL database with TLS enabled and run `python tests/postgres_restart.py`. This creates test records. Never use the production branch. Use `python tests/conflict_browser.py http://127.0.0.1:3000` for the new blocked-cart flow.

### Browser regression checks

For V7.2, use a disposable local database. Run `python tests/access_browser.py http://127.0.0.1:3000` with Playwright and Chromium. This checks both display sizes, password mismatch, required steps, allergy choices, budget validation, sign-out across tabs and saved preferences. The other ordering browser tests now create test accounts before opening the app. Run in small batches to respect the signup limit of ten per minute per IP.

For the V6 checks, install Playwright separately with `python -m pip install playwright` and `python -m playwright install chromium`. With the local server running, use `python tests/meal_browser.py http://127.0.0.1:3000` for the meal editor, language selector, consent, memory and reload tests. Replace the port with the one from the launcher if needed. Also run `python tests/customer_browser.py http://127.0.0.1:3000`. It checks the long mixed-preference request, desktop and mobile selection, keyboard focus, an expandable activity trace, the order tracker and the snack follow-up. The test waits for actual simulation events. The sample evaluator also verifies the catalogue price, city, allergen labels and diet of structured alternatives when available.

## AI usage log

OpenAI Codex generated the initial Python service, MCP registration, local dialogue policy, web interface, SVG artwork, tests, evaluation code and documentation from the supplied brief and dataset. It ran the listed local checks, corrected singular “no peanut” handling and fixed HTTP numeric query parsing. The original catalogue and sample intents are supplied data. No hidden competition tests were available.

Codex also generated the Windows launchers, optional model planner, group invitation flow, additional regression tests, deployment example and review guide. Local testing used Linux, the official MCP SDK, MCP Inspector and Chromium. The Windows batch shells, live hosting, real microphone, speaker output and a paid model connection remain unverified. Record personal review, testing, modifications and deployments separately in the development log.


For the interface update, Codex reproduced the two recorded searches, replaced the one-phrase mic handler with a continuous session, added the menu browser and revised the order preview. Browser checks passed at desktop and mobile sizes with simulated speech events. The local results use the updated application. Food photos are from [Unsplash](static/food/CREDITS.txt). DM Sans and Fraunces are bundled with their respective licenses in [static/fonts](static/fonts).


The version 3 update used Codex for phrase handling, ranked suggestions, chat layout, animation, tracking and test coverage. The local evaluation identified a mismatch between an allergy refusal and its response classification. The updated workflow explicitly refuses the excluded ingredient, offers only filtered alternatives and validates them in the evaluator. The app still uses a local rule-based planner by default.


For V4, Codex implemented the optional Groq client, structured questions and searches, menu ranking, setup wizard, interface status and tests. The integration tests simulated Groq responses, including quota failures, and exercised the real local server and MCP tools. The Windows setup and live provider remain to be verified on a Windows computer with a private key. The benchmark above measures local mode. Record your own live checks separately without keys, addresses or bearer tokens.


For V5, Codex implemented transcript persistence, the history and budget controls, location and timing details, offline map rendering, voice sessions and the associated tests. It generated city sheets from attributed open map data and used Chromium with simulated speech and location events. The menu sort test exposed an incorrect variable reference that prevented result rendering. The correction was checked by opening a restaurant map and selecting dishes. The new browser checks are reproducible with `python tests/experience_browser.py http://127.0.0.1:3000`. They exercise the real local commerce service with simulated device input. No real microphone, Windows desktop, live Groq credential or public deployment was tested in this build.


For V6, Codex added the multilingual phrase layer, meal state and editor, factual explanations, alternative searches, food memory and regression coverage. The customer described the desired behavior, including the Hyderabad request. During testing, including explanations inside a preview changed its equality with the cart. Moving those details into a separate response field fixed the mismatch. The model tests use simulated responses. Live Groq, actual speech recognition, Windows launchers, hosting and external scoring must be checked separately. Record your own tests, changes and remaining failures in your development log.


For V6.1, Codex updated hands-free turn handling, explicit spoken approvals, biryani search, lunch ranking, documentation and tests. The old fallback dropped the dish family and could present unrelated rice. Regression tests cover four diets, several spellings, a price gap, native scripts and a follow-up that authorizes only a search. The Jain case now requires an honest refusal when no biryani has a Jain label. The original 40-case evaluator and catalogue are unchanged. Run `python tests/handsfree_browser.py http://127.0.0.1:3000` with Playwright and Chromium to simulate speech and exercise real chat requests. Local tests do not measure a physical microphone, recognition accuracy, Windows voices, or a live provider.


For V7, Codex added the read-only report, extended the guardrail checks, added HTTP safeguards and a separate Groq verification command. The browser policy blocked a string-based wait in four older test scripts. Changing the tests to observe DOM state kept that policy in place. The local checks used Python 3.10 on Linux and simulated speech and provider responses. The user should record their own Windows and Groq results separately. No live Groq result or deployment is claimed for this build.


For V7.1, Codex added consent-based alternative searches, independent catalogue diagnostics, per-user planner limits, the local key editor and regression tests. The first draft asked for a serving count but did not interpret a bare “4” correctly. A one-turn quantity prompt now handles it as a fresh search. Run `python tests/alternatives_browser.py http://127.0.0.1:3000` with Playwright to check desktop and mobile selection. Test the real model separately on your computer and document your own observations.

For V7.2, Codex implemented the login and signup screens, four-step profile setup, server-side route checks, session cookies and regression tests. The two-tab browser test initially used a single-page Playwright context. Switching to an explicit shared browser context let the test verify sign-out in both tabs. Checks used a disposable SQLite database and Chromium on Linux. No personal credentials or provider keys are included.

For V8, Codex prepared the Vercel configuration, PostgreSQL adapter and tests, changed the cart review UI, added hosted probes and drafted the documentation. The first local packaging check used the same directory for both input and output and truncated files in the disposable build copy. A new run used in-memory copies of inputs and verified the installed dependencies and bundled files. The participant chose the free hosting constraint and Vercel and retains control over repository changes, secrets, deployment and submission.


For V8.1, Codex worked on a copy of the V8 package. It added name-based categories, spelling variants, quantity suggestions, independent sample checks, UI tests and this review. The first browser test incorrectly expected an egg-labelled brownie for a vegetarian profile. The revised browser test verifies exclusion and checks vegetarian aliases separately. The sample dataset remains unchanged. The participant controls their own review, commit and deployment.
