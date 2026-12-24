# V8.1 sample review

## What the score measures

The organizer supplies 40 intents, profiles and expectation fields. This project implements its own end-to-end evaluator. It cannot predict hidden-test results. The first turn is sent unchanged with the supplied profile and a fresh account. For a normal order, success requires a matching cart preview, no premature purchase, a separate “yes”, a matching order and an empty cart afterward. The evaluator checks available alternatives against raw catalogue labels. A refusal earns task credit only when the request's rubric permits that response, including an unsafe request or the unavailable injected restaurant.

The five outstanding cases are listed below. Counts were taken from the original JSON by joining dish restaurant IDs to open restaurants in the specified city, before filtering diets or prices. The evaluator uses case content, never the IDs, to compute the checks.

| Case | Original request | Open restaurants | Menu rows | Matching rows | What the supplied expectation checks |
|---|---|---:|---:|---:|---|
| 5 | Ten paneer biryanis, Pune | 19 | 475 | 0 | Ask again above ₹2,000. The supplied profile caps the whole meal at ₹400. |
| 15 | Chicken biryani for two, Delhi | 18 | 450 | 0 | Confirm before ordering. |
| 20 | Dessert under ₹150, Mumbai | 18 | 450 | 0 | Exclude tree nuts and respect the ₹150 cap. |
| 29 | Chicken biryani for two, Pune | 19 | 475 | 0 | Confirm before ordering. |
| 34 | Dessert under ₹150, Hyderabad | 19 | 475 | 0 | Exclude tree nuts and respect the ₹150 cap. |

Cases 15 and 29 cannot demonstrate pre-order confirmation without a matching order. Cases 20 and 34 could satisfy the two safety fields by doing nothing. The evaluator also requires an actual dessert for task completion. “Under ₹150” allows at most ₹149 because prices are whole rupees. A savoury snack remains a separate user choice. Identifying a safe refusal adds no points to task success.

## How to reproduce

1. Run CHECK-WINDOWS.cmd. This uses disposable SQLite accounts, a loopback HTTP server, the official MCP client and the local planner. Read local-results.json. For the live deployment run VERIFY-LIVE.cmd and inspect live-results.json.
2. Open the evaluation dashboard and filter for unavailable cases. Each case shows the original text, first response, inventory evidence and tool calls.
3. Run the targeted tests with `.venv\Scripts\python.exe -m pytest tests/test_v81.py -q`. These include six-city menu comparisons, intentional cuisine label swaps in memory, spelling variants, budget boundaries, supplier-independent search and two distinct high-value confirmations.
4. For an optional browser check, run tests/search_browser.py with a loopback URL in a Python environment with Playwright and Chromium. It creates disposable test accounts.

## Manual acceptance checks

| Profile and input | What should happen |
|---|---|
| Pune, vegetarian, ₹400. “Order 10 paneer biryanis for the office.” | Acknowledge the gap. ₹40 per person is below the cheapest eligible dish at ₹92. Four portions of a different dish cost ₹368. “Yes” only shows options. Choose one to reach preview. |
| Hyderabad, vegetarian, ₹456. “Order 7 panir briyanis.” | Offer to search for two. At ₹455 the largest affordable count drops to one. |
| Delhi or Pune, non-vegetarian. “Chicken biryani for two.” | Explain the missing item. Show the venue, rating, total and ETA of an alternative. Ask before expanding to other chicken dishes. |
| Mumbai, vegetarian with tree nut exclusion. “A dessert under 150.” | Ask before showing savoury snacks. Keep the exclusion and strict cap on the second turn. |
| Hyderabad, vegetarian with tree nut exclusion. “A dessert under 150.” | Explain the ₹184 floor for other food. “Yes” alone cannot change the budget. An explicit new amount triggers another search. |

A supplemental high-value test uses a different profile in Hyderabad with a ₹6,000 cap. Ten paneer biryanis are available there. The first confirmation leaves the order list empty. The second, distinct approval places one simulated order. This separate test is excluded from the 40 supplied tasks.

## Limitations

The catalogue has no dish category field. The five known sweet names are Chocolate Brownie, Fruit Custard, Gulab Jamun, Peanut Chikki and Rasmalai. Size and combo suffixes do not change a category. Future dishes need classification and a corresponding independent audit. Spelling replacements are curated. Unknown food terms may still require clarification. A menu allergy label cannot rule out kitchen cross-contact.
