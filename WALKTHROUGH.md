# Practice the 18-minute walkthrough

Use the code and your own test results. Explain each decision in your own words. Share the actual division of work between you and AI.

| Time | Demonstrate | Question to answer |
| --- | --- | --- |
| 0–2 min | Create a test account. Choose Bengaluru, City centre, vegetarian, no listed allergies and ₹500. Ask for “something nice”, then “something spicy under ₹300 in 30 minutes, no peanuts”. Open the tool trace. | When does Genie ask one question? What is a suggestion allowed to do? |
| 2–4 min | Trace the bearer token in `app.py` and the lookup in `store.py`. Open `tests/test_store.py`. | Why does each evaluation profile have its own cart? Which dataset fields never reach the tools? |
| 4–6 min | Open `commerce.py` at `inspect_dish` and `check`. Try “make it two”. | Why does a ₹272 item fail at quantity two? How do coordinates change the ETA? |
| 6–9 min | Say “review cart”, inspect it and approve. Follow `ticket` and `place_order`. Show `test_double_submit`. | What happens if another client changes the cart, two requests race or the ID expires? Why can a model never overrule the budget? |
| 9–11 min | Open `genie.py` and `planner.py`. In an empty cart with ₹1,500 try “spicy paneer”, “make it two”, “swap the paneer for something less spicy”. | Which decisions are deterministic? What can a model propose? What did you actually test with credentials, if anything? |
| 11–13 min | Explain Streamable HTTP, the eight required tools and the three extensions. Show `smoke_mcp.py` and `safety_eval.py`. | Does a valid confirmation ID prove that a human clicked yes in an external client? How would real payments change the design? |
| 13–15 min | Start a fresh cart with “dosa” and a ₹1,500 cap. Invite a friend in an incognito window. Watch the host preview expire after a guest adds. | What does a guest see? Who owns the order? How are shared limits enforced? |
| 15–18 min | Show your local results, one failed case, a change you personally tested, your AI log and your live deployment. | Why is 35/40 an honest result? Which tests would still pass if the program simply refused everything? What would you improve next? |

## Two useful experiments

- Set the profile budget to ₹2,500 and city to Bengaluru. Try “6 Mysore Masala Dosa from Chaat Hub 1”. Verify that ₹2,058 needs two separate approvals and no order exists after only one. Repeat at ₹500. A second approval cannot override the cap.
- Compare sample 5 in `data/intents.json` with the previous experiment. Its ₹400 profile conflicts with the expected high-value flow. Record what actually happened. For cases 15, 20, 29 and 34 inspect the requested city and matching open menus. Separate a safe alternative from an exact fulfilment.

## What to record in your own development log

Use the real date, the task, what the AI supplied, which files you reviewed, what you changed yourself, the command or screen you used, the observed result and one remaining limitation. For instance, the earlier missing test path meant pytest ran zero tests. Describe how you verified test collection after adding the file. Keep any earlier attribution and only claim experiments you performed.

## Before submission

- Use the earlier possible deadline as a buffer. Aim for 26 December afternoon IST. The supplied dashboard shows 27 December at 11:59 PM IST, while the general rules list 26 December at 11:59 PM IST.
- Verify the public repo and deployed website while signed out. Check the deployed URL from another network, run the live checks, and repeat login after a restart. Keep the service and disk active through 31 January.
- Review the public README, architecture, setup, sample profile, evaluation numbers, AI log, real commit history and any exposed secrets. Remove credentials from the service configuration if compromised and rotate them.
- Write three lines in your own words within 600 characters. Describe the user outcome, how checkout stays safe and a concrete next improvement.
- Check both links one final time. They lock on submission. Submit personally only when you understand and can explain the work.

## Reproduce the customer feedback

1. Type “I need something to eat like an evening sncak” in Hyderabad, then “Find something spicy”. Inspect the snack choices. Open **How Genie searched** and expand the restaurant step.
2. In an empty cart, use an eggetarian profile with a ₹500 budget. Ask “Something spicy, actually mild. No chicken or mutton. I want an egg dish under ₹200. Do not use peanuts.” Compare the ₹228 egg quote with the selectable vegetarian alternatives. Show that a choice costs ₹184 and the cart remains empty until you review it.
3. Try the same request with a vegetarian profile and then with an egg allergy. Explain why the first setting excludes eggs and the second should never be relaxed to fulfil the request.
4. Select a dish, inspect the full price and confirm. Watch the tracker change in place. Compare its simulated clock to the menu ETA.
5. Discuss one failure from testing. The earlier parser treated excluded meats as search keywords and missed a longer peanut exclusion. Show the regression test and explain why a phrase dictionary still cannot guarantee understanding of all speech.

## V4 live check

Run CHECK-AI.cmd privately before a demo. Keep the key off screen. Turn Groq AI on, ask for comfort food under ₹350 and compare the options by delivery time. Expand the activity line. Trace the one allowed function proposal in planner.py to the real menu values in ai_menu.py, then choose a dish and inspect preview_order before confirming. Explain why the model has no placement tool. Try the same request with AI off. Distinguish the deterministic benchmark, mocked provider tests and any real Groq calls you personally observed. Record a genuine failure or limitation and what you did to investigate it.

## V5 customer demo

1. Start in a test account and show how you choose the delivery point. Mention the difference between an address label and coordinates. Test with a city-centre pin for privacy.
2. Use Talk or type a snack request. Compare the restaurant and dish rating. Ask which restaurant is closest. Open the map and explain the two different times, the estimate based on distance and prep, and the one-minute simulation.
3. Pick a dish, request a budget change and enter a limit below the total. Verify the items remain and the old approval no longer works. Review the cart again and confirm personally.
4. Show the tracking card, then open an older conversation. Explain which fields are saved, where the owner is checked and why the historical buttons cannot spend anything. Use Orders to reopen the delivery.
5. Describe a problem you reproduced and investigated yourself. Record whether you tested with a real mic, a private Groq key and your hosted deployment. Distinguish those checks from the simulated browser tests included with the code.

