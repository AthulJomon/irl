# Setting up irl. for real

irl. runs today on stand-in data: the app uses its built-in mock API and the backend runs with
placeholder secrets. This guide covers every key and setting needed to run it for real: what each one
is for, where to get it, and which file it goes in.

Nothing in this guide puts a real key in the repository. Every value goes in a `.env` file that git
ignores (`app/.env`, `backend/.env`, `pipeline/.env`), or in your hosting provider's settings. Each
folder has a `.env.example` to copy from.

Prices were checked on the providers' own sites on 25 Dec 2026. They change, so check again before you pay.

## At a glance

| What | Goes in | Needed for | Cost |
| --- | --- | --- | --- |
| `JWT_SECRET` | `backend/.env` | Signing sign-in tokens | Free, you make it |
| `OTP_PEPPER` | `backend/.env` | Hashing sign-in codes | Free, you make it |
| `ADMIN_API_KEY` | `backend/.env` | The Phase 0 review page at `/v1/admin` | Free, you make it |
| `ENV` | `backend/.env` | `dev` locally, `production` on a server | Free |
| `GOOGLE_PLACES_API_KEY` | `backend/.env` | Finding venues (drops and the pipeline) | Free monthly allowance, then paid |
| `GOOGLE_CLIENT_IDS` | `backend/.env` | Checking Google sign-in | Free |
| `EXPO_PUBLIC_GOOGLE_*_CLIENT_ID` | `app/.env` | The "Continue with Google" button | Free |
| `SMS_PROVIDER` | `backend/.env` | Texting sign-in codes | Not chosen yet, see [sms-providers.md](sms-providers.md) |
| `EXPO_PUBLIC_USE_MOCK_API`, `EXPO_PUBLIC_API_URL` | `app/.env` | Pointing the app at the real backend | Free |
| `EXPO_PUBLIC_MAP_STYLE_URL` | `app/.env` | The dark map in development builds | Free plans are non-commercial |
| `ANTHROPIC_API_KEY` (or `ant auth login`) | `pipeline/.env` | The Claude model test and Claude extraction | About $0.85 for one full test |

Order that gets you running soonest:

1. Make the three secrets (5 minutes).
2. Point the app at the backend on your computer (10 minutes).
3. Google Places key (15 minutes).
4. Google sign-in client IDs (30 minutes).
5. Map style key (10 minutes).
6. SMS provider, once you've picked one.
7. Anthropic key, if you want to run the model test.

---

## 1. The three secrets: JWT_SECRET, OTP_PEPPER, ADMIN_API_KEY

These aren't from any website. You make them yourself.

- `JWT_SECRET` signs the token the app keeps after sign-in. Anyone who has it can sign in as anyone.
- `OTP_PEPPER` is mixed into each sign-in code before it's stored, so a database leak doesn't reveal codes.
- `ADMIN_API_KEY` is the password for the hand-review endpoints and page at `/v1/admin`.

Make them on your computer with any one of these (each prints a 64-character random string):

```sh
openssl rand -hex 32
python3 -c "import secrets; print(secrets.token_hex(32))"
node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"
```

Or make all three at once, ready to paste into `backend/.env`:

```sh
python3 -c "import secrets; [print(f'{k}={secrets.token_hex(32)}') for k in ('JWT_SECRET','OTP_PEPPER','ADMIN_API_KEY')]"
```

Then in `backend/.env`:

```sh
cp backend/.env.example backend/.env    # once
# replace the change-me values with the three lines you just made
```

Use different values for your laptop and for any server. If one ever leaks, make a new one: a new
`JWT_SECRET` signs everyone out, a new `OTP_PEPPER` only voids codes sent in the last 5 minutes.

Outside `ENV=dev` (and the test setup) the backend refuses to start while `JWT_SECRET` or
`OTP_PEPPER` is empty or a `change-me` placeholder, or `ADMIN_API_KEY` is still `change-me-admin`.
An empty `ADMIN_API_KEY` is allowed and simply locks the review page.

---

## 2. Point the app at the real backend

The app uses its mock API unless you say otherwise. Two lines in `app/.env` switch it:

```sh
cp app/.env.example app/.env    # once
EXPO_PUBLIC_USE_MOCK_API=false
EXPO_PUBLIC_API_URL=http://localhost:8000
```

How the address is read (`app/src/api/apiSettings.ts`):

- Only `EXPO_PUBLIC_USE_MOCK_API=false` switches to the real backend. Leave it out, or set anything
  else, and the app stays on the mock, so nothing breaks by accident.
- Give the base address without `/v1`. A trailing `/` or `/v1` is dropped for you.
- **Phone on the same Wi-Fi:** `localhost` on a phone means the phone itself. While you run
  `npm start`, the app swaps `localhost` for your computer's LAN address (the one Expo shows, such as
  `192.168.1.10`), so `http://localhost:8000` works as is. Start the backend so other devices can
  reach it: `uvicorn irl_api.main:app --host 0.0.0.0 --reload`. Docker Compose already listens on
  every address.
