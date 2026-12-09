# F4C · Flights 4 Cheap

[English](README.md) · [Русский](README.ru.md)

![Пошук](docs/search.jpg)

Пошук дешевих авіаквитків і турів, який розгортаєш у себе, для невеликої групи людей: родини, друзів, домашніх.
У кожного своє місто вильоту, часовий пояс, мова (українська, англійська, російська) і свій Telegram,
а щоранку приходить звіт із найкращими цінами на поїздки, за якими людина стежить.

## Можливості

- **Пошук** (знаєш куди): справжні рейси Google Flights на точні дати, туди й назад, поруч із лоукостерами і стиковками на ті самі дні; або, з гнучкими датами, календар цін на кожен день вильоту, до трьох варіантів тривалості.
- **Лоукостери**: ціни Ryanair і Wizz Air напряму від авіакомпаній, а також стиковки з двох лоукост-рейсів через третє місто (окремі квитки, пересадка від 3 до 24 годин; на картці посилання на купівлю кожного рейсу).
- **Куди полетіти** (не важливо куди): найдешевші напрямки за фільтрами з кешу недавніх пошуків і від лоукостерів, без запитів до Google. Можна вибрати аеропорт або місто цілком і додати сусідні аеропорти в радіусі N км.
- **Від дверей до дверей**: порівнює приліт у власний аеропорт міста і в більші сусідні разом зі справжніми поїздами й автобусами (Transitous) за ціною, часом і кількістю пересадок.
- **Тури**: переліт плюс готель all-inclusive.
- **Перевірка рейсів** через Google Flights: пересадки не коротші за мінімум із профілю, ціна з ручною поклажею, візові підказки.
- **Підписки і звіти**: щоденний звіт у Telegram або на пошту в місцевий час кожного користувача.
- **Статистика подорожей**: поїздки, країни й міста, де ти був, на карті світу з масштабуванням.
- **Вхід**: реєстрація лише за запрошенням; пароль із двофакторною автентифікацією (TOTP) або вхід через Google, GitHub і Discord.

![Статистика подорожей із картою світу](docs/stats.jpg)

Зроблено на FastAPI, SQLite і інтерфейсі на чистому JavaScript без залежностей. Працює в одному Docker-контейнері; вистачає Raspberry Pi.

## Перший запуск