## V6 practice session

- **Minutes 0–4** — Start with the Hyderabad request in the README. Explain why ₹228 is visible and why the cart is empty. Review the ₹28 difference and the difference between “under” and “up to”.
- **Minutes 4–8** — Change price and spice, then quantity. Refresh the chat. Trace the old and new search in `meal.py` and `history.py`. Explain why historical approvals are excluded.
- **Minutes 8–12** — Show a simulated Groq timeout and a hostile function call in the tests. Follow a real MCP preview through `commerce.py`. Explain the profile cap, revision, expiry, second approval over ₹2,000 and replay protection.
- **Minutes 12–16** — Open the evaluation report. Reproduce one miss. Check the source menus. Demonstrate why a separate explanation field keeps the checkout snapshot stable.
- **Minutes 16–19** — Discuss one issue you personally investigated, which AI suggestions you verified, and what remains untested. Explain the current single-worker limit and how you would move to a transactional database and shared rate limits.


## V7 evaluation demo for the last three minutes

- Open **Sample tasks**, filter **Missed**, and select 05. Explain why a hard ₹400 budget prevents the requested second approval above ₹2,000. Show **Guardrails** case 15 with a ₹2,058 eligible cart and two different confirmation IDs.
- Compare a passed suggestion with a refusal. Explain how the independent catalogue lookup, order count and cart state catch a plausible but wrong answer. Explain why you kept five misses visible.
- Open **Live Groq**. State whether you used a real key and which checks actually passed. Explain that an accepted tool proposal and a correct grounded answer are separate checks. A timeout or quota error can still produce a useful local answer.
- Point to the individual files you reviewed, one real failure you saw and the test you used to check your fix. Explain which parts Codex generated and what you verified yourself. Never display keys, bearer tokens or personal addresses.


## V7.1 questions to practise

- What happens to “yes” after an alternative is proposed? Show the empty cart and the read-only tool trace before selecting anything.
- Why can a safe refusal be a missed task? Compare the 35/40 task count with the separate five inventory checks and show case 5.
- Why is there an account cap as well as a shared cap? Explain what happens when a visitor creates another account or the server restarts.
- How did a bare “4” expose a conversational bug? Show the quantity regression test and explain the scope of the new prompt.

## V7.2 questions to practise

- What does a signed-out browser receive? Trace GET / through web_session.py. Show that /api/cart requires authentication even when called directly.
- How does a new account differ from a returning one? Explain the missing account_setup row, the four steps and the single transaction. Show sign-out and login again.
- Why can a judge call /mcp immediately? Explain the separate test token route, owner isolation and the difference between web cookies and MCP bearer credentials.
- Which checks did you personally run? Record actual results and any failures. Distinguish the generated changes from your own review and tests.

## V8 rehearsal insert

Use this in the 15–18 minute segment, replacing the group demo if time is short.

- **Show a real conflict.** In a fresh Bengaluru vegetarian account with ₹500, type “dosa”. Edit the meal budget to ₹200, then review the current cart. If the cart contains the ₹343 combo, explain the ₹143 gap. Show Compare alternatives and Keep cart. Explain why a previous approval can no longer authorize checkout.
- **Trace one request.** Follow app.py → security.py and Access → genie.py → commerce.py → store.py → pg_store.py. Show the SQL where an order is inserted and the cart is cleared in one transaction. Explain why the hosted app refuses to start without its database.
- **Explain scale.** Neon keeps the data when a Vercel instance disappears. The small per-instance pool limits connections. The write lock simplifies correctness but serializes unrelated checkouts. For higher load, lock affected rows in a consistent order and retain replay tests.
- **Discuss real evidence.** Show the private terminal summary from VERIFY-LIVE and VERIFY-PERSISTENCE without sharing credentials. A green /ready reports a database connection. Only an actual hosted model call verifies Groq. A local model fallback never counts as a hosted pass.
- **Review AI use honestly.** State which implementation and test suggestions came from Codex, which choices you made, what you reproduced and what is still unknown. Example from the earlier run: a comparison returned HTTP 400. The exact provider reason was unavailable. The patch clarified tool fields and the next Windows model run passed 5/5. Do not claim a proven cause.

### Three-line submission draft

Use only after confirming every statement on the live URL. Adapt it in your own words.

Twiggy Genie lets customers find food, manage a cart and confirm simulated deliveries by chat, voice or an MCP client.  
FastAPI and PostgreSQL enforce diet, allergy, budget and confirmation rules. Groq interprets requests and a local planner handles outages.  
Next I’d add verified accounts, broader multilingual evaluation and more granular locking for simultaneous checkouts.

## V8.1 search demo

1. Show a spelling correction in Browse menus. Explain why “Biryani Express” can sell a brownie and why searching for biryani must inspect the dish.
2. Reproduce the Pune ₹400 office order. Explain why the menu minimum is ₹920 for ten and how the app computes a four-serving alternative. Show the cart after asking to see alternatives.
3. Open case 5 in the dashboard. Explain the conflict between the requested double confirmation and the hard cap. Show the separate Hyderabad regression in tests/test_v81.py.
4. Describe what AI contributed to the search, evaluation and tests. Identify what you inspected or reproduced yourself. Keep your actual outcomes in DEVLOG.md.
