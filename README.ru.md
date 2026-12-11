# F4C · Flights 4 Cheap

[English](README.md) · [Українська](README.uk.md)

![Поиск](docs/search.jpg)

Дешёвые авиабилеты и туры для нескольких пользователей. У каждого свой город вылета, часовой пояс, язык (RU/UA/EN) и свой Telegram.

- **Поиск** (знаешь, куда): реальные рейсы Google Flights на точные даты, туда и обратно, рядом с лоукостерами и стыковками на те же дни; или, с гибкими датами, календарь цен на каждый день вылета, до трёх вариантов длительности.
- **Куда полететь** (не важно куда): самые дешёвые направления по фильтрам из кэша недавних поисков и от лоукостеров, без запросов к Google. Можно выбрать аэропорт или город целиком и добавить соседние аэропорты в радиусе N км.
- **Соседние аэропорты**: та же поездка из крупных или зарубежных аэропортов в пределах дня езды (Миннеаполис, Фарго из Виннипега), с дорогой и парковкой в итоговой цене.
- **Настоящая цена у лоукостеров**: выбери «без багажа», «ручная кладь» или «чемодан», и к ценам Ryanair, Wizz Air, easyJet, Flair, Spirit и Frontier добавится их типичный сбор.
- **Целевая цена**: подписка пришлёт сообщение, как только лучшая цена опустится до твоей; проверка каждые 3 часа без кредитов Google.
- **Разные города и выходные**: туда в один город, обратно из другого; или один переключатель для поездок с четверга/пятницы до воскресенья/понедельника.
- **Маршрут от двери до двери**: в город, посёлок или по адресу. Сравнивает прилёт в собственный и крупные соседние аэропорты с реальными поездами и автобусами (Transitous) по цене, времени и пересадкам.
- **Лоукостеры**: Ryanair и Wizz Air напрямую от авиакомпаний, плюс стыковки из двух лоукост-рейсов через третий город (отдельные билеты, пересадка от 3 до 24 часов; на карточке ссылка на покупку каждого рейса).
- **Туры**: перелёт плюс all-inclusive отель.
- **Жильё**: отели или целые квартиры и дома в городе на твои даты, сначала дешёвые, с подписью, с какого сайта цена (Booking.com, Expedia, Vrbo и другие; нажми, чтобы увидеть цены всех сайтов). Тот же поиск открывается на Airbnb, Booking.com, Expedia и Vrbo. Избранное жильё хранится с датами, включая объявления Airbnb, добавленные по ссылке и цене (у Airbnb нет открытого API).
- **Проверка рейсов** через Google Flights: пересадки не короче минимума из профиля, цена с ручной кладью, визовые подсказки.
- **Подписки и отчёты**: каждый получает утренний отчёт в своё местное время. Часовой пояс определяется по браузеру.
- **Вход**: регистрация только по приглашению. Пароль, двухфакторка (TOTP) и вход через Google, GitHub или Discord.

## Первый запуск

```bash
cp .env.example .env            # заполни PUBLIC_URL и остальное
./scripts/init-secrets.sh       # создаёт secrets/*, переносит туда токены из .env
# положи токены в файлы secrets/<name> (одна строка, без кавычек)
docker compose up -d --build
docker compose logs f4c | grep invite   # ссылка для регистрации первого админа
```

Секреты лежат в `secrets/` (права 600, на Linux принадлежат uid 10001). Внутри контейнера они видны только как файлы `/run/secrets/<name>`, а не как переменные окружения.

| Файл | Что |
|---|---|
| `secrets/travelpayouts_token` | токен Travelpayouts |
| `secrets/serpapi_key` | ключ SerpApi |
| `secrets/telegram_bot_token` | токен бота от @BotFather |
| `secrets/smtp_password` | пароль SMTP (необязательно) |
| `secrets/google_client_secret`, `github_client_secret`, `discord_client_secret` | секреты OAuth (необязательно) |

## Вход через Google, GitHub и Discord

Создай OAuth-приложение у провайдера и укажи redirect URI `https://f4c.example.com/auth/<google|github|discord>/callback`. Client ID впиши в `.env` (`GOOGLE_CLIENT_ID` и т.д.), а secret положи в `secrets/<provider>_client_secret`. Кнопка входа появится сама, когда настроены оба значения.

