from decimal import Decimal

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from rentals.models import Car, Rental
from rewards.models import CustomerRewardAccount, RewardTransaction


@override_settings(DEBUG=False, DEBUG_PROPAGATE_EXCEPTIONS=True)
class TestCustomerRewardsAPI(TestCase):
    def setUp(self):
        self.client = APIClient()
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
        self.account = CustomerRewardAccount.objects.create(
            customer_email="joao@example.com",
            total_points=350,
            lifetime_points_earned=450,
            lifetime_points_redeemed=100,
            tier=CustomerRewardAccount.Tier.SILVER,
        )

    def test_returns_customer_rewards_with_all_expected_fields(self):
        response = self.client.get("/api/rewards/customer/joao@example.com/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["customer_email"], "joao@example.com")
        self.assertEqual(response.data["total_points"], 350)
        self.assertEqual(response.data["tier"], "silver")
        self.assertEqual(response.data["lifetime_points_earned"], 450)
        self.assertEqual(response.data["lifetime_points_redeemed"], 100)
        self.assertIn("points_to_next_tier", response.data)

    def test_returns_zero_balance_for_new_customer(self):
        response = self.client.get("/api/rewards/customer/novo@example.com/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["customer_email"], "novo@example.com")
        self.assertEqual(response.data["total_points"], 0)
        self.assertEqual(response.data["tier"], "bronze")
        self.assertEqual(response.data["lifetime_points_earned"], 0)
        self.assertEqual(response.data["lifetime_points_redeemed"], 0)
