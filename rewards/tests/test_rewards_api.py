from decimal import Decimal
from datetime import timedelta
from django.utils import timezone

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

    def test_returns_customer_history_with_all_expected_fields(self):
        # Criar uma transação earned associada à locação
        tx1 = RewardTransaction.objects.create(
            account=self.account,
            rental=self.rental,
            transaction_type=RewardTransaction.Type.EARNED,
            points=75,
            reason="Locação #123 - locação de 5 dias com devolução pontual",
        )
        # Criar uma transação redeemed (rental é opcional para resgate)
        tx2 = RewardTransaction.objects.create(
            account=self.account,
            rental=None,
            transaction_type=RewardTransaction.Type.REDEEMED,
            points=-100,
            reason="Desconto na locação #124",
        )
        
        response = self.client.get("/api/rewards/customer/joao@example.com/history/")
        
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["customer_email"], "joao@example.com")
        self.assertEqual(len(response.data["transactions"]), 2)
        
        # A ordenação padrão deve ser a mais recente primeiro (tx2 depois tx1)
        t_first = response.data["transactions"][0]
        self.assertEqual(t_first["id"], tx2.id)
        self.assertEqual(t_first["type"], "redeemed")
        self.assertEqual(t_first["points"], -100)
        self.assertEqual(t_first["reason"], "Desconto na locação #124")
        self.assertIsNone(t_first["rental_id"])
        self.assertIn("timestamp", t_first)
        
        t_second = response.data["transactions"][1]
        self.assertEqual(t_second["id"], tx1.id)
        self.assertEqual(t_second["type"], "earned")
        self.assertEqual(t_second["points"], 75)
        self.assertEqual(t_second["reason"], "Locação #123 - locação de 5 dias com devolução pontual")
        self.assertEqual(t_second["rental_id"], self.rental.id)
        self.assertIn("timestamp", t_second)

    def test_customer_tier_updates_automatically(self):
        # Inicialmente Bronze
        account = CustomerRewardAccount.objects.create(customer_email="tier@example.com")
        self.assertEqual(account.tier, CustomerRewardAccount.Tier.BRONZE)

        # Criar carro de luxo
        lux_car = Car.objects.create(
            brand="Porsche",
            model="911",
            year=2024,
            daily_rate=Decimal("1000.00"),
            available=False,
        )
        # Aluguel de 20 dias, devolução pontual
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
        
        from rewards.services import RewardLedgerService
        RewardLedgerService.grant_points_for_rental_return(rental_silver)
        
        account.refresh_from_db()
        self.assertEqual(account.total_points, 575)
        self.assertEqual(account.lifetime_points_earned, 575)
        self.assertEqual(account.tier, CustomerRewardAccount.Tier.SILVER)

        # Próxima locação para passar de 1000 pontos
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
        self.assertEqual(account.total_points, 1293)
        self.assertEqual(account.tier, CustomerRewardAccount.Tier.GOLD)

