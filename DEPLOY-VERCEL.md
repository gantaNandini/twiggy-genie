# Deploy Twiggy Genie on Vercel Hobby and Neon Free

This is a personal competition demo. All food orders are simulated. You control the GitHub push and deployment. No payment, database password or Groq key is included.

## Updating an existing V8 deployment

Keep the same Vercel project, GitHub repository, Neon branch and secrets. No database migration is required. Run the local checks, review the diff and push through the linked production branch. Verify the new release via /ready before running the three live checks below. Sections on initial setup are only for new deployments.

## 1. Stay on the free plans

Use [Vercel Hobby](https://vercel.com/docs/plans/hobby) for a personal, non-commercial project, [Neon Free](https://neon.com/pricing) for PostgreSQL and a [Groq Free account](https://console.groq.com/docs/rate-limits) for optional model calls. Confirm eligibility, current quotas and terms in each dashboard. Stop if any screen requires an upgrade, an add-on, a credit card or paid compute. Keep automatic upgrades off. Free plans can suspend or throttle requests, and availability cannot be guaranteed.

Keep the database project and production app active through 31 January 2027. A free-tier database can suspend compute during inactivity and retain stored rows. A new connection wakes it. No scheduled keep-alive is needed. Check usage and perform a manual login and health check before submitting and during the review window.

## 2. Check and push your reviewed files

Run CHECK-WINDOWS.cmd from the repository. The local launcher keeps the Windows SQLite file. The first run installs three PostgreSQL packages as well. If a moved environment fails, create a fresh virtual environment. Keep your old DEVLOG and add the work you actually reviewed and tested.

Use VS Code Source Control to inspect and stage the V8.1 files. Keep the existing repository history. Do not stage .env, passwords, database files, .vercel/, local-*.json or live-results.json. Confirm .env.example has a blank key. Run these checks in Command Prompt.

```cmd
git check-ignore -v .env
git ls-files -- .env
git --no-pager diff --cached --name-only
git grep --cached -l -E "gsk_[A-Za-z0-9_-]{20,}|postgres(ql)?://[^ /]+:[^ /]+@[^ /]+"
```

The first command should show an ignore rule and the second should print nothing. Inspect any filenames from the last check privately. The example database URL in tests/test_v8.py contains only fictitious test data. A pattern scan cannot prove that every secret is absent. If you exposed a credential, rotate it before continuing. Commit in your own words and push main normally. Check GitHub Actions.

## 3. Create Neon Free

1. Visit [Neon](https://console.neon.tech/) and create a **Free** project. Choose a region near the Mumbai function region, such as Singapore if available. Pick the default database and a new dedicated role or the project's default owner for this demo.
2. Open **Connect**. Use the production branch and enable **Connection pooling**. Select a PostgreSQL connection string. The hostname generally includes `-pooler`. Copy the whole value, including `sslmode=require` and any `channel_binding=require` parameter. Keep it private.
3. Use a separate database for the contest. Do not import your local SQLite data or paste PostgreSQL credentials into a file in the repository. V8 initializes its tables on first application startup. The catalogue stays in the supplied data directory.

## 4. Import on Vercel

1. In your **personal Hobby** workspace open [Add New → Project](https://vercel.com/new) and import the GitHub repository you just updated.
2. Select branch **main** and the repository root where app.py, requirements.txt and vercel.json are together. Use **FastAPI**. Leave the build command, install command and output directory at their defaults. The project uses the [Python 3.12 runtime](https://vercel.com/docs/frameworks/backend/fastapi), one FastAPI app and a 120-second function limit for status streaming. No separate frontend is required.
3. Under **Environment Variables** set the two private values below for **Production**. Use sensitive values if available. Do not paste quotes, variable names or spaces around the values. Never prefix either variable with NEXT_PUBLIC_ or VITE_.

| Variable | Value |
| --- | --- |
| DATABASE_URL | The private pooled Neon URL copied in step 3 |
| GROQ_API_KEY | Your Groq Free key from the [key console](https://console.groq.com/keys) |

The tracked Vercel configuration already sets TWIGGY_HOSTED=1 and GROQ_MODEL=openai/gpt-oss-120b. No TWIGGY_DB or local-report flag is needed. Production will fail to start if the external database is missing. A missing model key leaves the local planner available. Do not share the production database with preview branches. To run previews, use an isolated free development database and separate environment scope.

4. Select **Deploy**, wait for **Ready** and copy the stable production domain. Environment changes need a new deployment. Check that production permits anonymous access to the login page, /api/eval/token and /mcp. Preserve app-level authentication. Leave private previews protected.
5. Use your stable root link in the contest form. For MCP clients append `/mcp` to that same origin. The web app's login cookie cannot replace the MCP bearer token.

## 5. Verify from outside Vercel

On your Windows PC, open an Incognito window, ideally on a mobile hotspot. Replace the sample domain with your actual stable production domain. Never send credentials in the URL.

- Open `https://YOUR-DOMAIN/ready`. Expect ok true, release v8.1, storage postgresql and groq_configured true. Configured only means a server credential is present.
- Visit the root page. Create a test account, finish onboarding and try a meal. Sign out and log in. Verify chat, map, prices, voice and checkout. Check a second account cannot see your first cart.
- Run the scripts below, **one at a time**. Paste only your own HTTPS root when asked. These scripts use synthetic accounts and simulated orders. No local copy of the Vercel or Neon password is required.

| Command | Evidence to look for |
| --- | --- |
| VERIFY-LIVE.cmd | Anonymous login screen, authenticated MCP SDK discovery of required typed tools, checkout, replay rejection, cancellation, 30 safety probes and 40 sample tasks. Review live-results.json and local-hosted-guardrails.json privately. |
| VERIFY-HOSTED-GROQ.cmd | Five synthetic turns through the hosted planner. Up to five provider requests consume your server quota. Fallback or skipped turns stay unverified. This is separate from VERIFY-GROQ.cmd, which tests your PC. |
| VERIFY-PERSISTENCE.cmd | Keep the window open after it creates a test account, cart, chat and order. In Vercel → Deployments redeploy the same production commit with the same variables. Wait for Ready on the stable domain, then press Enter. The script compares instance IDs, rechecks saved data, rejects a reused confirmation and signs in again. |

For a true idle-start measurement, let the app sit unused until Neon compute is idle. Record the time for /ready, then load it again immediately. A new boot ID indicates a new application instance. Connection wake time and serverless function startup are different observations. Time varies. Report your own timings and dates.

## 6. Troubleshooting

- **Startup fails**. Check the Functions logs privately. Confirm Production has the full pooled address with TLS, the role can create tables, Neon is available and the deployment was rebuilt after the change. Never paste connection strings or tokens into public issues.
- **HTML or Vercel login instead of JSON**. Use the stable public domain and check deployment protection. An unauthenticated POST to /mcp should return 401 from Twiggy.
- **429 or fallback**. Let limits reset. Do not disable the guardrails or buy additional capacity for this demo. Test /ready separately.
- **Same instance**. Check the production alias points at the new deployment. A successful data read on the same instance proves only that data is presently available.
- **Rollback**. Keep a known-good V8 deployment and use Vercel rollback if a later change fails. Never remove the Neon project or reset its database as part of a code rollback.

### Record your own evidence

Write the tested commit, production URL, date, public MCP outcome, hosted Groq score, task successes, violations, cold and warm timings and persistence result in DEVLOG.md. Record failures as well as fixes. Avoid screenshots of secrets, customer details or raw bearer headers.
