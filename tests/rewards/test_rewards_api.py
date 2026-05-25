import pytest
from decimal import Decimal
from datetime import timedelta
from django.utils import timezone
from rest_framework import status

from rentals.models import Car, Rental
from rewards.models import CustomerRewardAccount, RewardTransaction
from rewards.services import RewardLedgerService


@pytest.mark.django_db
def test_returns_customer_rewards_with_all_expected_fields(api_client, sample_reward_account):
    response = api_client.get(f"/api/rewards/customer/{sample_reward_account.customer_email}/")

    assert response.status_code == status.HTTP_200_OK
    assert response.data["customer_email"] == sample_reward_account.customer_email
    assert response.data["total_points"] == 350
    assert response.data["tier"] == "silver"
    assert response.data["lifetime_points_earned"] == 450
    assert response.data["lifetime_points_redeemed"] == 100
    assert "points_to_next_tier" in response.data


@pytest.mark.django_db
def test_returns_zero_balance_for_new_customer(api_client):
    response = api_client.get("/api/rewards/customer/novo@example.com/")

    assert response.status_code == status.HTTP_200_OK
    assert response.data["customer_email"] == "novo@example.com"
    assert response.data["total_points"] == 0
    assert response.data["tier"] == "bronze"
    assert response.data["lifetime_points_earned"] == 0
    assert response.data["lifetime_points_redeemed"] == 0


@pytest.mark.django_db
def test_returns_customer_history_with_all_expected_fields(api_client, sample_reward_account, sample_rental):
    tx1 = RewardTransaction.objects.create(
        account=sample_reward_account,
        rental=sample_rental,
        transaction_type=RewardTransaction.Type.EARNED,
        points=75,
        reason="Locação #123 - locação de 5 dias com devolução pontual",
    )
    tx2 = RewardTransaction.objects.create(
        account=sample_reward_account,
        rental=None,
        transaction_type=RewardTransaction.Type.REDEEMED,
        points=-100,
        reason="Desconto na locação #124",
    )

    response = api_client.get(f"/api/rewards/customer/{sample_reward_account.customer_email}/history/")

    assert response.status_code == status.HTTP_200_OK
    assert response.data["customer_email"] == sample_reward_account.customer_email
    assert len(response.data["transactions"]) == 2

    t_first = response.data["transactions"][0]
    assert t_first["id"] == tx2.id
    assert t_first["type"] == "redeemed"
    assert t_first["points"] == -100
    assert t_first["reason"] == "Desconto na locação #124"
    assert t_first["rental_id"] is None
    assert "timestamp" in t_first

    t_second = response.data["transactions"][1]
    assert t_second["id"] == tx1.id
    assert t_second["type"] == "earned"
    assert t_second["points"] == 75
    assert t_second["reason"] == "Locação #123 - locação de 5 dias com devolução pontual"
    assert t_second["rental_id"] == sample_rental.id
    assert "timestamp" in t_second


@pytest.mark.django_db
def test_customer_tier_updates_automatically():
    account = CustomerRewardAccount.objects.create(customer_email="tier@example.com")
    assert account.tier == CustomerRewardAccount.Tier.BRONZE

    lux_car = Car.objects.create(
        brand="Porsche",
        model="911",
        year=2024,
        daily_rate=Decimal("1000.00"),
        available=False,
    )
    now = timezone.now()
    rental_silver = Rental.objects.create(
        car=lux_car,
        customer_name="Tier Tester",
        customer_email="tier@example.com",
        start_date=now,
        end_date=now + timedelta(days=20),
        total_cost=Decimal("20000.00"),
        returned=True,
        actual_return_date=now + timedelta(days=20),
    )

    RewardLedgerService.grant_points_for_rental_return(rental_silver)

    account.refresh_from_db()
    assert account.total_points == 575
    assert account.lifetime_points_earned == 575
    assert account.tier == CustomerRewardAccount.Tier.SILVER

    rental_gold = Rental.objects.create(
        car=lux_car,
        customer_name="Tier Tester",
        customer_email="tier@example.com",
        start_date=now,
        end_date=now + timedelta(days=20),
        total_cost=Decimal("20000.00"),
        returned=True,
        actual_return_date=now + timedelta(days=20),
    )
    RewardLedgerService.grant_points_for_rental_return(rental_gold)

    account.refresh_from_db()
    assert account.total_points == 1293
    assert account.tier == CustomerRewardAccount.Tier.GOLD


