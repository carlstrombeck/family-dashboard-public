# Family dashboard

An always-on kitchen dashboard for an iPad: the family's week from Google Calendar, the weather, shared Google Keep lists you can tick off and reorder, and a voice assistant you talk to in Swedish. "ASCA, lägg till mjölk i inköpslistan" adds milk to the shopping list, and it answers back.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshot-dark.png">
  <img alt="The dashboard on an iPad in landscape, with demo data" src="docs/screenshot.png">
</picture>

- **Calendar:** today and the two days after (or up to seven, see below) from the calendars you choose, colour-coded, with each day's weather; one tap shows the whole week. Switch between **Agenda** (a list per day) and **Week** (seven columns on a time grid that zooms to the hours the week's events cover). **‹ ›** (or a sideways swipe) browse earlier and later weeks; the dashboard returns to today after two minutes untouched. Tap **+** to add an event; the toast has an **Undo**. What starts soon says "in 25 min", and in Swedish the days have their names (Lucia, Midsommarafton).
- **Upcoming trips:** flights Gmail adds to the connected account's calendar ("Flight to Faro (SK 2847)"), plus flights, SJ trains and all-day events of two days or more in `TRIPS_CALENDAR` (default `DEFAULT_CALENDAR`). Leaving home starts a trip and coming home ends it. Home is `TRIPS_HOME`, by default `WEATHER_PLACE`.
- **Who does what:** who drops off and picks up at preschool, and who works from home, at the office or is off, for the two people in `SPLIT_PEOPLE`. The tile shows today, and tomorrow from 17:00; "Plan" opens two weeks. Last week's choice shows as a dashed hint. Weekends and Swedish holidays are days off. Below it, what a child needs to wear outdoors that day.
- **Our day:** the day in pictures for a child who can't read yet: the weather, what to wear, who drops off and picks up, what's on, dinner, and the nights left to the next trip, read aloud one picture at a time. Say "god morgon" (today) or "god natt" (tomorrow; after nine in the evening the screen then goes dark), or tap the teddy bear. `CHILD_NAME` is who it greets.
- **Your own arrangement:** the tiles spread over the columns by themselves so that as much as possible is in view, and fold to one row with the essentials when it gets tight. Tap a tile's name to fold or open it. Hold it and drag to move it (a mouse can drag straight away). **Arrange** in the header also changes heights, column widths, the number of columns and of days in the agenda, hides tiles, and puts everything back. The family's screens share the arrangement, one for each kind: landscape, upright tablet and phone.
- **Timers:** tap the clock or the stopwatch, say it, or tap a time in a recipe ("koka i 20 minuter"). Several run side by side in a tile of their own; tap one to fill the screen with a shrinking disk, for someone who can't tell the time yet. It rings on the screen that started it until somebody taps or says "stopp". "Påminn oss klockan 8 om matsäcken" does the same at a time of day.
- **At night** (23:00 to 06:00) a screen nobody touches dims to a dark clock. A tap, or a voice command, brings everything back.
- **Dinner:** a row with tonight's dish that opens to the next three dinners at home (days covered by a trip are skipped), suggested by Claude when `ANTHROPIC_API_KEY` is set. Swap a dish, or put what it needs on the shopping list; for all of them at once, amounts are added up. `DINNER_NOTES` says who eats and what to avoid; it, the dates and recent dishes are sent to the Anthropic API.
- **Voice commands overlap:** say the next "ASCA, …" while the last one is still being carried out. They run in order and are answered together.
- **Spotify:** what the connected account is playing and on which speaker, with play/pause and skip (Premium). Tap the tile for a bigger window: search and it plays, tap Christmas music, children's songs or dinner music, pick the speaker and set the volume. The music plays on whatever shows up as a device in Spotify, not from the dashboard. To set it up, make an app at developer.spotify.com with the redirect URI `https://<dashboard>/auth/spotify/callback`, set `SPOTIFY_CLIENT_ID` and `SPOTIFY_CLIENT_SECRET`, then connect the account on /setup.
- **Ambience:** snow, rain, a sunny glow or stars to match the weather outside, and the days of the year: lights in Advent, snow and lights at Christmas, Lucia candlelight, New Year's Eve fireworks, Easter, Midsummer, Halloween, and confetti on the countdown's day. Preview one with `?ambience=snow` (or `rain`, `storm`, `sun`, `stars`, `fog`, `christmas`, `advent`, `lucia`, `newyear`, `halloween`, `midsummer`, `easter`, `celebrate`); `?ambience=off` turns it off. Reduced motion keeps only what stands still.
- **Lists:** Google Keep notes shared with your family. Tick items off, add new ones, or drag them into a new order. What's been on the list before comes up while you type, and an item that's there already isn't added twice. A long shopping list can be put in the order things come in the shop. Changes reach Keep on your phones within seconds.
- **Voice:** tap the mic, or switch on hands-free and start with the wake word. It adds and ticks off list items, adds and finds calendar events, says who picks up and what's for dinner, starts timers, logs shared expenses, shows the weather, hides and shows tiles, answers questions ("hur gör man pannkakor?") in a card, and reads its answer aloud. "Ångra" undoes the last command, "vad kan du?" shows examples, and a log shows the last 50.
- **Weather** in the header, and **points & balances**: EuroBonus points from SAS's emails, and who owes whom in Split, a companion cost-sharing app (optional).
- Follows the iPad's light/dark setting and language (English or Swedish), keeps the screen awake, and signs family members in with Google.

