import pytest
from datetime import timedelta
from decimal import Decimal
from django.utils import timezone
from rest_framework import status

from rentals.models import Car, Rental
from rewards.models import CustomerRewardAccount, RewardTransaction
from rewards.services import RewardLedgerService


@pytest.fixture
def active_rental():
    """Fixture local para locação ativa de 8 dias para cálculo de retorno."""
    car = Car.objects.create(
        brand="Audi",
        model="Q3",
        year=2024,
        daily_rate=Decimal("600.00"),
        available=False,
    )
    now = timezone.now()
    return Rental.objects.create(
        car=car,
        customer_name="Joao Silva",
        customer_email="joao@example.com",
        start_date=now,
        end_date=now + timedelta(days=8),
        total_cost=Decimal("4800.00"),
        returned=False,
    )


@pytest.mark.django_db
def test_return_rental_creates_earned_transaction_and_updates_snapshot(api_client, active_rental):
    response = api_client.post(f"/api/rentals/{active_rental.id}/return/")

    assert response.status_code == status.HTTP_200_OK

    account = CustomerRewardAccount.objects.get(customer_email="joao@example.com")
    assert account.total_points == 235
    assert account.lifetime_points_earned == 235
    assert account.lifetime_points_redeemed == 0

    transaction = RewardTransaction.objects.get(
        account=account,
        rental=active_rental,
        transaction_type=RewardTransaction.Type.EARNED,
    )
    assert transaction.points == 235


@pytest.mark.django_db
def test_grant_points_is_idempotent_for_same_rental(active_rental):
    active_rental.returned = True
    active_rental.actual_return_date = active_rental.end_date
    active_rental.save(update_fields=["returned", "actual_return_date"])

    first_tx, created_first = RewardLedgerService.grant_points_for_rental_return(active_rental)
    second_tx, created_second = RewardLedgerService.grant_points_for_rental_return(active_rental)

    assert created_first is True
    assert created_second is False
    assert first_tx.id == second_tx.id
    assert RewardTransaction.objects.filter(
        rental=active_rental,
        transaction_type=RewardTransaction.Type.EARNED,
    ).count() == 1

    account = CustomerRewardAccount.objects.get(customer_email="joao@example.com")
    assert account.total_points == 235
