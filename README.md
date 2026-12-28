# Kinga Wallet: INFO 490 starter app

Trust, safety, and fraud: a wallet that checks payments for scam warning signs, adds a cooling-off hold or a trusted contact's approval when needed, and makes reporting easy.

This is your team's starting point. It already has a sign-in, a mock double-entry ledger, connections to
financial sandboxes, a metrics page, and tests. It runs with **no API keys** (demo mode), and every money
movement is simulated or uses sandbox test money. **No real money and no real personal data, ever.**

## Pick your route

| Route | What you do | Where |
| --- | --- | --- |
| **No-code** | Change the app's name, wording, fees, and rules in `settings.toml`, and its colours in `.streamlit/config.toml`, using the GitHub web editor (pencil icon). Commit, and the deployed app updates. | Browser only |
| **Low-code** | Open the repository in Codespaces. The app starts by itself. Change settings and small pieces of code, such as text on a page or a rule in `safety_rules.py`, and watch it update. | Codespaces |
| **Code** | Build new features in `track.py`, add tests in `tests/`, open pull requests, and review teammates' code. | Codespaces or your own machine |

All routes are graded the same way: on your team's reasoning and product decisions, not on the amount of code.

## Run it

**In Codespaces (recommended):** on GitHub, click **Code > Codespaces > Create codespace on main**. Wait
for setup to finish; the app opens in a preview tab. If it does not, run `streamlit run app.py` in the terminal.

**On your own computer:** install Python 3.12, then:

```
pip install -r requirements.txt
streamlit run app.py
```

**Demo account:** username `demo`, password `fintech-490-demo` (a test account; create your own on the sign-in page).

## Deploy it

There are two kinds of copy. In the week 2 deploy lab, every student forks this repository to their own
GitHub account and deploys a personal practice copy. Each team then deploys one shared copy from the team's
repository: that is the product you demo and test with users. The steps are the same for both.

1. Go to Streamlit Community Cloud (share.streamlit.io) and sign in with GitHub.
2. Choose **Create app**, pick this repository, branch `main`, and main file `app.py`.
   Open **Advanced settings** and choose **Python 3.12** (the version the tests use).
3. Optional: under **Advanced settings > Secrets**, paste your test keys (see below).
4. Click **Deploy**. Share the link with your team and testers.

The free hosting restarts the app from time to time, which clears test accounts and transactions. That is
fine for a prototype; say so in your README.

## Add sandbox keys (optional)

Each service runs in demo mode until you add its test keys. Copy `.streamlit/secrets.toml.example` to
`.streamlit/secrets.toml` (Codespaces: add them as Codespaces secrets instead), or paste them into the
Streamlit Cloud secrets box. Never commit keys or paste them into `settings.toml`, code, chat, or an AI tool.

| Service | Used for | Key names |
| --- | --- | --- |
| Stripe test mode | Card payments with test cards | `STRIPE_TEST_SECRET_KEY` (must start with `sk_test_`) |
| Plaid Sandbox | Linking a test bank account | `PLAID_CLIENT_ID`, `PLAID_SANDBOX_SECRET` |
| M-Pesa Daraja sandbox | Mobile money payment prompts | `DARAJA_CONSUMER_KEY`, `DARAJA_CONSUMER_SECRET`, `DARAJA_SHORTCODE`, `DARAJA_PASSKEY` |

The connectors refuse live keys and only call sandbox addresses. If a key is ever exposed, revoke it in the
provider's dashboard and tell your instructor.

## Project map

| File | What it does |
| --- | --- |
| `settings.toml` | Name, wording, fees, and rules (no-code route starts here) |
| `settings_schema.py` | The settings the app checks at start-up, so a typo gives a clear message |
| `app.py` | Sign-in, navigation, account, metrics, and about pages |
| `track.py` | The pages for this track |
| `safety_rules.py` | The business rules, in plain Python with explanations |
| `core/ledger.py` | Double-entry ledger: every entry must balance |
| `core/auth.py` | Test sign-in with hashed passwords (not for real users) |
| `core/metrics.py` | Product events for your metrics dashboard |
| `core/sandbox/` | Stripe, Plaid, and Daraja sandbox connectors |
| `notebooks/scam_rules_check.ipynb` | Analysis notebook for your audits |
| `data/` | Synthetic data for the course |
| `tests/` | Automated tests; run `pytest` |

## Ideas for your sprints

- Run the scam-rules notebook and tune the weights to catch more scams without warning on ordinary payments.
- Design warnings people actually read: test two versions with users and measure how many cancel a scripted scam payment.
- Add confirmation of payee: check that the name the user typed matches the account before they pay.
- Build SIM-swap protection: hold large payments for a day after a new phone or SIM is detected (simulated).
- Give trusted contacts their own simplified view, and test the design with older adults and their families.
- Compare the rule-based Scam check with an AI classifier on the synthetic messages, and report where each fails.

## Tests

Run `pytest` in the terminal. Tests also run automatically on GitHub for every push (Actions tab). Some
tests are compliance tests: they check, for example, that declined applicants get reasons or that the full
cost of a transfer is disclosed. Add a test for each compliance story on your board.

---
Starter template for INFO 490 FinTech Prototyping Lab, University of Illinois Urbana-Champaign. Synthetic
data and simulated money only. Not financial, legal, or insurance advice.
