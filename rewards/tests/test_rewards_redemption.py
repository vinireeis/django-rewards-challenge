from decimal import Decimal

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from rentals.models import Car, Rental
from rewards.models import CustomerRewardAccount, RewardTransaction


@override_settings(DEBUG=False, DEBUG_PROPAGATE_EXCEPTIONS=True)
class TestRewardsRedemption(TestCase):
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
            start_date=timezone.now(),
            end_date=timezone.now() + timezone.timedelta(days=5),
            total_cost=Decimal("3000.00"),
            returned=False,
        )
        self.account = CustomerRewardAccount.objects.create(
            customer_email="joao@example.com",
            total_points=350,
            lifetime_points_earned=450,
            lifetime_points_redeemed=100,
            tier=CustomerRewardAccount.Tier.SILVER,
        )

    def test_redemption_fails_for_non_existent_customer(self):
        response = self.client.post("/api/rewards/redemptions/", {
            "rental_id": self.rental.id,
            "customer_email": "naoexiste@example.com",
            "points_to_redeem": 100
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_redemption_fails_for_non_existent_rental(self):
        response = self.client.post("/api/rewards/redemptions/", {
            "rental_id": 9999,
            "customer_email": "joao@example.com",
            "points_to_redeem": 100
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_redemption_fails_if_rental_does_not_belong_to_customer(self):
        other_rental = Rental.objects.create(
            car=self.car,
            customer_name="Outro",
            customer_email="outro@example.com",
            start_date=timezone.now(),
            end_date=timezone.now() + timezone.timedelta(days=5),
            total_cost=Decimal("3000.00"),
            returned=False,
        )
        response = self.client.post("/api/rewards/redemptions/", {
            "rental_id": other_rental.id,
            "customer_email": "joao@example.com",
            "points_to_redeem": 100
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("error", response.data)

    def test_redemption_fails_for_less_than_minimum_points(self):
        response = self.client.post("/api/rewards/redemptions/", {
            "rental_id": self.rental.id,
            "customer_email": "joao@example.com",
            "points_to_redeem": 50
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("error", response.data)

    def test_redemption_fails_for_non_multiple_of_100(self):
        response = self.client.post("/api/rewards/redemptions/", {
            "rental_id": self.rental.id,
            "customer_email": "joao@example.com",
            "points_to_redeem": 150
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("error", response.data)

    def test_redemption_fails_due_to_insufficient_points(self):
        response = self.client.post("/api/rewards/redemptions/", {
            "rental_id": self.rental.id,
            "customer_email": "joao@example.com",
            "points_to_redeem": 400
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("error", response.data)

    def test_redemption_succeeds_and_updates_account_and_ledger(self):
        response = self.client.post("/api/rewards/redemptions/", {
            "rental_id": self.rental.id,
            "customer_email": "joao@example.com",
            "points_to_redeem": 200
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # O desconto aplicado deve ser 200 pontos = R$ 100.00
        self.assertEqual(float(response.data["discount_applied"]), 100.0)
        self.assertEqual(response.data["points_redeemed"], 200)

        # Verificar se atualizou no banco de dados
        self.account.refresh_from_db()
        self.assertEqual(self.account.total_points, 150)  # 350 - 200 = 150
        self.assertEqual(self.account.lifetime_points_redeemed, 300)  # 100 + 200 = 300

        # Verificar a transação criada
        tx = RewardTransaction.objects.get(
            account=self.account,
            rental=self.rental,
            transaction_type=RewardTransaction.Type.REDEEMED,
        )
        self.assertEqual(tx.points, -200)
        self.assertEqual(tx.reason, f"Desconto na locacao #{self.rental.id}")

    def test_redemption_fails_with_empty_body(self):
        """Corpo vazio da requisicao deve retornar 400 com erros de validacao."""
        response = self.client.post(
            "/api/rewards/redemptions/", {}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_redemption_fails_with_zero_points(self):
        """Resgate de 0 pontos deve ser rejeitado (minimo 100)."""
        response = self.client.post("/api/rewards/redemptions/", {
            "rental_id": self.rental.id,
            "customer_email": "joao@example.com",
            "points_to_redeem": 0,
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_redemption_fails_with_negative_points(self):
        """Resgate de pontos negativos deve ser rejeitado."""
        response = self.client.post("/api/rewards/redemptions/", {
            "rental_id": self.rental.id,
            "customer_email": "joao@example.com",
            "points_to_redeem": -100,
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_redemption_fails_without_rental_id(self):
        """Ausencia de rental_id deve retornar 400."""
        response = self.client.post("/api/rewards/redemptions/", {
            "customer_email": "joao@example.com",
            "points_to_redeem": 100,
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_redemption_fails_with_invalid_email(self):
        """E-mail invalido deve ser rejeitado pelo serializer."""
        response = self.client.post("/api/rewards/redemptions/", {
            "rental_id": self.rental.id,
            "customer_email": "nao-e-email",
            "points_to_redeem": 100,
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