- Google: https://console.cloud.google.com/apis/credentials (тип «Web application»)
- GitHub: https://github.com/settings/developers → OAuth Apps
- Discord: https://discord.com/developers/applications → OAuth2

## Raspberry Pi

64-битная Ubuntu с Docker. Скопируй папку (без `secrets/`), создай `.env`, запусти `./scripts/init-secrets.sh`: на Linux он попросит sudo, чтобы отдать файлы пользователю контейнера. Затем `docker compose up -d --build`. В `.env` должно быть `PUBLIC_URL=https://f4c.example.com`, иначе cookie входа не будут помечены как Secure, а OAuth-ссылки будут вести не туда.

## Резервные копии

Раз в сутки приложение пишет сжатую копию базы в `./backups` на хосте (смонтирована как `/backups`) и хранит последние 14 (`BACKUP_KEEP`). Папку создаёт `scripts/init-secrets.sh` с владельцем-пользователем контейнера; если писать туда нельзя, копии идут в volume с данными, и в логе будет предупреждение. В админке видна последняя копия и есть кнопка «Сделать копию сейчас».

Восстановить: останови приложение, распакуй копию поверх базы и запусти снова:

```bash
docker compose stop f4c
gunzip -c backups/f4c-2027-01-10.db.gz > f4c.db
docker compose cp f4c.db f4c:/data/f4c.db && rm f4c.db
docker compose start f4c
```

## Тесты

```bash
docker build --target test .
```

## Куда приложение ходит в сеть

- `api.travelpayouts.com`: цены и справочник городов
- `raw.githubusercontent.com`: визовые правила Passport Index (MIT), раз в неделю
- `serpapi.com`: Google Flights, Google Flights Calendar и Google Hotels
- `api.transitous.org`: расписания поездов и автобусов для страницы «Маршрут» (бесплатный открытый сервис, ответы кэшируются на сутки)
- `services-api.ryanair.com`, `www.ryanair.com`: тарифы Ryanair (те же публичные JSON, что у их календаря цен; без ключа, кэш 6 часов, список аэропортов раз в неделю)
- `be.wizzair.com`: расписание и цены Wizz Air (публичный API их сайта; без ключа, по одному запросу с паузой в секунду, после ответа 503/429 Wizz не опрашивается 30 минут, кэш 6 часов; номер сборки в адресе API находится сам, когда старый перестаёт отвечать)
- `infoservice.sunwingtravelgroup.com`: идентификаторы направлений Sunwing, чтобы заполнять ссылки на их страницу результатов (публичный список, который читает их же поиск; кэш на неделю)
- `api.frankfurter.dev`: курсы ЕЦБ для пересчёта оценок наземных поездок и весов ранжирования в валюту пользователя (бесплатно, без ключа, кэш 12 часов). Сами цены билетов приходят уже в нужной валюте.
- `fcm.googleapis.com`, `updates.push.services.mozilla.com`, `web.push.apple.com` и подобные: push-уведомления, только на устройства, где их включили
- `api.telegram.org`: отчёты и привязка чатов (long polling)
- `accounts.google.com`, `oauth2.googleapis.com`, `github.com`, `api.github.com`, `discord.com`: вход через OAuth, если настроен
- SMTP-сервер из `.env`: если включена почта
- `fonts.googleapis.com`: шрифт интерфейса (загружает браузер)

## Сторонние материалы

- Флаги: шрифт Twemoji Country Flags из [country-flag-emoji-polyfill](https://github.com/talkjs/country-flag-emoji-polyfill) (код MIT). Графика из [Twemoji](https://github.com/twitter/twemoji) © Twitter, Inc. и других авторов, лицензия [CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Карта мира: [Natural Earth](https://www.naturalearthdata.com/) 1:10m (общественное достояние), упрощена `scripts/build_world.py`. Границы Украины и России взяты из украинской версии Natural Earth (`ne_10m_admin_0_countries_ukr`): Крым — Украина. В справочнике городов Travelpayouts Крым записан кодом `KX`; приложение считает его Украиной.
- Визовые правила: [Passport Index data](https://github.com/imorte/passport-index-data), MIT.

## Лицензия

[MIT](LICENSE)
