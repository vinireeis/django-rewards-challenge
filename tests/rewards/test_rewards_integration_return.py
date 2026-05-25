from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from rentals.models import Car, Rental
from rewards.models import CustomerRewardAccount, RewardTransaction
from rewards.services import RewardLedgerService


class TestRewardsIntegrationOnReturn(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.car = Car.objects.create(
            brand="Audi",
            model="Q3",
            year=2024,
            daily_rate=Decimal("600.00"),
            available=False,
        )
        now = timezone.now()
        self.rental = Rental.objects.create(
            car=self.car,
            customer_name="Joao Silva",
            customer_email="joao@example.com",
            start_date=now,
            end_date=now + timedelta(days=8),
            total_cost=Decimal("4800.00"),
            returned=False,
        )

    def test_return_rental_creates_earned_transaction_and_updates_snapshot(self):
        response = self.client.post(f"/api/rentals/{self.rental.id}/return/")

        self.assertEqual(response.status_code, 200)

        account = CustomerRewardAccount.objects.get(customer_email="joao@example.com")
        self.assertEqual(account.total_points, 235)
        self.assertEqual(account.lifetime_points_earned, 235)
        self.assertEqual(account.lifetime_points_redeemed, 0)

        transaction = RewardTransaction.objects.get(
            account=account,
            rental=self.rental,
            transaction_type=RewardTransaction.Type.EARNED,
        )
        self.assertEqual(transaction.points, 235)

    def test_grant_points_is_idempotent_for_same_rental(self):
        self.rental.returned = True
        self.rental.actual_return_date = self.rental.end_date
        self.rental.save(update_fields=["returned", "actual_return_date"])

        first_tx, created_first = RewardLedgerService.grant_points_for_rental_return(self.rental)
        second_tx, created_second = RewardLedgerService.grant_points_for_rental_return(self.rental)

        self.assertTrue(created_first)
        self.assertFalse(created_second)
        self.assertEqual(first_tx.id, second_tx.id)
        self.assertEqual(
            RewardTransaction.objects.filter(
                rental=self.rental,
                transaction_type=RewardTransaction.Type.EARNED,
            ).count(),
            1,
        )

        account = CustomerRewardAccount.objects.get(customer_email="joao@example.com")
        self.assertEqual(account.total_points, 235)
