from decimal import Decimal

from django.db import IntegrityError
from django.db.models.deletion import ProtectedError
from django.test import TestCase

from rentals.models import Car, Rental
from rewards.models import CustomerRewardAccount, RewardTransaction


class TestRewardsModels(TestCase):
    def setUp(self):
        self.car = Car.objects.create(
            brand="Audi",
            model="Q3",
            year=2024,
            daily_rate=Decimal("600.00"),
            available=True,
        )
        self.rental = Rental.objects.create(
            car=self.car,
            customer_name="Joao Silva",
            customer_email="joao@example.com",
            start_date="2026-05-20T10:00:00Z",
            end_date="2026-05-28T10:00:00Z",
            total_cost=Decimal("4800.00"),
            returned=True,
        )

    def test_creates_reward_account_with_default_snapshot_values(self):
        account = CustomerRewardAccount.objects.create(customer_email="joao@example.com")

        self.assertEqual(account.total_points, 0)
        self.assertEqual(account.lifetime_points_earned, 0)
        self.assertEqual(account.lifetime_points_redeemed, 0)
        self.assertEqual(account.tier, CustomerRewardAccount.Tier.BRONZE)

    def test_creates_reward_transaction_linked_to_rental(self):
        account = CustomerRewardAccount.objects.create(customer_email="joao@example.com")

        transaction = RewardTransaction.objects.create(
            account=account,
            rental=self.rental,
            transaction_type=RewardTransaction.Type.EARNED,
            points=235,
            reason="Locacao #1 - devolucao pontual",
        )

        self.assertEqual(transaction.account, account)
        self.assertEqual(transaction.rental, self.rental)
        self.assertEqual(transaction.transaction_type, RewardTransaction.Type.EARNED)
        self.assertEqual(transaction.points, 235)

    def test_prevents_duplicate_earned_transaction_for_same_rental(self):
        account = CustomerRewardAccount.objects.create(customer_email="joao@example.com")
        RewardTransaction.objects.create(
            account=account,
            rental=self.rental,
            transaction_type=RewardTransaction.Type.EARNED,
            points=235,
            reason="Primeira concessao",
        )

        with self.assertRaises(IntegrityError):
            RewardTransaction.objects.create(
                account=account,
                rental=self.rental,
                transaction_type=RewardTransaction.Type.EARNED,
                points=235,
                reason="Concessao duplicada",
            )

    def test_requires_rental_for_earned_transaction(self):
        account = CustomerRewardAccount.objects.create(customer_email="joao@example.com")

        with self.assertRaises(IntegrityError):
            RewardTransaction.objects.create(
                account=account,
                rental=None,
                transaction_type=RewardTransaction.Type.EARNED,
                points=100,
                reason="Earned sem locacao",
            )

    def test_prevents_deleting_rental_with_earned_transaction(self):
        account = CustomerRewardAccount.objects.create(customer_email="joao@example.com")
        RewardTransaction.objects.create(
            account=account,
            rental=self.rental,
            transaction_type=RewardTransaction.Type.EARNED,
            points=235,
            reason="Concessao valida",
        )

        with self.assertRaises(ProtectedError):
            self.rental.delete()

    def test_model_str_methods(self):
        account = CustomerRewardAccount.objects.create(
            customer_email="joao@example.com",
            total_points=350,
        )
        transaction = RewardTransaction.objects.create(
            account=account,
            rental=self.rental,
            transaction_type=RewardTransaction.Type.EARNED,
            points=100,
            reason="Locacao #1",
        )

        self.assertEqual(str(account), "joao@example.com (350)")
        self.assertEqual(str(transaction), "joao@example.com earned 100")

    def test_points_to_next_tier_for_gold_returns_zero(self):
        account = CustomerRewardAccount.objects.create(
            customer_email="joao@example.com",
            tier=CustomerRewardAccount.Tier.GOLD,
            lifetime_points_earned=1200,
        )
        self.assertEqual(account.points_to_next_tier, 0)