- **Android emulator:** use `EXPO_PUBLIC_API_URL=http://10.0.2.2:8000`, the emulator's name for your computer.
- **Expo tunnel** (`npm start -- --tunnel`): the swap doesn't apply. Give the backend a public
  `https://` address instead.
- An address that isn't `http://` or `https://` keeps the app on the mock and logs why in the Metro console.

Restart `npm start` after changing `app/.env`; Expo reads it once at start.

**For a real build** (EAS), the values are baked in at build time. Set them in the Expo dashboard
(project > Environment variables) or with `eas env:create`, and use `https://` for the production
address. Everything starting `EXPO_PUBLIC_` is visible to anyone who unpacks the app, so only public
values go there: client IDs, the map style link and the API address. Never a server secret.

**Web (Expo web or a browser admin):** the backend only allows browser requests from origins you list:
`CORS_ORIGINS=["http://localhost:8081"]` in `backend/.env`. The phone apps don't need this.

---

## 3. Google Places API key: GOOGLE_PLACES_API_KEY

Used by the backend (and the pipeline) to turn a venue name into a place on the map. It uses the
Places API (New) Text Search, restricted to Bengaluru. The key stays on the server and is never sent
to the app.

Steps:

1. Go to the Google Cloud console (console.cloud.google.com) and create a project, for example `irl`.
2. Billing: Google Maps Platform needs a billing account linked to the project, even for free use.
   Google asks for a card; adding it is your call. Set a budget alert under Billing > Budgets & alerts.
3. APIs & Services > Library > search **Places API (New)** > Enable. (Not the old "Places API".)
4. APIs & Services > Credentials > Create credentials > API key.
5. Restrict it (click the key):
   - **API restrictions:** Restrict key > tick only **Places API (New)**.
   - **Application restrictions:** **IP addresses**, then your server's public IP once you have one.
     For local testing leave it on None, then lock it down before you deploy.
6. Optional but wise: APIs & Services > Places API (New) > Quotas, and cap requests per day, so a bug
   can't run up a bill.
7. Put it in `backend/.env`: `GOOGLE_PLACES_API_KEY=...`

Without it, venue search returns nothing and pipeline posts wait as `unplaced`.

