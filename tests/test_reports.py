from django.utils import timezone

from kegs import reports, services


def test_summary_counts_stale_kegs_and_frozen_money(manager, bar, make_keg):
    fresh = make_keg("1001", customer=bar, days_ago=3)
    stale = make_keg("1002", customer=bar, days_ago=reports.STALE_DAYS + 1)
    make_keg("1003")
    lost = make_keg("1004", customer=bar, days_ago=200)
    services.write_off(lost, manager)

    summary = reports.summary(timezone.now())

    assert summary.in_service == 3
    assert summary.at_warehouse == 1
    assert summary.at_customers == 2
    assert summary.stale == 1
    assert summary.stale_cost_rub == stale.cost_rub
    assert summary.deposits_held_rub == fresh.deposit_rub + stale.deposit_rub
    assert summary.lost_this_month == 1
    assert summary.loss_this_month_rub == lost.cost_rub - lost.deposit_rub


def test_customers_with_stats(bar, pub, make_keg):
    make_keg("1001", customer=bar, days_ago=40)
    make_keg("1002", customer=bar, days_ago=2)
    make_keg("1003", customer=pub, days_ago=5)

    stats = {c.name: c for c in reports.customers_with_stats(timezone.now())}

    assert stats[bar.name].held == 2
    assert stats[bar.name].stale == 1
    assert stats[pub.name].stale == 0
    assert list(stats) == [bar.name, pub.name]


def test_pickup_route_lists_only_kegs_due_for_pickup(bar, pub, make_keg):
    make_keg("1001", customer=bar, days_ago=reports.PICKUP_DAYS + 1)
    make_keg("1002", customer=bar, days_ago=reports.PICKUP_DAYS + 5)
    make_keg("1003", customer=bar, days_ago=1)
    make_keg("1004", customer=pub, days_ago=reports.PICKUP_DAYS + 30)

    route = reports.pickup_route(timezone.now())

    assert [stop.customer for stop in route] == [bar, pub]
    assert [k.number for k in route[0].kegs] == ["1002", "1001"]


def test_losses_by_month_and_customer(manager, bar, make_keg):
    for number in ("1001", "1002"):
        services.write_off(make_keg(number, customer=bar, days_ago=100), manager)
    now = timezone.now()

    months = list(reports.losses_by_month(now))
    customers = list(reports.losses_by_customer(now))

    assert months[0]["kegs"] == 2
    assert customers[0]["customer__name"] == bar.name
    assert customers[0]["loss_rub"] == months[0]["loss_rub"]
