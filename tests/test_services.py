import pytest
from django.db import IntegrityError

from kegs import services
from kegs.models import Keg, Location, Movement, MovementKind


def test_ship_moves_keg_to_customer_and_records_deposit(driver, bar, make_keg):
    keg = make_keg("1001")

    movement = services.ship(keg, bar, driver)

    keg.refresh_from_db()
    assert keg.location == Location.CUSTOMER
    assert keg.customer == bar
    assert keg.since == movement.at
    assert movement.kind == MovementKind.SHIPPED
    assert movement.deposit_rub == keg.deposit_rub


def test_ship_refuses_keg_that_is_already_at_customer(driver, bar, pub, make_keg):
    keg = make_keg("1001", customer=bar)

    with pytest.raises(services.KegOperationError):
        services.ship(keg, pub, driver)

    keg.refresh_from_db()
    assert keg.customer == bar


def test_take_back_returns_keg_to_warehouse(driver, bar, make_keg):
    keg = make_keg("1001", customer=bar, days_ago=10)

    movement = services.take_back(keg, driver)

    keg.refresh_from_db()
    assert keg.location == Location.WAREHOUSE
    assert keg.customer is None
    assert movement.customer == bar


def test_take_back_refuses_keg_at_warehouse(driver, make_keg):
    with pytest.raises(services.KegOperationError):
        services.take_back(make_keg("1001"), driver)


def test_take_back_uses_current_state_not_stale_object(driver, bar, make_keg):
    keg = make_keg("1001", customer=bar)
    stale_copy = Keg.objects.get(pk=keg.pk)
    services.take_back(keg, driver)

    with pytest.raises(services.KegOperationError):
        services.take_back(stale_copy, driver)
    assert Movement.objects.count() == 1


def test_write_off_keeps_deposit_and_counts_loss(manager, bar, make_keg):
    keg = make_keg("1001", customer=bar, days_ago=120)

    movement = services.write_off(keg, manager)

    keg.refresh_from_db()
    assert keg.location == Location.LOST
    assert movement.deposit_rub == keg.deposit_rub
    assert movement.loss_rub == keg.cost_rub - keg.deposit_rub


def test_write_off_refuses_keg_at_warehouse(manager, make_keg):
    with pytest.raises(services.KegOperationError):
        services.write_off(make_keg("1001"), manager)


def test_record_visit_returns_and_ships_in_one_go(driver, bar, make_keg):
    make_keg("1001", customer=bar, days_ago=9)
    make_keg("1002", customer=bar, days_ago=9)
    make_keg("2001")

    result = services.record_visit(bar, ["2001"], ["1001", "1002"], driver)

    assert [k.number for k in result.returned] == ["1001", "1002"]
    assert [k.number for k in result.shipped] == ["2001"]
    assert set(bar.kegs.values_list("number", flat=True)) == {"2001"}


def test_record_visit_is_all_or_nothing(driver, bar, pub, make_keg):
    make_keg("1001", customer=bar)
    make_keg("1002", customer=pub)

    with pytest.raises(services.KegOperationError) as error:
        services.record_visit(bar, ["9999"], ["1001", "1002"], driver)

    problems = " ".join(error.value.problems)
    assert "9999" in problems
    assert "1002" in problems
    assert Movement.objects.count() == 0
    assert Keg.objects.get(number="1001").customer == bar


def test_record_visit_rejects_number_listed_twice(driver, bar, make_keg):
    make_keg("1001", customer=bar)

    with pytest.raises(services.KegOperationError, match="дважды"):
        services.record_visit(bar, ["1001"], ["1001"], driver)


def test_record_visit_needs_at_least_one_keg(driver, bar):
    with pytest.raises(services.KegOperationError):
        services.record_visit(bar, [], [], driver)


@pytest.mark.parametrize(
    ("text", "numbers"),
    [
        ("1001 1002", ["1001", "1002"]),
        ("1001,1002;\n№1003", ["1001", "1002", "1003"]),
        ("  ", []),
        ("#k-7", ["K-7"]),
    ],
)
def test_parse_numbers(text, numbers):
    assert services.parse_numbers(text) == numbers


def test_database_rejects_keg_at_customer_without_customer(make_keg):
    keg = make_keg("1001")
    keg.location = Location.CUSTOMER
    with pytest.raises(IntegrityError):
        keg.save()