**Cost (India pricing list):** the backend asks for name, address, location and address parts, which
should bill as **Text Search Pro**: 35,000 free calls a month, then $9.60 per 1,000 (India pricing,
checked 25 Dec 2026). Phase 0 traffic should stay inside the free allowance.
Source: [Google Maps Platform pricing, India](https://developers.google.com/maps/billing-and-pricing/pricing-india).

---

## 4. Google sign-in: GOOGLE_CLIENT_IDS and the app's client IDs

The app gets a Google ID token, and the backend checks that it was issued for one of your client IDs.
You need up to three OAuth client IDs (one each for web, Android and iOS) in the same Google Cloud project.
None of them is secret, but the backend must know all of them.

1. Google Cloud console > **Google Auth Platform** (older consoles: APIs & Services > OAuth consent screen).
   - Branding: app name `irl.`, your support email, and a logo if you like.
   - Audience: **External**. While it's in Testing, add your own Google account as a test user.
     Publish it before real users sign in.
   - Data access: the default `openid`, `email` and `profile` scopes are all irl. needs.
2. Clients > Create client, three times:
   - **Web application**, named `irl web`. Copy its client ID. Leave its secret alone: irl. doesn't use it.
   - **Android**: package name `app.irl.bengaluru`, plus the SHA-1 of the key that signs your build.
     For EAS builds: `npx eas-cli@latest credentials` shows it. For a local debug build:
     `cd app/android && ./gradlew signingReport`. Add one Android client per signing key (debug,
     EAS, Play Store) if they differ.
   - **iOS**: bundle ID `app.irl.bengaluru`.
3. In `app/.env`:

   ```sh
   EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID=xxxxx-web.apps.googleusercontent.com
   EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID=xxxxx-android.apps.googleusercontent.com
   EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID=xxxxx-ios.apps.googleusercontent.com
   ```

4. In `backend/.env`, all of them, separated by commas:

   ```sh
   GOOGLE_CLIENT_IDS=xxxxx-web.apps.googleusercontent.com,xxxxx-android.apps.googleusercontent.com,xxxxx-ios.apps.googleusercontent.com
   ```

With no client IDs the Google button is hidden and phone sign-in still works. Google sign-in is most
reliable in a development build (`npm run android` / `npm run ios`) rather than Expo Go.

---

## 5. Dark map style: EXPO_PUBLIC_MAP_STYLE_URL

Development builds draw the map with MapLibre, which needs a style link from a tile provider. Without
one, pins sit on a plain dark background (and Expo Go always uses the simple fallback map).

Two providers that work with MapLibre:

| Provider | Free plan | First paid plan |
| --- | --- | --- |
| [MapTiler](https://www.maptiler.com/cloud/pricing/) | 5,000 map sessions a month; for testing and non-commercial use; shows their logo | Flex, $30 a month |
| [Stadia Maps](https://stadiamaps.com/pricing/) | 200,000 credits a month; commercial use not allowed | Starter, $20 a month |

Both free plans are fine while you build and test. A public launch needs a paid plan.

Steps (MapTiler as the example):

1. Sign up at maptiler.com, open Account > API keys, and copy your key.
2. Pick a dark style (for example "Dataviz Dark" or "Streets Dark") and copy its style JSON link. It
   looks like `https://api.maptiler.com/maps/<style>/style.json?key=<your key>`.
3. In the provider's key settings, limit where the key can be used if it offers that, since anyone can
   read it out of the app.
4. In `app/.env`: `EXPO_PUBLIC_MAP_STYLE_URL=<that link>`.

Check one thing: the pin labels use the font "Open Sans Semibold". Open the style in a browser and
confirm the map labels draw; if they don't, the style lacks that font (see Known gaps in `app/README.md`).

---

## 6. SMS for sign-in codes: SMS_PROVIDER

Not chosen yet (spec Q5). Until it is:

- With `ENV=dev` and `SMS_PROVIDER=console`, codes are written to the backend log instead of texted.
  Watch the log (`docker compose logs -f api`) for `DEV SMS to +91...`.
- Outside dev, phone sign-in answers "We couldn't send a code just now" until a provider is set up.

India requires every business SMS to be registered on DLT (TRAI's rules), which needs a registered
business. The comparison and a recommendation are in [sms-providers.md](sms-providers.md). Adding the chosen
provider is a small backend change in `backend/irl_api/auth/sms.py`, plus its key in `backend/.env`.

---

## 7. Anthropic key for the Claude model test: ANTHROPIC_API_KEY

The pipeline's bake-off compares ways of reading event posts. The free options already ran (see
`pipeline/bakeoff/results/report.md`). The Claude options need a Claude Console account (separate from
claude.ai) with API credit.

**What it costs.** The bake-off's own estimates for its 50 sample posts, at Anthropic's list prices
(Haiku 5.5 $0.10 / $0.50, Sonnet 5.6 $2 / $10, Opus 5.6 $4 / $20 per million input / output tokens):

| Configuration | Estimated cost of the 50-post run | Estimated cost per 1,000 posts |
| --- | --- | --- |
| `claude-haiku-5-5` with each of the 4 poster readers | about $0.01 each, $0.04 together | $0.15 to $0.19 |
| `claude-sonnet-5-6` + rapidocr | $0.17 | $3.01 |
| `claude-sonnet-5-6` + model reads the poster | $0.21 | $3.71 |
| `claude-opus-5-6` + model reads the poster | $0.43 | $7.43 |
| **All 7 Claude configurations** | **about $0.85** | |

These are estimates (about 4 characters per token, 120 output tokens per post), not measurements.
The run itself costs under a dollar, but the Console sells credit up front: you choose the amount when
you buy, credit expires a year after purchase and isn't refundable. If you're on a Max, Ultra or Team
plan, its monthly API credit can pay for this instead. Link a Console organization under claude.ai
Settings > Billing > API credits. Sources: [paying for API usage](https://support.claude.com/en/articles/8977456-how-do-i-pay-for-my-claude-api-usage),
[monthly API credits](https://support.claude.com/en/articles/17154008-monthly-api-credits-for-max-ultra-and-team-plans).

To cap the spend, run only Haiku first (a few cents):

```sh
cd pipeline
python bakeoff/run.py --only anthropic:claude-haiku-5-5+model
```

**How to run it:**

1. Create a Claude Console account and add credit (or link your plan's monthly credit, above).
2. Sign in from your computer, which needs no key file:

   ```sh
   ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
   ```

   Or create a key in the Console (API keys) and put it in `pipeline/.env` as `ANTHROPIC_API_KEY=...`.
3. Optional: set a monthly spend limit for the organization in the Console.
4. Run `cd pipeline && python bakeoff/run.py`. It runs the free options plus every paid option whose
   key is set, and rewrites `bakeoff/results/report.md` with measured accuracy and cost.

The sample is 50 made-up posts, so treat the results as a first look. The spec asks for a re-run on
100 real labelled posts once the collectors have API access.

After you pick a model (spec Q4), set `EXTRACTOR=anthropic` and `EXTRACTOR_MODEL=<model id>` in
`pipeline/.env` for real extraction. On a server, use an API key from a separate Console workspace with
its own spend limit.

---

## 8. Other pipeline keys

The pipeline README lists these in full (`pipeline/README.md`, "What Athul needs to provide"). In short:
Reddit app credentials for the Reddit collector, partner Instagram tokens and listing feed links as
partners agree, an optional Google Vision key, and X later (paid). None is needed to run the tests or
the free baseline.

---

## Checking it worked

```sh
# backend: starts, health is ok, and no placeholder warning
cd backend && docker compose up --build
curl localhost:8000/v1/health

# venue search reaches Google (needs GOOGLE_PLACES_API_KEY)
curl "localhost:8000/v1/venues/search?q=Toit%20Indiranagar"

# app: in the Metro console there should be no "[irl.]" warning, and sign-in should not show
# "Mock mode: the code is 123456"
cd app && npm start
```

If a key ever ends up in a commit, treat it as leaked: revoke it at the provider, make a new one, and
then clean the history.
