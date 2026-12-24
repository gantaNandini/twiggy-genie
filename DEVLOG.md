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
