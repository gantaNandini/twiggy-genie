## 24 December 2026 — V8 Deployment Preparation

- Prepared Vercel deployment configuration.

- Added PostgreSQL support for persistent storage.

- Improved cart conflict explanations.

- Ran local automated tests on Windows.

- 121 tests passed.

- 30/30 combined guardrail checks passed.

- 35/40 sample intents succeeded.

- Five impossible requests were safely refused.

- Zero constraint violations observed.

AI assistance:

Used ChatGPT/Codex to assist with implementation,

deployment configuration, debugging and test design.

Pending verification:

- Neon database connection.

- Public Vercel deployment.

- Hosted MCP and Groq verification.

- Production persistence testing.

## 24 December 2026: live checks and two fixes

Checked on https://twiggy-genie-liard.vercel.app (commit 99ff909), with help from Claude:
- /ready reported v8, PostgreSQL storage and a configured Groq key.
- Signup, onboarding, search, one Groq request, a simulated order, cancellation and reload worked.
- Signed-out cart, history and /mcp requests returned 401.

Problems found:
- "paneer and a dessert" wrongly said no dessert was available.
- A "spicy" filter carried into a later dessert search.

Fixed with AI assistance (Claude): multi.py, meal.py, genie.py, tests/test_multi.py.
Local Linux run after the fix: 129 tests passed, 35/40 sample intents, 0 violations,
30/30 guardrail checks, MCP smoke test passed. These fixes still need a live check after deployment.

## 24 Dec: live checks on v8.1

- MCP Inspector 1.0.0 (command-line mode) against the live /mcp: 11 tools listed; search, add, view, preview, place (TG-EBC3766002), track and cancel passed.
- Manual check: profile, an earlier cancelled order and chat history were still present after redeployment.

- VERIFY-PERSISTENCE on v8.1 (5a37051): login, session, profile, chat, order, cart and replay protection confirmed across distinct app instances.

## 24 Dec: restored fixes after v8.1

The v8.1 commit (aaad3c4) overwrote the two-item fix, the carried-over spice fix and the README live link and feature status. They were restored with Claude's help. Local Linux run after restoring: 152 tests passed, 35/40 sample intents, 0 violations, 30/30 guardrail checks, MCP smoke test passed.

## Earlier AI usage notes (moved from README)

These describe each build at the time it was made.

On 24 December 2026, Claude helped check the live deployment and fix two-item requests and carried-over spice filters.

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
