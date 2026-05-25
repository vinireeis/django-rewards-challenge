import pytest
from decimal import Decimal
from django.utils import timezone
from rest_framework import status

from rentals.models import Rental
from rewards.models import RewardTransaction


@pytest.mark.django_db
def test_redemption_fails_for_non_existent_customer(api_client, sample_rental):
    response = api_client.post("/api/rewards/redemptions/", {
        "rental_id": sample_rental.id,
        "customer_email": "naoexiste@example.com",
        "points_to_redeem": 100
    }, format="json")
    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_redemption_fails_for_non_existent_rental(api_client, sample_reward_account):
    response = api_client.post("/api/rewards/redemptions/", {
        "rental_id": 9999,
        "customer_email": sample_reward_account.customer_email,
        "points_to_redeem": 100
    }, format="json")
    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_redemption_fails_if_rental_does_not_belong_to_customer(api_client, sample_car, sample_reward_account):
    other_rental = Rental.objects.create(
        car=sample_car,
        customer_name="Outro",
        customer_email="outro@example.com",
        start_date=timezone.now(),
        end_date=timezone.now() + timezone.timedelta(days=5),
        total_cost=Decimal("3000.00"),
        returned=False,
    )
    response = api_client.post("/api/rewards/redemptions/", {
        "rental_id": other_rental.id,
        "customer_email": sample_reward_account.customer_email,
        "points_to_redeem": 100
    }, format="json")
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "error" in response.data


@pytest.mark.django_db
def test_redemption_fails_for_less_than_minimum_points(api_client, sample_rental, sample_reward_account):
    response = api_client.post("/api/rewards/redemptions/", {
        "rental_id": sample_rental.id,
        "customer_email": sample_reward_account.customer_email,
        "points_to_redeem": 50
    }, format="json")
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "error" in response.data


@pytest.mark.django_db
def test_redemption_fails_for_non_multiple_of_100(api_client, sample_rental, sample_reward_account):
    response = api_client.post("/api/rewards/redemptions/", {
        "rental_id": sample_rental.id,
        "customer_email": sample_reward_account.customer_email,
        "points_to_redeem": 150
    }, format="json")
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "error" in response.data


@pytest.mark.django_db
def test_redemption_fails_due_to_insufficient_points(api_client, sample_rental, sample_reward_account):
    response = api_client.post("/api/rewards/redemptions/", {
        "rental_id": sample_rental.id,
        "customer_email": sample_reward_account.customer_email,
        "points_to_redeem": 400
    }, format="json")
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "error" in response.data


@pytest.mark.django_db
def test_redemption_succeeds_and_updates_account_and_ledger(api_client, sample_rental, sample_reward_account):
    response = api_client.post("/api/rewards/redemptions/", {
        "rental_id": sample_rental.id,
        "customer_email": sample_reward_account.customer_email,
        "points_to_redeem": 200
    }, format="json")
    assert response.status_code == status.HTTP_200_OK

    assert float(response.data["discount_applied"]) == 100.0
    assert response.data["points_redeemed"] == 200

    sample_reward_account.refresh_from_db()
    assert sample_reward_account.total_points == 150
    assert sample_reward_account.lifetime_points_redeemed == 300

    tx = RewardTransaction.objects.get(
        account=sample_reward_account,
        rental=sample_rental,
        transaction_type=RewardTransaction.Type.REDEEMED,
    )
    assert tx.points == -200
    assert tx.reason == f"Desconto na locacao #{sample_rental.id}"


@pytest.mark.django_db
def test_redemption_fails_with_empty_body(api_client):
    response = api_client.post("/api/rewards/redemptions/", {}, format="json")
    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_redemption_fails_with_zero_points(api_client, sample_rental, sample_reward_account):
    response = api_client.post("/api/rewards/redemptions/", {
        "rental_id": sample_rental.id,
        "customer_email": sample_reward_account.customer_email,
        "points_to_redeem": 0,
    }, format="json")
    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_redemption_fails_with_negative_points(api_client, sample_rental, sample_reward_account):
    response = api_client.post("/api/rewards/redemptions/", {
        "rental_id": sample_rental.id,
        "customer_email": sample_reward_account.customer_email,
        "points_to_redeem": -100,
    }, format="json")
    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_redemption_fails_without_rental_id(api_client, sample_reward_account):
    response = api_client.post("/api/rewards/redemptions/", {
        "customer_email": sample_reward_account.customer_email,
        "points_to_redeem": 100,
    }, format="json")
    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_redemption_fails_with_invalid_email(api_client, sample_rental):
    response = api_client.post("/api/rewards/redemptions/", {
        "rental_id": sample_rental.id,
        "customer_email": "nao-e-email",
        "points_to_redeem": 100,
    }, format="json")
    assert response.status_code == status.HTTP_400_BAD_REQUEST
