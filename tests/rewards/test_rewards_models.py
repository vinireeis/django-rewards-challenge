import pytest
from django.db import IntegrityError
from django.db.models.deletion import ProtectedError

from rewards.models import CustomerRewardAccount, RewardTransaction


@pytest.mark.django_db
def test_creates_reward_account_with_default_snapshot_values():
    account = CustomerRewardAccount.objects.create(customer_email="joao@example.com")

    assert account.total_points == 0
    assert account.lifetime_points_earned == 0
    assert account.lifetime_points_redeemed == 0
    assert account.tier == CustomerRewardAccount.Tier.BRONZE


@pytest.mark.django_db
def test_creates_reward_transaction_linked_to_rental(sample_rental):
    account = CustomerRewardAccount.objects.create(customer_email="joao@example.com")

    transaction = RewardTransaction.objects.create(
        account=account,
        rental=sample_rental,
        transaction_type=RewardTransaction.Type.EARNED,
        points=235,
        reason="Locacao #1 - devolucao pontual",
    )

    assert transaction.account == account
    assert transaction.rental == sample_rental
    assert transaction.transaction_type == RewardTransaction.Type.EARNED
    assert transaction.points == 235


@pytest.mark.django_db
def test_prevents_duplicate_earned_transaction_for_same_rental(sample_rental):
    account = CustomerRewardAccount.objects.create(customer_email="joao@example.com")
    RewardTransaction.objects.create(
        account=account,
        rental=sample_rental,
        transaction_type=RewardTransaction.Type.EARNED,
        points=235,
        reason="Primeira concessao",
    )

    with pytest.raises(IntegrityError):
        RewardTransaction.objects.create(
            account=account,
            rental=sample_rental,
            transaction_type=RewardTransaction.Type.EARNED,
            points=235,
            reason="Concessao duplicada",
        )


@pytest.mark.django_db
def test_requires_rental_for_earned_transaction():
    account = CustomerRewardAccount.objects.create(customer_email="joao@example.com")

    with pytest.raises(IntegrityError):
        RewardTransaction.objects.create(
            account=account,
            rental=None,
            transaction_type=RewardTransaction.Type.EARNED,
            points=100,
            reason="Earned sem locacao",
        )


@pytest.mark.django_db
def test_prevents_deleting_rental_with_earned_transaction(sample_rental):
    account = CustomerRewardAccount.objects.create(customer_email="joao@example.com")
    RewardTransaction.objects.create(
        account=account,
        rental=sample_rental,
        transaction_type=RewardTransaction.Type.EARNED,
        points=235,
        reason="Concessao valida",
    )

    with pytest.raises(ProtectedError):
        sample_rental.delete()


@pytest.mark.django_db
def test_model_str_methods(sample_rental):
    account = CustomerRewardAccount.objects.create(
        customer_email="joao@example.com",
        total_points=350,
    )
    transaction = RewardTransaction.objects.create(
        account=account,
        rental=sample_rental,
        transaction_type=RewardTransaction.Type.EARNED,
        points=100,
        reason="Locacao #1",
    )

    assert str(account) == "joao@example.com (350)"
    assert str(transaction) == "joao@example.com earned 100"


@pytest.mark.django_db
def test_points_to_next_tier_for_gold_returns_zero():
    account = CustomerRewardAccount.objects.create(
        customer_email="joao@example.com",
        tier=CustomerRewardAccount.Tier.GOLD,
        lifetime_points_earned=1200,
    )
    assert account.points_to_next_tier == 0