@pytest.mark.django_db
def test_history_filters_by_transaction_type(api_client, sample_reward_account, sample_rental):
    RewardTransaction.objects.create(
        account=sample_reward_account,
        rental=sample_rental,
        transaction_type=RewardTransaction.Type.EARNED,
        points=75,
        reason="Earned tx",
    )
    RewardTransaction.objects.create(
        account=sample_reward_account,
        rental=None,
        transaction_type=RewardTransaction.Type.REDEEMED,
        points=-100,
        reason="Redeemed tx",
    )

    response = api_client.get(
        f"/api/rewards/customer/{sample_reward_account.customer_email}/history/?type=earned"
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["total_count"] == 1
    assert response.data["transactions"][0]["type"] == "earned"


@pytest.mark.django_db
def test_history_orders_ascending_by_date(api_client, sample_reward_account, sample_rental):
    tx1 = RewardTransaction.objects.create(
        account=sample_reward_account,
        rental=sample_rental,
        transaction_type=RewardTransaction.Type.EARNED,
        points=50,
        reason="Primeira",
    )
    tx2 = RewardTransaction.objects.create(
        account=sample_reward_account,
        rental=None,
        transaction_type=RewardTransaction.Type.REDEEMED,
        points=-50,
        reason="Segunda",
    )

    response = api_client.get(
        f"/api/rewards/customer/{sample_reward_account.customer_email}/history/?order=asc"
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["transactions"][0]["id"] == tx1.id
    assert response.data["transactions"][1]["id"] == tx2.id


@pytest.mark.django_db
def test_history_paginates_results(api_client, sample_reward_account, sample_rental):
    RewardTransaction.objects.create(
        account=sample_reward_account,
        rental=sample_rental,
        transaction_type=RewardTransaction.Type.EARNED,
        points=50,
        reason="Tx 1",
    )
    RewardTransaction.objects.create(
        account=sample_reward_account,
        rental=None,
        transaction_type=RewardTransaction.Type.REDEEMED,
        points=-50,
        reason="Tx 2",
    )

    response = api_client.get(
        f"/api/rewards/customer/{sample_reward_account.customer_email}/history/?page=2&page_size=1"
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["total_count"] == 2
    assert response.data["page"] == 2
    assert response.data["page_size"] == 1
    assert len(response.data["transactions"]) == 1


@pytest.mark.django_db
def test_history_returns_empty_for_new_customer(api_client):
    response = api_client.get("/api/rewards/customer/novo@example.com/history/")

    assert response.status_code == status.HTTP_200_OK
    assert response.data["total_count"] == 0
    assert response.data["transactions"] == []


@pytest.mark.django_db
def test_history_pagination_falls_back_on_invalid_parameters(api_client, sample_reward_account, sample_rental):
    RewardTransaction.objects.create(
        account=sample_reward_account,
        rental=sample_rental,
        transaction_type=RewardTransaction.Type.EARNED,
        points=50,
        reason="Tx 1",
    )
    response = api_client.get(
        f"/api/rewards/customer/{sample_reward_account.customer_email}/history/?page=invalido&page_size=invalido"
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.data["page"] == 1
    assert response.data["page_size"] == 10


@pytest.mark.django_db
def test_export_history_succeeds_as_csv(api_client, sample_reward_account, sample_rental):
    RewardTransaction.objects.create(
        account=sample_reward_account,
        rental=sample_rental,
        transaction_type=RewardTransaction.Type.EARNED,
        points=50,
        reason="Primeira transacao",
    )
    response = api_client.get(
        f"/api/rewards/customer/{sample_reward_account.customer_email}/history/export/"
    )

    assert response.status_code == status.HTTP_200_OK
    assert response["Content-Type"] == "text/csv"
    assert "attachment" in response["Content-Disposition"]
    assert f"rewards_history_{sample_reward_account.customer_email}.csv" in response["Content-Disposition"]

    content = response.content.decode("utf-8")
    assert "ID,Tipo,Pontos,Motivo,ID Locacao,Data" in content
    assert "earned,50,Primeira transacao" in content


@pytest.mark.django_db
def test_export_history_fails_for_non_existent_customer(api_client):
    response = api_client.get(
        "/api/rewards/customer/inexistente@example.com/history/export/"
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert "error" in response.data
