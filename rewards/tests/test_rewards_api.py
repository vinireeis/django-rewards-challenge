from decimal import Decimal
from datetime import timedelta
from django.utils import timezone

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from rentals.models import Car, Rental
from rewards.models import CustomerRewardAccount, RewardTransaction
from rewards.services import RewardLedgerService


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

    def test_history_filters_by_transaction_type(self):
        """Filtro ?type=earned retorna apenas transacoes de ganho."""
        RewardTransaction.objects.create(
            account=self.account,
            rental=self.rental,
            transaction_type=RewardTransaction.Type.EARNED,
            points=75,
            reason="Earned tx",
        )
        RewardTransaction.objects.create(
            account=self.account,
            rental=None,
            transaction_type=RewardTransaction.Type.REDEEMED,
            points=-100,
            reason="Redeemed tx",
        )

        response = self.client.get(
            "/api/rewards/customer/joao@example.com/history/?type=earned"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["total_count"], 1)
        self.assertEqual(response.data["transactions"][0]["type"], "earned")

    def test_history_orders_ascending_by_date(self):
        """Parametro ?order=asc retorna transacoes da mais antiga para a mais recente."""
        tx1 = RewardTransaction.objects.create(
            account=self.account,
            rental=self.rental,
            transaction_type=RewardTransaction.Type.EARNED,
            points=50,
            reason="Primeira",
        )
        tx2 = RewardTransaction.objects.create(
            account=self.account,
            rental=None,
            transaction_type=RewardTransaction.Type.REDEEMED,
            points=-50,
            reason="Segunda",
        )

        response = self.client.get(
            "/api/rewards/customer/joao@example.com/history/?order=asc"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["transactions"][0]["id"], tx1.id)
        self.assertEqual(response.data["transactions"][1]["id"], tx2.id)

    def test_history_paginates_results(self):
        """Paginacao com page_size=1 e page=2 retorna a segunda transacao."""
        RewardTransaction.objects.create(
            account=self.account,
            rental=self.rental,
            transaction_type=RewardTransaction.Type.EARNED,
            points=50,
            reason="Tx 1",
        )
        RewardTransaction.objects.create(
            account=self.account,
            rental=None,
            transaction_type=RewardTransaction.Type.REDEEMED,
            points=-50,
            reason="Tx 2",
        )

        response = self.client.get(
            "/api/rewards/customer/joao@example.com/history/?page=2&page_size=1"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["total_count"], 2)
        self.assertEqual(response.data["page"], 2)
        self.assertEqual(response.data["page_size"], 1)
        self.assertEqual(len(response.data["transactions"]), 1)

    def test_history_returns_empty_for_new_customer(self):
        """Cliente sem transacoes retorna lista vazia."""
        response = self.client.get(
            "/api/rewards/customer/novo@example.com/history/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["total_count"], 0)
        self.assertEqual(response.data["transactions"], [])

    def test_history_pagination_falls_back_on_invalid_parameters(self):
        """Paginacao com parametros invalidos cai no bloco de excecao de fallback de pagina 1 e page_size 10."""
        RewardTransaction.objects.create(
            account=self.account,
            rental=self.rental,
            transaction_type=RewardTransaction.Type.EARNED,
            points=50,
            reason="Tx 1",
        )
        response = self.client.get(
            "/api/rewards/customer/joao@example.com/history/?page=invalido&page_size=invalido"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["page"], 1)
        self.assertEqual(response.data["page_size"], 10)

    def test_export_history_succeeds_as_csv(self):
        """Exportacao de historico em CSV retorna 200 OK com cabeçalhos e registros corretos."""
        RewardTransaction.objects.create(
            account=self.account,
            rental=self.rental,
            transaction_type=RewardTransaction.Type.EARNED,
            points=50,
            reason="Primeira transacao",
        )
        response = self.client.get(
            "/api/rewards/customer/joao@example.com/history/export/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn("rewards_history_joao@example.com.csv", response["Content-Disposition"])

        content = response.content.decode("utf-8")
        self.assertIn("ID,Tipo,Pontos,Motivo,ID Locacao,Data", content)
        self.assertIn("earned,50,Primeira transacao", content)

    def test_export_history_fails_for_non_existent_customer(self):
        """Exportacao de historico falha com 404 para cliente nao cadastrado."""
        response = self.client.get(
            "/api/rewards/customer/inexistente@example.com/history/export/"
        )
        self.assertEqual(response.status_code, 404)
        self.assertIn("error", response.data)
