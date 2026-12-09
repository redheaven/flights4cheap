"""Server-side translations. Russian text is the key; the active language lives in a context variable."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date

LANGS = ("ru", "uk", "en")
_lang: ContextVar[str] = ContextVar("lang", default="ru")

MONTHS = {
    "ru": ["янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"],
    "uk": ["січ", "лют", "бер", "кві", "тра", "чер", "лип", "сер", "вер", "жов", "лис", "гру"],
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
}
WEEKDAYS = {
    "ru": ["пн", "вт", "ср", "чт", "пт", "сб", "вс"],
    "uk": ["пн", "вт", "ср", "чт", "пт", "сб", "нд"],
    "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
}
PLURALS = {
    "stop": {"ru": ("пересадка", "пересадки", "пересадок"), "uk": ("пересадка", "пересадки", "пересадок"), "en": ("stop", "stops")},
}

MESSAGES: dict[str, dict[str, str]] = {
    "uk": {
        # ground transfers
        "автобус Flixbus/Regiojet или поезд": "автобус Flixbus/Regiojet або потяг",
        "автобус или поезд через Будапешт": "автобус або потяг через Будапешт",
        "автобус Regiojet": "автобус Regiojet",
        "поезд или автобус": "потяг або автобус",
        "автобус": "автобус",
        "поезд": "потяг",
        "автобус или поезд": "автобус або потяг",
        "автобус/такси": "автобус/таксі",
        "поезд Amtrak или автобус": "потяг Amtrak або автобус",
        "автобус ADO": "автобус ADO",
        "автобус или поезд (оценка)": "автобус або потяг (оцінка)",
        # notifications
        "Telegram недоступен: {name}": "Telegram недоступний: {name}",
        "Telegram ответил {code}: {desc}": "Telegram відповів {code}: {desc}",
        "Откройте письмо в HTML-режиме, чтобы увидеть отчёт.": "Відкрийте лист у HTML-режимі, щоб побачити звіт.",
        "Email не отправлен: {err}": "Email не надіслано: {err}",
        "✅ <b>F4C</b> на связи. Ежедневный отчёт будет приходить сюда.": "✅ <b>F4C</b> на зв'язку. Щоденний звіт приходитиме сюди.",
        # API errors
        "Не задан TRAVELPAYOUTS_TOKEN. Добавь его в .env или включи DEMO_MODE=1.": "Не задано TRAVELPAYOUTS_TOKEN. Додай його в .env або увімкни DEMO_MODE=1.",
        "Подписка не найдена": "Підписку не знайдено",
        "Ни Telegram, ни email не настроены в .env": "Ні Telegram, ні email не налаштовані в .env",
        "Дата возврата раньше вылета": "Дата повернення раніше за виліт",
        "Ночей: от 1 до 7": "Ночей: від 1 до 7",
        "Выбери от одного до трёх направлений": "Обери від одного до трьох напрямків",
        "Лучшие даты считаются для туда-обратно": "Найкращі дати рахуються для туди-назад",
        "Отчёт не найден": "Звіт не знайдено",
        "Нет активных подписок": "Немає активних підписок",
        "Слишком широкий поиск: {n} запросов к API (лимит {limit}). Сократи окно дат или количество направлений.":
            "Занадто широкий пошук: {n} запитів до API (ліміт {limit}). Скороти вікно дат або кількість напрямків.",
        "Конец окна вылета раньше начала": "Кінець вікна вильоту раніше за початок",
        "Окно вылета больше года": "Вікно вильоту довше за рік",
        "Максимум ночей меньше минимума": "Максимум ночей менший за мінімум",
        "Дни недели: от 0 (пн) до 6 (вс)": "Дні тижня: від 0 (пн) до 6 (нд)",
        "SerpApi недоступен: {name}": "SerpApi недоступний: {name}",
        "SerpApi отклонил ключ (401). Проверь SERPAPI_KEY.": "SerpApi відхилив ключ (401). Перевір SERPAPI_KEY.",
        "SerpApi: закончились поиски на этот месяц или слишком часто (429).": "SerpApi: закінчилися пошуки на цей місяць або забагато запитів (429).",
        "Не задан SERPAPI_KEY: проверка рейсов через Google Flights недоступна.": "Не задано SERPAPI_KEY: перевірка рейсів через Google Flights недоступна.",
        "Не задан SERPAPI_KEY: поиск отелей недоступен.": "Не задано SERPAPI_KEY: пошук готелів недоступний.",
        "Travelpayouts недоступен: {name}": "Travelpayouts недоступний: {name}",
        "Travelpayouts отклонил токен (401). Проверь TRAVELPAYOUTS_TOKEN.": "Travelpayouts відхилив токен (401). Перевір TRAVELPAYOUTS_TOKEN.",
        "Travelpayouts: слишком много запросов (429), попробуй позже.": "Travelpayouts: забагато запитів (429), спробуй пізніше.",
        "Travelpayouts вернул {code}": "Travelpayouts повернув {code}",
        "неизвестная ошибка": "невідома помилка",
        # rules, visas, insights
        "Смена аэропорта: {a} → {b}": "Зміна аеропорту: {a} → {b}",
        "Отдельные билеты: при опоздании рейса пересадку никто не гарантирует": "Окремі квитки: якщо рейс запізниться, пересадку ніхто не гарантує",
        "Страна неизвестна, проверь правила": "Країна невідома, перевір правила",
        "Своя страна": "Своя країна",
        "Виза есть": "Віза є",
        "Виза есть. В США нет транзитной зоны: паспортный контроль и таможня на пересадке": "Віза є. У США немає транзитної зони: паспортний контроль і митниця на пересадці",
        "Безвиз": "Безвіз",
        "Безвиз (Шенген)": "Безвіз (Шенген)",
        "Нужна виза даже для транзита": "Потрібна віза навіть для транзиту",
        "Транзит: может понадобиться DATV; с визой США/Канады обычно есть исключение": "Транзит: може знадобитися DATV; з візою США/Канади зазвичай є виняток",
        "Обычно пускают с действующей визой США/Канады, проверь": "Зазвичай пускають з чинною візою США/Канади, перевір",
        "Проверь правила транзита": "Перевір правила транзиту",
        "Проверь правила въезда": "Перевір правила в'їзду",
        "Цена ниже обычной: хороший момент брать": "Ціна нижча за звичайну: гарний момент купувати",
        "Обычная цена для этого направления": "Звичайна ціна для цього напрямку",
        "Цена выше обычной: можно подождать": "Ціна вища за звичайну: можна почекати",
        "нет рейсов": "немає рейсів",
        # durations and stops
        "{h} ч {m} мин": "{h} год {m} хв",
        "{m} мин": "{m} хв",
        "без пересадок": "без пересадок",
        "🎯 {name}: {price} (цель {target})": "🎯 {name}: {price} (ціль {target})",
        "(цель {target})": "(ціль {target})",
        "Открыть подписку": "Відкрити підписку",
        "направление и {n} дн.; если в этот день вылета нет, Sunwing предложит ближайшие даты": "напрямок і {n} дн.; якщо цього дня вильоту немає, Sunwing запропонує найближчі дати",
        "Неизвестный аэропорт {code}": "Невідомий аеропорт {code}",
        "Вылет должен быть позже прилёта, но не больше чем через неделю": "Виліт має бути пізніше за приліт, але не більше ніж за тиждень",
        "через {via}, отдельные билеты": "через {via}, окремі квитки",
        # report
        "туда-обратно": "туди-назад",
        "в одну сторону": "в один бік",
        "{a}–{b} ноч.": "{a}–{b} ноч.",
        "{n} ноч.": "{n} ноч.",
        "Ничего не нашлось под эти фильтры.": "Нічого не знайшлося під ці фільтри.",
        "минимум": "мінімум",
        "{n} вар. под твои правила пересадок": "{n} вар. під твої правила пересадок",
        "В Google Flights нет вариантов под твои правила пересадок": "У Google Flights немає варіантів під твої правила пересадок",
        "Открыть полный отчёт →": "Відкрити повний звіт →",
        "Дешёвые билеты · {date}": "Дешеві квитки · {date}",
        "F4C · ежедневный отчёт": "F4C · щоденний звіт",
        "Самое дешёвое сегодня:": "Найдешевше сьогодні:",
        "вариантов": "варіантів",
        "падений цены": "падінь ціни",
        "подписок": "підписок",
        "пасс.": "пас.",
        "направлений": "напрямків",
        "новый минимум": "новий мінімум",
        "↓ {n}% за день": "↓ {n}% за день",
        "минимум был {a} · медиана {b}": "мінімум був {a} · медіана {b}",
        "с вчера": "з учора",
        "{total} за {n}": "{total} за {n}",
        "Купить": "Купити",
        "открыть": "відкрити",
        "Цены из кэша поисков Aviasales за последние дни, за одного взрослого. Перед покупкой цену нужно перепроверить.":
            "Ціни з кешу пошуків Aviasales за останні дні, за одного дорослого. Перед купівлею ціну треба перевірити.",
        "Сформировано {when}.": "Сформовано {when}.",
        "Открыть F4C": "Відкрити F4C",
        "✈️ Ты ездил по маршруту «{name}» ({when})? Запишу в статистику.": "✈️ Ти їздив маршрутом «{name}» ({when})? Запишу в статистику.",
        "Да, ездил": "Так, їздив",
        "Нет": "Ні",
        "✅ Записал в статистику. Хорошей дороги!": "✅ Записав у статистику. Гарної дороги!",
        "Понял, не считаю эту поездку.": "Зрозумів, цю поїздку не рахую.",
        "Маршрут не найден": "Маршрут не знайдено",
        "Город не найден": "Місто не знайдено",
        "Укажи, куда едем": "Вкажи, куди їдемо",
        "Слишком много вариантов для календаря: {n} поисков Google (лимит {limit}). Убери направление или длительность.": "Забагато варіантів для календаря: {n} пошуків Google (ліміт {limit}). Прибери напрямок або тривалість.",
        "Окно вылета для календаря: не больше 180 дней": "Вікно вильоту для календаря: не більше 180 днів",
        "Выбери длительность поездки": "Обери тривалість поїздки",
        "Безвиз, до {n} дней": "Безвіз, до {n} днів",
        "Виза по прилёту": "Віза після прильоту",
        "Въезд закрыт": "В'їзд закрито",
        "Нужно разрешение даже для транзита (ETA/ESTA)": "Потрібен дозвіл навіть для транзиту (ETA/ESTA)",
        "Нужно электронное разрешение (ETA/ESTA), оформляется онлайн": "Потрібен електронний дозвіл (ETA/ESTA), оформлюється онлайн",
        "Транзит без выхода из аэропорта обычно без визы; для выхода в город нужна электронная виза": "Транзит без виходу з аеропорту зазвичай без візи; щоб вийти в місто, потрібна електронна віза",
        "Нужна электронная виза, оформляется онлайн": "Потрібна електронна віза, оформлюється онлайн",
        "Транзит без выхода из аэропорта обычно без визы, проверь у авиакомпании; для выхода в город нужна виза": "Транзит без виходу з аеропорту зазвичай без візи, перевір в авіакомпанії; щоб вийти в місто, потрібна віза",
        "Нужна виза": "Потрібна віза",
        "Неизвестный часовой пояс": "Невідомий часовий пояс",
        "Дневной лимит проверок Google исчерпан ({n}). Завтра снова можно.": "Денний ліміт перевірок Google вичерпано ({n}). Завтра знову можна.",
        "Telegram-бот не настроен": "Telegram-бот не налаштований",
        "Аккаунт отключён": "Акаунт вимкнено",
        "Вход не удался, попробуй ещё раз": "Вхід не вдався, спробуй ще раз",
        "Вход отменён": "Вхід скасовано",
        "Двухфакторная защита уже включена": "Двофакторний захист уже увімкнено",
        "Неверный email или пароль": "Невірний email або пароль",
        "Неверный код": "Невірний код",
        "Нельзя отключить самого себя": "Не можна вимкнути самого себе",
        "Нужно войти": "Потрібно увійти",
        "Нужна картинка PNG, JPEG или WebP до 300 КБ": "Потрібна картинка PNG, JPEG або WebP до 300 КБ",
        "Пароль должен быть не короче {n} символов": "Пароль має бути не коротшим за {n} символів",
        "Подключи Telegram или включи email в профиле": "Підключи Telegram або увімкни email у профілі",
        "Приглашение недействительно или уже использовано": "Запрошення недійсне або вже використане",
        "Проверь email": "Перевір email",
        "Регистрация только по приглашению": "Реєстрація лише за запрошенням",
        "Сессия истекла, войди заново": "Сесія закінчилася, увійди знову",
        "Слишком много попыток. Подожди 15 минут.": "Забагато спроб. Зачекай 15 хвилин.",
        "Ссылка устарела. Открой профиль F4C и нажми «Подключить Telegram» ещё раз.": "Посилання застаріло. Відкрий профіль F4C і натисни «Підключити Telegram» ще раз.",
        "Текущий пароль неверный": "Поточний пароль невірний",
        "Только для админа": "Лише для адміна",
        "Это единственный способ входа. Сначала задай пароль.": "Це єдиний спосіб входу. Спочатку задай пароль.",
        "Этот email уже зарегистрирован": "Цей email уже зареєстровано",
        "Этот аккаунт уже привязан к другому пользователю": "Цей акаунт уже прив'язано до іншого користувача",
        "Этот способ входа не настроен": "Цей спосіб входу не налаштовано",
        "тур": "тур",
        "перелёт {f} + отель {h} на человека": "переліт {f} + готель {h} на людину",
    },
    "en": {
        "автобус Flixbus/Regiojet или поезд": "Flixbus/Regiojet bus or train",
        "автобус или поезд через Будапешт": "bus or train via Budapest",
        "автобус Regiojet": "Regiojet bus",
        "поезд или автобус": "train or bus",
        "автобус": "bus",
        "поезд": "train",
        "автобус или поезд": "bus or train",
        "автобус/такси": "bus/taxi",
        "поезд Amtrak или автобус": "Amtrak train or bus",
        "автобус ADO": "ADO bus",
        "автобус или поезд (оценка)": "bus or train (estimate)",
        "Telegram недоступен: {name}": "Telegram unreachable: {name}",
        "Telegram ответил {code}: {desc}": "Telegram returned {code}: {desc}",
        "Откройте письмо в HTML-режиме, чтобы увидеть отчёт.": "Open this email in HTML mode to see the report.",
        "Email не отправлен: {err}": "Email not sent: {err}",
        "✅ <b>F4C</b> на связи. Ежедневный отчёт будет приходить сюда.": "✅ <b>F4C</b> is connected. The daily report will arrive here.",
        "Не задан TRAVELPAYOUTS_TOKEN. Добавь его в .env или включи DEMO_MODE=1.": "TRAVELPAYOUTS_TOKEN is not set. Add it to .env or set DEMO_MODE=1.",
        "Подписка не найдена": "Watch not found",
        "Ни Telegram, ни email не настроены в .env": "Neither Telegram nor email is configured in .env",
        "Дата возврата раньше вылета": "Return date is before departure",
        "Ночей: от 1 до 7": "Nights: 1 to 7",
        "Выбери от одного до трёх направлений": "Pick one to three destinations",
        "Лучшие даты считаются для туда-обратно": "Best dates work for round trips only",
        "Отчёт не найден": "Report not found",
        "Нет активных подписок": "No active watches",
        "Слишком широкий поиск: {n} запросов к API (лимит {limit}). Сократи окно дат или количество направлений.":
            "Search too broad: {n} API requests (limit {limit}). Narrow the dates or destinations.",
        "Конец окна вылета раньше начала": "Departure window ends before it starts",
        "Окно вылета больше года": "Departure window is longer than a year",
        "Максимум ночей меньше минимума": "Max nights is less than min nights",
        "Дни недели: от 0 (пн) до 6 (вс)": "Weekdays are 0 (Mon) to 6 (Sun)",
        "SerpApi недоступен: {name}": "SerpApi unreachable: {name}",
        "SerpApi отклонил ключ (401). Проверь SERPAPI_KEY.": "SerpApi rejected the key (401). Check SERPAPI_KEY.",
        "SerpApi: закончились поиски на этот месяц или слишком часто (429).": "SerpApi: out of monthly searches or too many requests (429).",
        "Не задан SERPAPI_KEY: проверка рейсов через Google Flights недоступна.": "SERPAPI_KEY is not set: Google Flights checks are unavailable.",
        "Не задан SERPAPI_KEY: поиск отелей недоступен.": "SERPAPI_KEY is not set: hotel search is unavailable.",
        "Travelpayouts недоступен: {name}": "Travelpayouts unreachable: {name}",
        "Travelpayouts отклонил токен (401). Проверь TRAVELPAYOUTS_TOKEN.": "Travelpayouts rejected the token (401). Check TRAVELPAYOUTS_TOKEN.",
        "Travelpayouts: слишком много запросов (429), попробуй позже.": "Travelpayouts: too many requests (429), try later.",
        "Travelpayouts вернул {code}": "Travelpayouts returned {code}",
        "неизвестная ошибка": "unknown error",
        "Смена аэропорта: {a} → {b}": "Airport change: {a} → {b}",
        "Отдельные билеты: при опоздании рейса пересадку никто не гарантирует": "Separate tickets: if a flight is late, nobody guarantees the connection",
        "Страна неизвестна, проверь правила": "Unknown country, check the rules",
        "Своя страна": "Home country",
        "Виза есть": "You have a visa",
        "Виза есть. В США нет транзитной зоны: паспортный контроль и таможня на пересадке": "You have a visa. The US has no airside transit: passport control and customs at the connection",
        "Безвиз": "Visa-free",
        "Безвиз (Шенген)": "Visa-free (Schengen)",
        "Нужна виза даже для транзита": "Visa needed even for transit",
        "Транзит: может понадобиться DATV; с визой США/Канады обычно есть исключение": "Transit may need a DATV; a valid US/Canadian visa usually exempts you",
        "Обычно пускают с действующей визой США/Канады, проверь": "Usually admits holders of a valid US/Canadian visa, check",
        "Проверь правила транзита": "Check transit rules",
        "Проверь правила въезда": "Check entry rules",
        "Цена ниже обычной: хороший момент брать": "Price is lower than usual: a good time to buy",
        "Обычная цена для этого направления": "Typical price for this route",
        "Цена выше обычной: можно подождать": "Price is higher than usual: consider waiting",
        "нет рейсов": "no flights",
        "{h} ч {m} мин": "{h}h {m}m",
        "{m} мин": "{m}m",
        "без пересадок": "nonstop",
        "🎯 {name}: {price} (цель {target})": "🎯 {name}: {price} (target {target})",
        "(цель {target})": "(target {target})",
        "Открыть подписку": "Open the watch",
        "направление и {n} дн.; если в этот день вылета нет, Sunwing предложит ближайшие даты": "destination and {n} days; if nothing leaves that day, Sunwing offers the nearest dates",
        "Неизвестный аэропорт {code}": "Unknown airport {code}",
        "Вылет должен быть позже прилёта, но не больше чем через неделю": "Departure must be after arrival and within a week",
        "через {via}, отдельные билеты": "via {via}, separate tickets",
        "туда-обратно": "round trip",
        "в одну сторону": "one way",
        "{a}–{b} ноч.": "{a}–{b} nights",
        "{n} ноч.": "{n} nights",
        "Ничего не нашлось под эти фильтры.": "Nothing matches these filters.",
        "минимум": "new low",
        "{n} вар. под твои правила пересадок": "{n} options match your layover rules",
        "В Google Flights нет вариантов под твои правила пересадок": "No Google Flights options match your layover rules",
        "Открыть полный отчёт →": "Open the full report →",
        "Дешёвые билеты · {date}": "Cheap flights · {date}",
        "F4C · ежедневный отчёт": "F4C · daily report",
        "Самое дешёвое сегодня:": "Cheapest today:",
        "вариантов": "options",
        "падений цены": "price drops",
        "подписок": "watches",
        "пасс.": "pax",
        "направлений": "destinations",
        "новый минимум": "new low",
        "↓ {n}% за день": "↓ {n}% today",
        "минимум был {a} · медиана {b}": "low was {a} · median {b}",
        "с вчера": "since yesterday",
        "{total} за {n}": "{total} for {n}",
        "Купить": "Buy",
        "открыть": "open",
        "Цены из кэша поисков Aviasales за последние дни, за одного взрослого. Перед покупкой цену нужно перепроверить.":
            "Prices come from the Aviasales search cache over the last few days, per adult. Re-check the price before buying.",
        "Сформировано {when}.": "Generated {when}.",
        "Открыть F4C": "Open F4C",
        "✈️ Ты ездил по маршруту «{name}» ({when})? Запишу в статистику.": "✈️ Did you take the trip “{name}” ({when})? I'll add it to your stats.",
        "Да, ездил": "Yes, I went",
        "Нет": "No",
        "✅ Записал в статистику. Хорошей дороги!": "✅ Added to your stats. Safe travels!",
        "Понял, не считаю эту поездку.": "Got it, this trip won't count.",
        "Маршрут не найден": "Route not found",
        "Город не найден": "City not found",
        "Укажи, куда едем": "Say where you are going",
        "Слишком много вариантов для календаря: {n} поисков Google (лимит {limit}). Убери направление или длительность.": "Too many calendar variants: {n} Google searches (limit {limit}). Remove a destination or trip length.",
        "Окно вылета для календаря: не больше 180 дней": "Calendar departure window: 180 days at most",
        "Выбери длительность поездки": "Pick a trip length",
        "Безвиз, до {n} дней": "Visa-free, up to {n} days",
        "Виза по прилёту": "Visa on arrival",
        "Въезд закрыт": "Entry not allowed",
        "Нужно разрешение даже для транзита (ETA/ESTA)": "Authorisation needed even for transit (ETA/ESTA)",
        "Нужно электронное разрешение (ETA/ESTA), оформляется онлайн": "Electronic authorisation (ETA/ESTA) needed, apply online",
        "Транзит без выхода из аэропорта обычно без визы; для выхода в город нужна электронная виза": "Airside transit is usually visa-free; leaving the airport needs an e-visa",
        "Нужна электронная виза, оформляется онлайн": "e-Visa needed, apply online",
        "Транзит без выхода из аэропорта обычно без визы, проверь у авиакомпании; для выхода в город нужна виза": "Airside transit is usually visa-free, check with the airline; leaving the airport needs a visa",
        "Нужна виза": "Visa required",
        "Неизвестный часовой пояс": "Unknown time zone",
        "Дневной лимит проверок Google исчерпан ({n}). Завтра снова можно.": "Daily limit of Google checks reached ({n}). Try again tomorrow.",
        "Telegram-бот не настроен": "Telegram bot is not configured",
        "Аккаунт отключён": "Account is disabled",
        "Вход не удался, попробуй ещё раз": "Sign-in failed, please try again",
        "Вход отменён": "Sign-in cancelled",
        "Двухфакторная защита уже включена": "Two-factor protection is already on",
        "Неверный email или пароль": "Wrong email or password",
        "Неверный код": "Wrong code",
        "Нельзя отключить самого себя": "You can't disable yourself",
        "Нужно войти": "Please sign in",
        "Нужна картинка PNG, JPEG или WebP до 300 КБ": "Please use a PNG, JPEG or WebP image up to 300 KB",
        "Пароль должен быть не короче {n} символов": "Password must be at least {n} characters",
        "Подключи Telegram или включи email в профиле": "Connect Telegram or turn on email in your profile",
        "Приглашение недействительно или уже использовано": "The invite is invalid or already used",
        "Проверь email": "Check the email address",
        "Регистрация только по приглашению": "Sign-up is by invite only",
        "Сессия истекла, войди заново": "Session expired, please sign in again",
        "Слишком много попыток. Подожди 15 минут.": "Too many attempts. Wait 15 minutes.",
        "Ссылка устарела. Открой профиль F4C и нажми «Подключить Telegram» ещё раз.": "This link has expired. Open your F4C profile and press “Connect Telegram” again.",
        "Текущий пароль неверный": "Current password is wrong",
        "Только для админа": "Admins only",
        "Это единственный способ входа. Сначала задай пароль.": "This is your only way to sign in. Set a password first.",
        "Этот email уже зарегистрирован": "This email is already registered",
        "Этот аккаунт уже привязан к другому пользователю": "This account is already linked to another user",
        "Этот способ входа не настроен": "This sign-in method is not configured",
        "тур": "package",
        "перелёт {f} + отель {h} на человека": "flight {f} + hotel {h} per person",
    },
}


def get_lang() -> str:
    return _lang.get()


def set_lang(lang: str):
    return _lang.set(lang if lang in LANGS else "ru")


@contextmanager
def using(lang: str):
    token = set_lang(lang)
    try:
        yield
    finally:
        _lang.reset(token)


def tr(text: str, **kw) -> str:
    s = MESSAGES.get(get_lang(), {}).get(text, text)
    return s.format(**kw) if kw else s


def plural(n: int, key: str) -> str:
    forms = PLURALS[key][get_lang()]
    if len(forms) == 2:
        return forms[0] if n == 1 else forms[1]
    a, b = abs(n) % 100, abs(n) % 10
    return forms[2] if 10 < a < 20 else forms[0] if b == 1 else forms[1] if 1 < b < 5 else forms[2]


def month(d: date) -> str:
    return MONTHS[get_lang()][d.month - 1]


def weekday(d: date) -> str:
    return WEEKDAYS[get_lang()][d.weekday()]


def day_month(d: date) -> str:
    return f"{month(d)} {d.day}" if get_lang() == "en" else f"{d.day} {month(d)}"
