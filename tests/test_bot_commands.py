import asyncio
from datetime import date, datetime
from types import SimpleNamespace

from app.bot_commands import parse_find, search_link
from app.db import Database, Repository
from app.models import Offer, Profile, SearchParams, WatchIn
from app.telegram_bot import TelegramBot

TODAY = date(2026, 12, 9)


def test_find_takes_a_city_and_one_or_two_dates():
    r = parse_find("/find Гданьск 10.01-17.01", TODAY)
    assert (r.place, r.depart, r.ret) == ("Гданьск", date(2027, 1, 10), date(2027, 1, 17))  # next January
    r = parse_find("/найди Los Angeles 23.12", TODAY)
    assert (r.place, r.depart, r.ret) == ("Los Angeles", date(2026, 12, 23), None)
    r = parse_find("/find Lisbon 28.12 – 04.01", TODAY)
    assert r.ret == date(2027, 1, 4)  # the return rolls into the next year after the departure
    assert parse_find("/find 10.01", TODAY) is None and parse_find("/find Gdansk", TODAY) is None
    assert parse_find("/find Gdansk 31.02", TODAY) is None


def test_link_opens_the_search_prefilled():
    r = parse_find("/find Gdansk 10.01-17.01", TODAY)
    assert search_link("https://f4c.example.com/", "TRD", "GDN", r) == \
        "https://f4c.example.com/#/search?from=TRD&to=GDN&d=2027-01-10&r=2027-01-17"


def _bot(places):
    repo = Repository(Database(":memory:"))
    uid = repo.db.run("INSERT INTO users(email, created_at, is_admin) VALUES ('m@x', '2026-01-01', 0)").lastrowid
    repo.save_profile(uid, Profile(home="BTS", currency="eur", telegram_chat_id="555", carry_on_bags=0))
    auth = SimpleNamespace(get=lambda i: SimpleNamespace(id=i, is_admin=False, disabled=False))
    bot = TelegramBot("TOKEN", None, auth, repo, places)
    sent = []

    async def call(method, **params):
        sent.append((method, params))
        return {}
    bot._call = call
    return bot, repo, uid, sent


def test_find_replies_with_prices_and_a_link(places):
    bot, repo, uid, sent = _bot(places)

    class Flights:
        async def search(self, p: SearchParams):
            assert p.origins == ["BTS"] and p.destinations == ["VIE"] and p.bags == "none"
            return [Offer(origin="BTS", destination="VIE", depart_at=datetime(2027, 1, 10, 7), return_at=None,
                          price=29, currency="eur", destination_airport="VIE")]
    bot.flights, bot.public_url = Flights(), "https://f4c.example.com"
    asyncio.run(bot.handle_command("555", "/find Vienna 10.01"))
    text = [p["text"] for m, p in sent if m == "sendMessage"][-1]
    assert "€29" in text and "#/search?from=BTS&amp;to=VIE&amp;d=2027-01-10" in text


def test_unknown_chat_is_told_to_link_first(places):
    bot, repo, uid, sent = _bot(places)
    asyncio.run(bot.handle_command("999", "/watches"))
    assert "Подключить Telegram" in sent[-1][1]["text"]


def test_watches_can_be_paused_from_the_chat(places):
    bot, repo, uid, sent = _bot(places)
    w = repo.create_watch(uid, WatchIn(name="Vienna"))
    asyncio.run(bot.handle_command("555", "/watches"))
    buttons = sent[-1][1]["reply_markup"]["inline_keyboard"]
    assert buttons[0][0]["callback_data"] == f"w:{w.id}:t"
    asyncio.run(bot.handle({"callback_query": {"id": "1", "data": f"w:{w.id}:t",
                                               "message": {"chat": {"id": 555}, "message_id": 7}}}))
    assert repo.get_watch(w.id, uid).active is False
    # Somebody else's chat can't touch it.
    asyncio.run(bot.handle({"callback_query": {"id": "2", "data": f"w:{w.id}:t", "message": {"chat": {"id": 1}, "message_id": 7}}}))
    assert repo.get_watch(w.id, uid).active is False