Потрібні Docker із Compose і токен API [Travelpayouts](https://www.travelpayouts.com/) (безкоштовно).
SerpApi, Telegram, SMTP і OAuth необов'язкові; без них відповідні функції просто вимкнені.

```bash
cp .env.example .env            # заповни PUBLIC_URL та інше
./scripts/init-secrets.sh       # створює secrets/* і переносить туди токени з .env
# поклади кожен токен у свій файл у secrets/ (один рядок, без лапок)
docker compose up -d --build
docker compose logs f4c | grep invite   # посилання для реєстрації першого адміна
```

Щоб спробувати інтерфейс без жодних ключів, постав `DEMO_MODE=1` у `.env`: ціни й готелі будуть вигадані.

Секрети лежать у `secrets/` (права 600; на Linux належать uid 10001, користувачу контейнера). Контейнер бачить їх лише як файли `/run/secrets/<name>`, а не як змінні оточення.

| Файл | Що |
|---|---|
| `secrets/travelpayouts_token` | токен Travelpayouts |
| `secrets/serpapi_key` | ключ SerpApi (Google Flights і Hotels) |
| `secrets/telegram_bot_token` | токен бота від @BotFather |
| `secrets/smtp_password` | пароль SMTP (необов'язково) |
| `secrets/google_client_secret`, `github_client_secret`, `discord_client_secret` | секрети OAuth (необов'язково) |

Платні пошуки SerpApi обмежені на користувача на день (`SERPAPI_DAILY_LIMIT_PER_USER`); адмінів це не стосується.

## Вхід через Google, GitHub і Discord

Створи OAuth-застосунок у провайдера і вкажи redirect URI `https://<твій домен>/auth/<google|github|discord>/callback`.
Client ID впиши в `.env` (`GOOGLE_CLIENT_ID` тощо), а секрет поклади в `secrets/<provider>_client_secret`.
Кнопка входу з'явиться сама, коли задані обидва значення.

- Google: https://console.cloud.google.com/apis/credentials (тип «Web application»)
- GitHub: https://github.com/settings/developers → OAuth Apps
- Discord: https://discord.com/developers/applications → OAuth2

## Raspberry Pi

64-бітна ОС із Docker. Скопіюй папку (без `secrets/`), створи `.env`, запусти `./scripts/init-secrets.sh` (на Linux він попросить sudo, щоб віддати файли користувачу контейнера), потім `docker compose up -d --build`.
За зворотним проксі постав `F4C_BIND=127.0.0.1`, `TRUST_PROXY=1` і `PUBLIC_URL` з `https://`, щоб cookie входу були позначені як Secure, а OAuth-посилання вели куди треба.

## Тести

```bash
docker build --target test .
```

## Куди застосунок ходить у мережу

- `api.travelpayouts.com`: ціни й довідник міст
- `raw.githubusercontent.com`: візові правила Passport Index (MIT), раз на тиждень
- `serpapi.com`: Google Flights, Google Flights Calendar і Google Hotels
- `api.transitous.org`: розклади поїздів і автобусів для маршрутів від дверей до дверей (безкоштовний відкритий сервіс; кеш на добу)
- `services-api.ryanair.com`, `www.ryanair.com`: тарифи Ryanair (публічний JSON їхнього календаря цін; без ключа, кеш 6 годин)
- `be.wizzair.com`: розклад і ціни Wizz Air (API їхнього сайту; без ключа, по одному запиту з паузою в секунду, після відповіді 503 або 429 пауза 30 хвилин, кеш 6 годин)
- `infoservice.sunwingtravelgroup.com`: ідентифікатори напрямків Sunwing, щоб заповнювати посилання на їхню сторінку результатів (публічний список, який читає їхній пошук; кеш на тиждень)
- `api.frankfurter.dev`: курси ЄЦБ (безкоштовно, без ключа, кеш 12 годин)
- `api.telegram.org`: звіти й прив'язка чатів (long polling)
- `accounts.google.com`, `oauth2.googleapis.com`, `github.com`, `api.github.com`, `discord.com`: вхід через OAuth, якщо налаштований
- SMTP-сервер із `.env`, якщо увімкнена пошта
- `fonts.googleapis.com`: шрифт інтерфейсу (завантажує браузер)

## Застереження

F4C — особистий проєкт, не пов'язаний із жодною авіакомпанією чи туристичною компанією.
Ціни Ryanair і Wizz Air беруться з недокументованих запитів їхніх публічних сайтів, які можуть змінитися або зникнути будь-коли
і можуть підпадати під умови використання авіакомпаній. Застосунок навантажує їх не більше, ніж одна людина, що гортає сайт;
будь ласка, так і залиш. Ціни орієнтовні: остаточну ціну завжди перевіряй на сайті продавця.
Стиковки з самостійною пересадкою — це окремі квитки, тож затримка першого рейсу не захищає другий.

## Сторонні матеріали

- Прапори: шрифт Twemoji Country Flags із [country-flag-emoji-polyfill](https://github.com/talkjs/country-flag-emoji-polyfill) (код MIT). Графіка з [Twemoji](https://github.com/twitter/twemoji) © Twitter, Inc. та інших авторів, ліцензія [CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Карта світу: [Natural Earth](https://www.naturalearthdata.com/) 1:10m (суспільне надбання), спрощена `scripts/build_world.py`. Кордони України й Росії взяті з української версії Natural Earth (`ne_10m_admin_0_countries_ukr`): Крим — Україна. У довіднику міст Travelpayouts кримські міста записані кодом `KX`; застосунок вважає його Україною.
- Візові правила: [Passport Index data](https://github.com/imorte/passport-index-data), MIT.

## Ліцензія

[MIT](LICENSE)