It's a small Python app ([FastAPI](https://fastapi.tiangolo.com)) with a plain HTML/JS front end and no build step. It runs free on Vercel + Supabase or in Docker at home. Everything specific to a family is configuration, so a fork only needs its own accounts and keys; see [Set it up for your family](#set-it-up-for-your-family).

The code was written with [Claude Code](https://claude.com/claude-code).

## Services

| Service | What it does here | Cost |
| --- | --- | --- |
| [Vercel](https://vercel.com) | Runs the app (Python functions in Stockholm) and serves the page; deploys every push to `main` | Free (Hobby) |
| [Supabase](https://supabase.com) | Postgres for the little state there is: the Google refresh token, who may sign in, hidden Keep notes, the voice log | Free |
| Google Cloud: OAuth | "Sign in with Google" for family members, plus access to Calendar (read and add events) and Gmail (read, for EuroBonus only) | Free |
| Google Keep | The shared lists, through the unofficial [gkeepapi](https://github.com/kiwiz/gkeepapi) client and a master token | Free |
| [Anthropic Claude API](https://platform.claude.com) | Voice commands: turns a spoken sentence into actions with Claude Haiku 4.5 | Pay per use, about $0.005 a command |
| Safari (iPad) | Speech recognition and reading answers aloud, built into the browser | Free |
| [Open-Meteo](https://open-meteo.com) | The weather forecast; no key needed | Free |
| A domain registrar, e.g. Namecheap | Optional own address like `family.example.com`: one DNS record pointing at Vercel | A domain |

Docker at home can replace Vercel and Supabase; everything else stays the same.

## Set it up for your family

You need a Google account (the one with the family's calendars), and optionally a Supabase project (free), a Vercel account (free) and an Anthropic API key for voice. In order:

1. **Try it:** run it locally with `DEMO_MODE=true` (see [Development](#development)); no accounts needed.
2. **Deploy:** fork this repo, then follow [Deploy on Vercel + Supabase](#deploy-on-vercel--supabase) or [Run with Docker at home](#run-with-docker-at-home).
3. **Google:** create an OAuth client for sign-in, Calendar and Gmail ([step 1](#1-google-calendar-and-gmail)).
4. **Keep lists:** get a Keep master token ([step 2](#2-google-keep)).
5. **Voice (optional):** add an Anthropic API key ([Voice commands](#voice-commands)).
6. **The screen:** an iPad with the dashboard on its Home Screen, or a PC with Chrome ([step 3](#3-the-screen)).

Every setting is listed under [Configuration](#configuration) and in [`.env.example`](.env.example).

## How it works

```
iPad (Safari, added to Home Screen)
        │
        ▼
FastAPI app (this repo) ──► Google Calendar + Gmail   official API (Gmail only for EuroBonus)
        │               ├─► Google Keep               unofficial gkeepapi client
        │               └─► Claude API                voice commands (optional)
        ▼
Supabase table or local folder: Google refresh token, members, hidden Keep notes, voice log
```

A small Python app (FastAPI) holds the Google credentials and makes the API calls. The iPad only displays a web page, so no secrets live on it. Run the app in one of two ways:

- **Vercel + Supabase:** nothing to keep running at home. Vercel runs the app and serves the page; Supabase stores the tokens.
- **Docker at home:** a Raspberry Pi, a NAS or any always-on computer. Tokens are stored in a local folder.

## Deploy on Vercel + Supabase

1. **Supabase.** Create a project, or use one you already own; the dashboard only adds one table. The region *Stockholm (eu-north-1)* sits next to the Vercel function.
   - In **SQL Editor**, run the two files in [`supabase/migrations/`](supabase/migrations/) (`dashboard_kv` for tokens, `dashboard_members` for who can sign in). With the Supabase CLI, `supabase link` and `supabase db push` does the same.
   - Under **Project Settings → API Keys**, copy the project URL and a **secret key** (`sb_secret_…`). The legacy `service_role` key also works.
2. **Vercel.** Fork this repo on GitHub. In Vercel, choose **Add New → Project** and import your fork. Vercel detects FastAPI from `index.py`, so no build settings are needed. Add these **environment variables**:
   - `SUPABASE_URL` and `SUPABASE_SECRET_KEY` from step 1.
   - `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` (section 1 below).
   - `DASHBOARD_ADMINS`: your Google account email. Everyone signs in with Google, and only listed people get in. Add more people in the `dashboard_members` table (below) or here.
3. **Domain (recommended).** Under **Settings → Domains**, add a subdomain of a domain you own, e.g. `family.example.com`. Vercel then shows the DNS record to create; add it at your registrar (at Namecheap: **Domain List → Manage → Advanced DNS**, usually a `CNAME` for `family` pointing at the target Vercel gives). If your Google OAuth client already signs people in on that domain, it's already an authorized domain there.
4. **Deploy**, then open `/setup`. After changing environment variables, redeploy (**Deployments → ⋯ → Redeploy**); changes only apply to new deployments.

The dashboard refuses to serve anything on Vercel until sign-in is configured.

### Who can sign in

People sign in with their Google account. `DASHBOARD_ADMINS` are always admins. Everyone else lives in the `dashboard_members` table, where role `admin` can also open `/setup` and connect Google, and role `member` sees only the dashboard:

```sql
insert into public.dashboard_members (email, role) values ('someone@gmail.com', 'admin');
delete from public.dashboard_members where email = 'someone@gmail.com';
```

Changes apply within a minute, including removals. A session lasts 400 days and renews while the device is in use, so the kitchen iPad stays signed in.

Good to know:
- `vercel.json` runs the function in Stockholm (`arn1`). If your Supabase project is in another region, change it to the nearest one.
- The Google redirect URI defaults to `https://<production domain>/auth/google/callback`. `/setup` shows the exact value to register.
- Supabase's free plan pauses a project after about a week with no activity. Normal use reads and writes it, but if the iPad is off for weeks you may need to resume the project in the Supabase dashboard.
- Google may be warier of Keep sign-ins from a cloud data centre than from your home connection. If the list panels show sign-in errors on Vercel but the same token works locally, that's the likely cause.

## Run with Docker at home

```sh
cp .env.example .env          # fill it in; DEMO_MODE=true for a first look
docker compose up -d --build
```

Open `http://<server-ip>:8080`. Give the server a fixed IP in your router. Tokens go in the `dashboard-data` Docker volume; Supabase isn't needed.

Without Docker (Python 3.11+):

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8080 --env-file .env
```

## 1. Google Calendar and Gmail

You create your own (free) Google Cloud OAuth client once:

1. Go to <https://console.cloud.google.com> and create a project, or reuse one that already has an OAuth client (e.g. the one behind your website's "Sign in with Google"). The same client handles both signing in to the dashboard and reading Calendar + Gmail.
2. **APIs & Services → Library:** enable **Google Calendar API** and **Gmail API**.
3. **Google Auth Platform:**
   - *Branding:* app name "Family dashboard", your email.
   - *Audience:* User type **External**.
   - *Data access:* add the scopes `.../auth/calendar.readonly`, `.../auth/calendar.events` and `.../auth/gmail.readonly`. (`calendar.events` lets the iPad add events; `calendar.readonly` is still needed to list your calendars.)
   - *Audience → Publish app* so it's **In production**. While the app is in *Testing*, Google expires the sign-in after 7 days and the dashboard would need reconnecting every week. Personal use doesn't need Google's verification. You'll just see an "unverified app" warning when connecting; choose *Advanced → Go to Family dashboard*.
   - *Clients → Create client → Web application.* Under **Authorized redirect URIs**, add the address `/setup` shows:
     - On Vercel: `https://<your-project>.vercel.app/auth/google/callback`
     - With Docker at home: `http://localhost:8080/auth/google/callback`
4. Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in Vercel's environment variables or in `.env`. Remove `DEMO_MODE`, then redeploy or restart.
5. Open `/setup` and click **Connect Google account**. Approve every permission.
   - Docker only: if the server isn't the computer you're using, Google sends you to a `localhost` page that won't load. That's expected. Copy the whole address from the address bar and paste it into the box on `/setup`.

The dashboard reads your calendars and can add events. It reads Gmail only to find the EuroBonus balance in SAS's emails; no mail is shown on the dashboard. It only ever deletes events it created itself (the Undo button); it can't touch your other events. If you connected before adding events was possible, `/setup` asks you to reconnect once.

### Choosing calendars

`/setup` lists all your calendars. By default the dashboard shows the calendars that are ticked in Google Calendar. To choose them yourself, set `CALENDARS` to a comma-separated list of calendar names (or IDs). Add `=Short name` to rename one in the legend:

```
CALENDARS=Family,Kids' school=School,Holidays in Sweden=Holidays
```

## 2. Google Keep

Google has no Keep API for personal Gmail accounts; the official one is only for Workspace organisations. So the dashboard uses [gkeepapi](https://github.com/kiwiz/gkeepapi), which signs in the way the Keep Android app does, using a **master token**. It works well, but it's unofficial and Google could break it. If that happens, the list panels show the error and the rest of the dashboard keeps working.

**Which notes show up** (`KEEP_LISTS`):
- `family` (default): notes shared with your Google family group. In Keep, open a note → collaborator icon → share with your family group. Checklists can be ticked off and added to; text notes are shown read-only.
- `shared`: notes shared with anyone.
- Otherwise a comma-separated list of note titles, e.g. `Shopping,To-do`. Matching ignores case and punctuation.

At most four notes are shown, pinned ones first, then the most recently edited. In `family` and `shared` mode, `/setup` lists the notes that qualify, with a tick box each: untick a note to hide it from the dashboard. New family notes show up until you hide them. Private notes are never listed, not even on `/setup`. Nothing from Keep is stored apart from the ids of hidden notes: notes are fetched into memory when needed.

A master token gives full access to the Google account it belongs to. It lives only in the server's environment variables; changing the account's password revokes it. For extra isolation you can use a separate Google account that the family notes are shared with instead of your own.

Get the token:

1. In a desktop browser (a private window is easiest), open <https://accounts.google.com/EmbeddedSetup> and sign in with the account. Accept the terms. The page may keep spinning afterwards; that's fine.
2. Open the developer tools: **Application** (Chrome) or **Storage** (Firefox/Safari) → **Cookies** → `accounts.google.com`. Copy the value of `oauth_token` (it starts with `oauth2_4/`).
3. Within a few minutes (the cookie expires quickly and works once), run:

   ```sh
   python3 -m venv /tmp/keep && /tmp/keep/bin/pip install -q gpsoauth
   /tmp/keep/bin/python scripts/keep_master_token.py
   # or, with the Docker setup:  docker compose run --rm dashboard python scripts/keep_master_token.py
   ```

   Enter the email and paste the cookie value. The script prints `KEEP_EMAIL` and `KEEP_MASTER_TOKEN`.
4. Set those two variables (and `KEEP_LISTS` if you don't want the default `family`). Redeploy or restart.

## 3. The screen

### An iPad

1. In Safari, open the dashboard and sign in with Google (or enter the access key on a Docker install).
2. **Share → Add to Home Screen**, then open the dashboard from the Home Screen so it runs full screen. The Home Screen app has its own storage, so sign in once more there.
3. **Settings → Display & Brightness:** Auto-Lock **Never**. Appearance **Automatic** gives a dark dashboard in the evening.
4. Optional: **Settings → Accessibility → Guided Access.** Triple-click the top (or home) button while the dashboard is open to lock the iPad to it.
5. It stays plugged in, so turn on **Settings → Battery → Charging → 80% Limit** if your iPad has it.

### A PC with Chrome

Any PC with a screen will do, for example a used all-in-one with a touchscreen. Chrome remembers that the site may use the microphone, so it listens again by itself after a restart, where Safari can want a tap. A USB speakerphone hears better across a room than a built-in microphone. (The start-up command below is tested in Chromium; the whole setup hasn't been tried in a real kitchen yet.)

1. Use Chrome itself, not Chromium: Chromium builds usually lack the speech recognition service. Open the dashboard, sign in, tap the wake word and allow the microphone.
2. Make the speakerphone the default microphone and speaker in Windows' sound settings.
3. For spoken answers in Swedish, add the Swedish voice under **Settings → Time & language → Speech → Add voices**, then restart Chrome.
4. Set the screen and the computer to never sleep.
5. To start it full screen with the computer, put a shortcut in the startup folder (**Win + R**, `shell:startup`) with this target and your own address:

   ```
   "C:\Program Files\Google\Chrome\Application\chrome.exe" --kiosk --autoplay-policy=no-user-gesture-required --hide-crash-restore-bubble https://dashboard.example.com
   ```

   Without `--autoplay-policy`, Chrome stays silent after a restart (timers too) until somebody touches the screen. **Alt + F4** closes it.

While it listens for the wake word, Chrome sends what the microphone hears to Google's speech recognition, as Safari may send it to Apple's.

### Updates

The dashboard keeps itself up to date and picks up new versions by itself. **↻** (top right) reloads everything at once.

## Configuration

All settings are environment variables: Vercel's project settings, or `.env` with Docker. `.env.example` has comments for each.

| Variable | Default | |
| --- | --- | --- |
| `DASHBOARD_ADMINS` | *(none)* | Google accounts that can always sign in as admin. |
| `SESSION_SECRET` | derived from the Google client secret | Signs session cookies. |
| `DASHBOARD_ACCESS_KEY` | *(none)* | Optional shared admin password, for installs without Google sign-in. |
| `FRAME_KEY` | *(none)* | Lets a TV read what it shows (calendar, weather, plan, dinners, trips and lists), with the key in the header `x-dashboard-key`. It can't change anything, and can't open the rest. |
| `DASHBOARD_TITLE` | *(none)* | Shown top right, e.g. "The Smiths". |
| `DASHBOARD_LANGUAGE` | iPad's language | `en` or `sv`. |
| `DEMO_MODE` | `false` | Sample data, no accounts needed. |
| `SUPABASE_URL` / `SUPABASE_SECRET_KEY` | | Store tokens in Supabase instead of a local folder. Required on Vercel. |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | | From the OAuth client (step 1). |
| `GOOGLE_REDIRECT_URI` | Vercel production domain, else `http://localhost:8080/auth/google/callback` | Must be listed on the OAuth client. |
| `GOOGLE_REFRESH_TOKEN` | | Overrides the stored token. |
| `CALENDARS` | calendars ticked in Google | Names or IDs, comma-separated; `Name=Short name` renames. |
| `DEFAULT_CALENDAR` | first writable calendar | Name or ID of the calendar new events go to, by voice or **+**, unless another one is named. |
| `KEEP_EMAIL` / `KEEP_MASTER_TOKEN` | | From step 2. |
| `KEEP_LISTS` | `family` | `family`, `shared`, or note titles, comma-separated. |
| `WEATHER_LAT` / `WEATHER_LON` / `WEATHER_PLACE` | *(off)* | Weather in the header (Open-Meteo, no key). From 20:00 it shows tomorrow. |
| `NIGHT_HOURS` | `23-6` | When a screen nobody has touched for ten minutes dims to a dark clock, `off` for never. |
| `CHILD_NAME` | *(none)* | Who "Our day" says good morning to. |
| `CHILD_SAYS` | the names in `SPLIT_PEOPLE` | What the child calls them, e.g. `alex=mamma,sam=pappa`. |
| `ANTHROPIC_API_KEY` | *(off)* | Turns on voice commands (below). A key from platform.claude.com. |
| `ASSISTANT_NAME` | `ASCA` | The wake word. |
| `ASSISTANT_ALIASES` | ASCA's usual mishearings | How speech recognition mishears the wake word, comma-separated. |
| `SPLIT_PEOPLE` | *(off)* | Split's two people, `id=Name,id=Name`, first person first (see Split below). |
| `SPLIT_RATIO_COLUMN` | `first_ratio_ppm` | The column in Split's `split_entries` that holds the first person's share. |
| `FINANCES_URL` | *(off)* | A "Family finances" link in the balances panel. |
| `SHOW_EUROBONUS` | `true` | EuroBonus points and tier, read from SAS's emails in the connected Gmail. |
| `DATA_DIR` | `data` (`/data` volume in Docker) | Token folder when Supabase isn't set. |

## Voice commands

With `ANTHROPIC_API_KEY` set, the header gets a microphone and a wake-word switch labelled with `ASSISTANT_NAME` (default **ASCA**). Get the key at [platform.claude.com](https://platform.claude.com); API use is billed separately from a Claude subscription, and each command costs a fraction of a cent.

- **Mic:** tap it and say the command.
- **Wake word:** hands-free while the screen is on. Start a sentence with "ASCA", or say "ASCA", wait for the bubble, then the command. Each screen remembers the switch. When it can't get hold of the microphone, the switch says "Tap for ASCA".
- **Pauses and questions:** after "ASCA, lägg till…" it waits five seconds for the rest. If it asks something back, just answer; no wake word needed for the next ten seconds, and "strunt i det" ends it.

What it understands (Swedish first, English works too):

| Say | It does |
| --- | --- |
| "ASCA, lägg till mjölk och kaffe i inköpslistan" | Adds both to the Keep list whose name fits best |
| "ASCA, vi har köpt mjölk" / "bocka av äggen" | Ticks them off |
| "ASCA, vad står på inköpslistan?" | Shows the list in a card and reads it aloud |
| "ASCA, sortera inköpslistan" | Puts it in the order things come in the shop |
| "ASCA, lägg till konferens 3–4 november i kalendern" | Adds an all-day event (or a timed one: "på fredag klockan 18") |
| "ASCA, vad gör vi i helgen?" / "vem hämtar imorgon?" | Shows and reads out the events, who drops off and picks up, and dinner |
| "ASCA, spela julmusik" / "sätt på ABBA i vardagsrummet" / "nästa låt" / "höj volymen" | Plays and controls Spotify, without talking over it |
| "ASCA, när är tandläkaren?" | Finds it in the calendars, up to a year ahead |
| "ASCA, Alex lämnar och Sam hämtar imorgon" | Fills in who does what |
| "ASCA, vad blir det till middag?" / "byt middagen" / "på fredag äter vi tacos" | Shows, swaps or sets a dinner |
| "ASCA, handla till middagen" / "till alla middagar" | Puts what's needed on the shopping list |
| "ASCA, timer 10 minuter för pastan" / "två minuter till" / "hur lång tid är det kvar?" | Timers; while one rings, "stopp" is enough |
| "ASCA, påminn oss klockan 8 imorgon om matsäcken" | Rings then. What's further away than tomorrow morning goes in the calendar |
| "God morgon, ASCA" / "ASCA, god natt" / "vår dag" | The day in pictures |
| "ASCA, vad kan du?" | Shows examples of what to say |
| "ASCA, göm middagen" / "minimera att göra" / "visa hela veckan" | Arranges the tiles |
| "ASCA, Alex betalade elräkningen 1 200" | Logs an expense in Split (only with `SPLIT_PEOPLE`) |
| "ASCA, blir det regn på lördag?" | Shows the forecast for a day, up to a week ahead, and reads it aloud |
| "ASCA, recept på kyckling och ris i ugn" | A short answer in a card, a summary read aloud |
| "ASCA, ångra" | Undoes the last command that changed something |

It answers aloud in Swedish ("Visst! Mjölk och kaffe är tillagda i Inköp."), and the toast has an **Undo**. The clock button next to the mic shows the last 50 commands, each with **Undo**; the log is kept in the store (`voice_log`), so every device shares it. Answers come from Claude's own knowledge; it doesn't search the web.

How it works: the browser's speech recognition (`sv-SE`) turns speech into text. `POST /api/assistant` sends that sentence, today's date and time, the names of the shown lists, the writable calendars and the two people in `SPLIT_PEOPLE`, and the planned dinners to Claude (`claude-haiku-4-5`), which answers with tool calls. When it asked something back, its question and what was said before go along with the answer. The server checks them and runs them with the same code as the dashboard's buttons. "Ångra", "god morgon", "vad kan du?" and similar phrases are handled without Claude. What's on the lists, in the calendars and in Split isn't sent to Anthropic: what you ask about is looked up on the server and goes straight to the screen, and it isn't kept in the log. Timers run on the screen itself.

On an iPad, speech recognition needs Dictation switched on in iPadOS settings, and it can be unreliable in a Home Screen web app; if the mic stays on "Listening…", the reason is sent to the server log.

### Evals

The voice assistant has its own evals: about 70 spoken commands with known right answers, run against the real Claude API. Each case checks what matters with hard rules: the right list or calendar, exact dates and times (including the switch from summer time), the amount in öre, a clarifying question when the payer is missing. Free text such as item wording, titles and answers is checked with keywords and limits, never word for word.

```sh
ANTHROPIC_API_KEY=... python -m evals.run                # every case, 3 runs each
python -m evals.run --only event --repeats 5              # one tag or case id
python -m evals.run --model claude-haiku-5-5 --effort low # how another model would do
```

Each case runs several times because the model isn't deterministic; a case that passes some runs and fails others is reported as **FLAKY**. The run prints the failures, a pass rate per tag, the overall rate, and what a command takes and costs, and saves everything to `evals/results/latest.json`. Three runs of each cost roughly $1.

- **Your own commands:** open `/api/voice/log` while signed in, save it as `voice_log.json`, then `python -m evals.from_log voice_log.json`. That drafts `evals/private_cases.json` from what the assistant actually did. Correct the ones it got wrong and remove `"review": true`; the file is gitignored, so the family's commands stay on your machine.
- **GitHub Actions:** `.github/workflows/evals.yml` runs the evals when `app/assistant.py` or `evals/` changes (each case twice) and every Monday (once), and fails below a 90% pass rate. Add an Anthropic key as the repository secret `DASHBOARD_EVALS`, ideally a separate key just for evals; without it only the unit tests run.

## Split (optional)

Split is a separate little app of ours for two people who share costs in proportion to their incomes. It isn't part of this repo, but the dashboard can show its balance and add expenses by voice when Split's tables (`split_incomes`, `split_entries`) are in the same Supabase project. Set `SPLIT_PEOPLE` to its two person ids and names, e.g. `SPLIT_PEOPLE=alex=Alex,sam=Sam`, `SPLIT_RATIO_COLUMN` to the column holding the first person's share, and `FINANCES_URL` to its address for a link in the balances panel. Without them, both stay off.

## Security

- Only signed-in members (or holders of the access key) get any data. The page itself is just an empty shell. On Vercel the app refuses to serve data until sign-in is configured. A Docker install with neither Google sign-in nor an access key is open to its local network.
- Sessions are HMAC-signed, HttpOnly, `Secure` behind HTTPS and `SameSite=Lax`. Removing someone from `dashboard_members` locks them out within a minute.
- Only expose a Docker install to the internet over HTTPS.
- The Supabase tables have row level security with no policies, so only the secret key can read them. That also holds when they share a project with another app whose public (anon) key is in a browser. Keep the secret key out of anything client-side.
- `.env` and the data folder hold secrets and are git-ignored. Local token files are written with mode `600`.
- No mail is shown, because anyone in the kitchen can read the screen. Gmail is only searched for SAS's EuroBonus emails.

## Development

```sh
pip install -r requirements-dev.txt
pytest
DEMO_MODE=true uvicorn app.main:app --reload --port 8080
```

```
index.py          Vercel entrypoint (re-exports app.main:app)
app/
  main.py         routes, access key, /setup page
  config.py       settings from environment variables
  auth.py         Google sign-in sessions and who is a member/admin
  store.py        token storage: Supabase table or local folder
  google_auth.py  OAuth consent + stored refresh token
  gcal.py         Google Calendar
  gkeep.py        Google Keep via gkeepapi
  words.py        which list item or event a Swedish word means ("äggen" is "Ägg")
  weather.py      weather from Open-Meteo
  accounts.py     EuroBonus (from Gmail)
  trips.py        upcoming trips, from the calendars
  spotify.py      what's playing, search, speakers, volume
  dayplan.py      who drops off, picks up and works where
  dinners.py      dinner suggestions, via Claude
  assistant.py    voice commands: a sentence becomes checked actions, via Claude
  voicelog.py     the log of voice commands, and undo
  layout.py       how the tiles are arranged on each kind of screen
  cache.py        a small in-memory cache
  demo.py         sample data for DEMO_MODE
evals/            assistant evals: cases.json, run.py, score.py, from_log.py
public/           the dashboard page (plain HTML/CSS/JS, no build step): app.js, layout.js (the tiles), timers.js, music.js (the Spotify window),
                  night.js (the dark clock) and ambience.js (weather and holidays)
supabase/         migration for the storage table
scripts/          keep_master_token.py
tests/
```

## License

MIT, see [LICENSE](LICENSE).
