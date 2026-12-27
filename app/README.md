# irl. app

The mobile app for irl., a live map of what's happening in Bengaluru tonight. React Native with Expo (SDK 58) and Expo Router, built from the "irl. MVP spec and task list" and the IRL Vibes designs (Main, EventDetail, Post).

## Run it

You need Node 20+ and either Expo Go on your phone or an Android emulator / iOS simulator.

```bash
cd app
npm install
cp .env.example .env      # mock API is on by default
npm start                 # then scan the QR code with Expo Go
```

**Expo Go** runs everything except the real MapLibre map. In Expo Go the map screen uses a built-in fallback map (pins placed over the city, no pan, zoom or clustering). Everything else works the same.

**Development build** (the real map with pan, zoom and clustering):

```bash
npm run android           # expo run:android, needs Android Studio
npm run ios               # expo run:ios, needs a Mac with Xcode
# or in the cloud: npx eas-cli@latest build --profile development
```

### Tests

```bash
npm test                  # Jest + React Native Testing Library, 66 tests
npm run typecheck
```

## Mock API

With `EXPO_PUBLIC_USE_MOCK_API=true` (the default) the app talks to an in-memory API in `src/api/mock/` that follows the spec's API contract: only live events are listed, signals are idempotent, a second flag returns 409, pending events return 404 unless you dropped them, and so on. Sample events are the ones from the Main design, placed at real Bengaluru coordinates, with "tonight" events always in the future.

* Sign in with any 10-digit Indian mobile number. The code is `123456`.
* A drop link containing `fail` behaves like a post the server couldn't read (422).
* `https://instagram.com/p/example-gig` is already on the map, so it shows the duplicate path.

To use the real backend, set `EXPO_PUBLIC_USE_MOCK_API=false` and `EXPO_PUBLIC_API_URL` to the API's base URL (a trailing `/` or `/v1` is dropped). Anything other than `false` keeps the mock, and an address that isn't `http(s)://` falls back to the mock with a warning in the Metro console. While `npm start` runs on your LAN, `localhost` is swapped for your computer's address so a phone on the same Wi-Fi reaches the backend; on the Android emulator use `http://10.0.2.2:8000`. The rules are in `src/api/apiSettings.ts`; every key is explained in [docs/SETUP.md](../docs/SETUP.md).

## What you need to provide

None of these are in the repo. Put them in `app/.env`, which is git-ignored. Where to get each one, step by step: [docs/SETUP.md](../docs/SETUP.md).

| Variable | What it is | Without it |
| --- | --- | --- |
| `EXPO_PUBLIC_API_URL` | Base URL of the FastAPI backend | Mock API only |
| `EXPO_PUBLIC_MAP_STYLE_URL` | A dark MapLibre style URL from a tile provider (for example MapTiler or Stadia Maps, which need an API key in the URL) | Dev builds show pins on a plain dark background |
| `EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID`, `EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID`, `EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID` | OAuth client IDs from Google Cloud for Google sign-in | The Google button is hidden; phone sign-in still works |
| `EXPO_PUBLIC_ENABLE_CONFIRM` | `true` to show "Is this happening?" on pending events within 3 km (spec Q15) | Off |

`EXPO_PUBLIC_*` values are bundled into the app, so only put public client IDs and style URLs there, never server secrets. The geocoder key stays on the backend (spec B8).

## Layout

```
src/app/            screens (Expo Router)
  (tabs)/index.tsx  Screen 1: Map
  (tabs)/saved.tsx  Saved tab
  event/[id].tsx    Screen 2: Event detail
  drop.tsx          Screen 3: Drop an event
  sign-in.tsx       Phone OTP and Google sign-in
  profile.tsx       Scout points and sign out
src/api/            typed client for the API contract, HTTP and mock implementations
src/components/     map (MapLibre + fallback), cards, sheets, controls
src/hooks/          React Query hooks; optimistic going and save kept in sync everywhere
src/lib/            IST time windows and formatting, geo, theme, drop validation
src/state/          auth (token in SecureStore), map filters, location consent
__tests__/          component and screen tests against the mock API
```

## Spec tasks

| Task | State | Notes |
| --- | --- | --- |
| A1 Scaffold, theme, API client, mock | Done | Client is hand-written from the spec's contract; check it against `/v1/openapi.json` once B10 publishes it |
| A2 Sign-in | Done | Phone OTP and Google (needs client IDs). Token in SecureStore. Any signed-in action opens sign-in and finishes after it |
| A3 Map | Done | When toggle, category chips, search, pins coloured by category with going counts, clustering and dark style on MapLibre |
| A4 Event detail | Done | Venue, price (Free / hidden), Going, Crowd, Distance (only with location), source trail, flag, directions |
| A5 Going, save, confirm, flag | Done | Optimistic with rollback; confirm is behind `EXPO_PUBLIC_ENABLE_CONFIRM` until Q15 is decided |
| A6 Drop an event | Done | Link preview with editable fields, 422 falls back to manual, duplicate link points to the existing event, 0 to 60 day limit |
| A7 Saved tab | Done | Soonest first, ended events dropped |
| A8 Location consent | Done | Own prompt with a plain reason before the system dialog; works without it, ranking from the city centre |

## Known gaps

* Fonts: the designs use Space Grotesk and Inter. The app uses system fonts until the font files are added with `expo-font`.
* The fallback map (Expo Go, tests) shows the whole city and can't pan or cluster.
* Map pin labels use the "Open Sans Semibold" font; the chosen map style must provide it or the labels won't draw.
* "Drop a pin" on Screen 3 picks a neighbourhood centre; dragging a pin to an exact spot needs the real map and is a follow-up.
* Not run on a device yet in this environment: tests, type check, an Android JS bundle and `expo prebuild` all pass.
