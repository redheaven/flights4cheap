# F4C · Flights 4 Cheap

[![CI](https://github.com/redheaven/flights4cheap/actions/workflows/ci.yml/badge.svg)](https://github.com/redheaven/flights4cheap/actions/workflows/ci.yml)

A self-hosted cheap flights and package tours finder for a small group of people: family, friends, a household.
Each person has their own home city, time zone, language (English, Ukrainian, Russian) and Telegram chat,
and gets a morning report with the best fares for the trips they watch.

[Українська](README.uk.md) · [Русский](README.ru.md)

![Search results](docs/search.jpg)

## Features

- **Search** (you know where): real Google Flights itineraries for exact dates, outbound then return, next to low-cost fares and self-transfers for the same days; or, with flexible dates, a price calendar for every departure day, up to three trip lengths at once.
- **Low-cost airlines**: Ryanair and Wizz Air fares straight from the airlines, plus self-transfer connections: two low-cost flights through a hub city, 3 to 24 hours apart, each booked as its own ticket.
- **Where to fly** (anywhere will do): the cheapest destinations for your filters, from the cache of recent searches and the low-cost airlines, with no Google queries. Pick one airport or a whole city, and add nearby airports within N km.
- **Nearby airports**: the same trip from bigger or cross-border airports within a day's drive (Minneapolis, Fargo from Winnipeg), with the drive and parking in the total.
- **Real low-cost price**: pick no bags, a cabin bag or a checked bag, and Ryanair, Wizz Air, easyJet, Flair, Spirit and Frontier fares include their typical fee.
- **Target price**: a watch can message you as soon as its best fare reaches your price, checked every 3 hours without Google credits.
- **Open jaw and weekends**: fly into one city and back from another; or one switch for Thursday/Friday to Sunday/Monday trips.
- **Door to door**: compares flying into the destination's own airport with bigger airports nearby plus real trains and buses (Transitous), by price, time and number of changes.
- **Tours**: flight plus an all-inclusive hotel.
- **Stays**: hotels or whole flats and houses in a city for your dates, cheapest first, each price labelled with the site it comes from (Booking.com, Expedia, Vrbo and others; tap for every site's price). The same search opens on Airbnb, Booking.com, Expedia and Vrbo. Keep favourites with their dates, including Airbnb listings added by link and price (Airbnb has no public API).
- **Flight check** through Google Flights: layovers no shorter than your minimum, price with carry-on, visa hints.
- **Watches and reports**: a daily report by Telegram or email at each person's local time.
- **Travel stats**: trips you took, countries and cities you visited, on a zoomable world map.
- **Sign-in**: invite-only registration; password with TOTP two-factor, or Google, GitHub and Discord.

![Travel stats with a world map](docs/stats.jpg)

Built with FastAPI, SQLite and a dependency-free JavaScript UI. Runs in one Docker container; a Raspberry Pi is enough.

## Getting started

You need Docker with Compose and a [Travelpayouts](https://www.travelpayouts.com/) API token (free).
SerpApi, Telegram, SMTP and OAuth are optional; without them those features stay off.

```bash
cp .env.example .env            # set PUBLIC_URL and the rest
./scripts/init-secrets.sh       # creates secrets/* and moves any tokens from .env there
# put each token in its file under secrets/ (one line, no quotes)
docker compose up -d --build
docker compose logs f4c | grep invite   # registration link for the first admin
```

To try the UI without any keys, set `DEMO_MODE=1` in `.env`: fares and hotels are made up.

Secrets live in `secrets/` (mode 600; on Linux owned by uid 10001, the container user). The container sees them only as files under `/run/secrets/<name>`, never as environment variables.

| File | What |
|---|---|
| `secrets/travelpayouts_token` | Travelpayouts API token |
| `secrets/serpapi_key` | SerpApi key (Google Flights and Hotels) |
| `secrets/telegram_bot_token` | bot token from @BotFather |
| `secrets/smtp_password` | SMTP password (optional) |
| `secrets/google_client_secret`, `github_client_secret`, `discord_client_secret` | OAuth secrets (optional) |

Paid SerpApi searches are capped per user per day (`SERPAPI_DAILY_LIMIT_PER_USER`); admins are not limited.

## Sign-in with Google, GitHub and Discord

Create an OAuth app with the provider and register the redirect URI `https://<your domain>/auth/<google|github|discord>/callback`.
Put the client ID in `.env` (`GOOGLE_CLIENT_ID` and so on) and the secret in `secrets/<provider>_client_secret`.
The sign-in button appears once both are set.

- Google: https://console.cloud.google.com/apis/credentials (type "Web application")
- GitHub: https://github.com/settings/developers → OAuth Apps
- Discord: https://discord.com/developers/applications → OAuth2

## Running on a Raspberry Pi

64-bit OS with Docker. Copy the folder (without `secrets/`), create `.env`, run `./scripts/init-secrets.sh` (on Linux it asks for sudo to hand the files to the container user), then `docker compose up -d --build`.
Behind a reverse proxy, set `F4C_BIND=127.0.0.1`, `TRUST_PROXY=1` and an `https://` `PUBLIC_URL`, so sign-in cookies are marked Secure and OAuth links point to the right place.

## Backups

Once a day the app writes a compressed copy of the database to `./backups` on the host (mounted at `/backups`), keeping the last 14 (`BACKUP_KEEP`). `scripts/init-secrets.sh` creates the folder owned by the container user; if it isn't writable, copies go to the data volume and the log says so. The admin page shows the latest copy and has a "Back up now" button.

To restore: stop the app, unpack a copy over the database and start again:

```bash
docker compose stop f4c
gunzip -c backups/f4c-2027-01-10.db.gz > f4c.db
docker compose cp f4c.db f4c:/data/f4c.db && rm f4c.db
docker compose start f4c
```

## Tests

```bash
docker build --target test .
```

## Network access

The app talks to these services:

- `api.travelpayouts.com`: fares and the city directory
- `raw.githubusercontent.com`: Passport Index visa rules (MIT), weekly
- `serpapi.com`: Google Flights, Google Flights Calendar and Google Hotels
- `api.transitous.org`: train and bus timetables for door-to-door routes (free open service; cached for a day)
- `services-api.ryanair.com`, `www.ryanair.com`: Ryanair fares (the public JSON behind their fare calendar; no key, cached 6 hours)
- `be.wizzair.com`: Wizz Air timetable and fares (their website's API; no key, one request at a time with a 1 s pause, backs off for 30 minutes after a 503 or 429, cached 6 hours)
- `infoservice.sunwingtravelgroup.com`: Sunwing's destination ids, to pre-fill links to their results page (public, the same list their search box reads; cached for a week)
- `api.frankfurter.dev`: ECB exchange rates (free, no key, cached 12 hours)
- `fcm.googleapis.com`, `updates.push.services.mozilla.com`, `web.push.apple.com` and similar: push notifications, only to devices that turned them on
- `api.telegram.org`: reports and chat linking (long polling)
- `accounts.google.com`, `oauth2.googleapis.com`, `github.com`, `api.github.com`, `discord.com`: OAuth sign-in, when configured
- the SMTP server from `.env`, when email is on
- `fonts.googleapis.com`: UI font (loaded by the browser)

## Disclaimer

F4C is a personal project, not affiliated with any airline or travel company.
Ryanair and Wizz Air fares come from undocumented endpoints of their public websites, which can change or disappear at any time
and may be subject to the airlines' terms of use. The app keeps the load to what one person browsing their sites would make;
please keep it that way. Prices are indicative: always check the final price on the seller's site.
Self-transfer connections are separate tickets, so a delayed first flight does not protect the second one.

## Third-party data

- Flags: Twemoji Country Flags font from [country-flag-emoji-polyfill](https://github.com/talkjs/country-flag-emoji-polyfill) (code MIT). Graphics from [Twemoji](https://github.com/twitter/twemoji) © Twitter, Inc. and other contributors, [CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- World map: [Natural Earth](https://www.naturalearthdata.com/) 1:10m (public domain), simplified by `scripts/build_world.py`. Ukraine and Russia borders come from Natural Earth's Ukrainian point of view (`ne_10m_admin_0_countries_ukr`): Crimea is Ukraine. The Travelpayouts directory files Crimean cities under the code `KX`; the app treats it as Ukraine.
- Visa rules: [Passport Index data](https://github.com/imorte/passport-index-data), MIT.

## License

[MIT](LICENSE)
