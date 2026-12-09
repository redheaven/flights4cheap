import asyncio
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

from app.alerts import PriceAlerts, should_alert
from app.db import Database, Repository
from app.models import Offer, SearchParams, WatchIn

NOW = datetime(2027, 1, 10, 12, tzinfo=timezone.utc)


def test_alert_once_per_drop():
    assert not should_alert(400, 350, None, NOW)            # above target
    assert should_alert(340, 350, None, NOW)                 # reached, first time
    assert not should_alert(338, 350, (340, NOW), NOW)       # same level, just told
    assert should_alert(325, 350, (340, NOW), NOW)           # fell another 3 %+
    assert should_alert(340, 350, (340, NOW - timedelta(hours=25)), NOW)  # a day later
    assert not should_alert(None, 350, None, NOW) and not should_alert(300, None, None, NOW)


def test_tick_messages_the_owner_once_and_respects_the_check_interval(places):
    repo = Repository(Database(":memory:"))
    uid = repo.db.run("INSERT INTO users(email, created_at, is_admin) VALUES ('a@x', '2026-01-01', 0)").lastrowid
    params = SearchParams(origins=["BTS"], destinations=["VIE"], trip_type="one_way",
                          depart_from=date(2027, 1, 20), depart_to=date(2027, 1, 30), currency="eur")
    w = repo.create_watch(uid, WatchIn(name="Vienna", params=params, target_price=50))
    searches, sent = [], []

    class Service:
        def __init__(self):
            self.places = places

        async def search(self, p):
            searches.append(p)
            return [Offer(origin="BTS", destination="VIE", depart_at=datetime(2027, 1, 22, 7), return_at=None,
                          price=45, currency="eur", destination_airport="VIE")]

    class Telegram:
        name = "telegram"

        async def send(self, report):
            sent.append(report.telegram[0])

    auth = SimpleNamespace(get=lambda i: SimpleNamespace(id=i, is_admin=False, disabled=False))
    alerts = PriceAlerts(Service(), repo, auth, lambda u, p: [Telegram()], "https://f4c.example.com")
    assert asyncio.run(alerts.tick(NOW)) == 1
    assert "Vienna" in sent[0] and f"/#/watches/{w.id}" in sent[0]
    assert asyncio.run(alerts.tick(NOW + timedelta(hours=1))) == 0 and len(searches) == 1  # not due yet
    assert asyncio.run(alerts.tick(NOW + timedelta(hours=4))) == 0 and len(searches) == 2  # checked, same price
    assert repo.last_alert(w.id)[0] == 45
