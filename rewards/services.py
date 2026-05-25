import csv
from decimal import Decimal
from typing import Tuple

from django.db import transaction
from django.http import HttpResponse

from rentals.models import Rental
from rewards.models import CustomerRewardAccount, RewardTransaction


class RewardCalculatorService:
    """Servico puro de calculo de pontos de recompensa.

    Encapsula todas as regras matematicas de pontuacao sem acesso ao banco
    de dados, facilitando testes unitarios rapidos.
    """

    BASE_POINTS_PER_DAY = 10
    STANDARD_BONUS_PER_DAY = 5
    PREMIUM_BONUS_PER_DAY = 10
    ON_TIME_RETURN_BONUS = 25
    BONUS_SEVEN_DAYS = 50
    BONUS_FOURTEEN_DAYS = 150

    TIER_MULTIPLIERS = {
        CustomerRewardAccount.Tier.BRONZE: Decimal("1.0"),
        CustomerRewardAccount.Tier.SILVER: Decimal("1.25"),
        CustomerRewardAccount.Tier.GOLD: Decimal("1.5"),
    }

    @classmethod
    def calculate_earned_points(
        cls,
        daily_rate: Decimal,
        rental_days: int,
        returned_on_time: bool,
        tier: str = "bronze",
    ) -> int:
        """Calcula o total de pontos ganhos para uma devolucao de locacao.

        Args:
            daily_rate: Diaria do carro alugado.
            rental_days: Quantidade de dias da locacao.
            returned_on_time: Se a devolucao foi pontual.
            tier: Nivel atual do cliente (bronze, silver, gold).

        Returns:
            Total de pontos ganhos, ja com multiplicador de tier aplicado.
        """
        base_points = cls.BASE_POINTS_PER_DAY * rental_days
        category_bonus = cls._category_bonus_per_day(daily_rate) * rental_days
        duration_bonus = cls._duration_bonus(rental_days)
        punctuality_bonus = cls.ON_TIME_RETURN_BONUS if returned_on_time else 0

        subtotal = base_points + category_bonus + duration_bonus + punctuality_bonus
        multiplier = cls.TIER_MULTIPLIERS.get(tier, Decimal("1.0"))

        return int(Decimal(str(subtotal)) * multiplier)

    @classmethod
    def _category_bonus_per_day(cls, daily_rate: Decimal) -> int:
        """Retorna o bonus diario baseado na categoria do carro."""
        if daily_rate >= Decimal("500"):
            return cls.PREMIUM_BONUS_PER_DAY
        if daily_rate >= Decimal("300"):
            return cls.STANDARD_BONUS_PER_DAY
        return 0

    @classmethod
    def _duration_bonus(cls, rental_days: int) -> int:
        """Retorna o bonus por duracao da locacao."""
        if rental_days >= 14:
            return cls.BONUS_FOURTEEN_DAYS
        if rental_days >= 7:
            return cls.BONUS_SEVEN_DAYS
        return 0


class RewardLedgerService:
    """Servico transacional para concessao idempotente de pontos.

    Gerencia a criacao de transacoes de ganho (earned) e a atualizacao
    atomica do snapshot da conta do cliente.
    """

    @classmethod
    def grant_points_for_rental_return(
        cls, rental
    ) -> Tuple[RewardTransaction, bool]:
        """Concede pontos ao cliente apos a devolucao de uma locacao.

        Utiliza select_for_update para evitar condicoes de corrida.
        Operacao idempotente: chamadas repetidas para a mesma locacao
        retornam a transacao existente sem duplicar pontos.

        Args:
            rental: Instancia de Rental ja marcada como devolvida.

        Returns:
            Tupla (transacao, criada) onde criada indica se houve nova concessao.
        """
        rental_days = max((rental.end_date - rental.start_date).days, 1)
        returned_on_time = rental.actual_return_date <= rental.end_date

        with transaction.atomic():
            account, _ = CustomerRewardAccount.objects.select_for_update().get_or_create(
                customer_email=rental.customer_email
            )

            existing = RewardTransaction.objects.filter(
                account=account,
                rental=rental,
                transaction_type=RewardTransaction.Type.EARNED,
            ).first()
            if existing is not None:
                return existing, False

            earned_points = RewardCalculatorService.calculate_earned_points(
                daily_rate=rental.car.daily_rate,
                rental_days=rental_days,
                returned_on_time=returned_on_time,
                tier=account.tier,
            )

            earned_transaction = RewardTransaction.objects.create(
                account=account,
                rental=rental,
                transaction_type=RewardTransaction.Type.EARNED,
                points=earned_points,
                reason=(
                    f"Locacao #{rental.id} - {rental_days} dias "
                    f"com devolucao {'pontual' if returned_on_time else 'atrasada'}"
                ),
            )

            account.total_points += earned_points
            account.lifetime_points_earned += earned_points
            account.update_tier()
            account.save(
                update_fields=["total_points", "lifetime_points_earned", "tier", "updated_at"]
            )

            return earned_transaction, True


class RewardRedemptionService:
    """Servico de resgate de pontos para desconto em locacoes.

    Aplica bloqueio pessimista (select_for_update) para garantir
    consistencia em cenarios de concorrencia.
    """

    POINTS_PER_UNIT = 100
    DISCOUNT_PER_UNIT = Decimal("50.00")

    @classmethod
    def redeem_points(
        cls,
        customer_email: str,
        rental_id: int,
        points_to_redeem: int,
    ) -> Tuple[RewardTransaction, Decimal]:
        """Resgata pontos do cliente e calcula o desconto aplicado.

        Args:
            customer_email: E-mail do cliente.
            rental_id: ID da locacao beneficiada.
            points_to_redeem: Quantidade de pontos a resgatar.

        Returns:
            Tupla (transacao, desconto_aplicado).

        Raises:
            ValueError: Se alguma regra de negocio for violada.
        """
        cls._validate_redeem_amount(points_to_redeem)

        with transaction.atomic():
            account = cls._get_account_for_update(customer_email)
            rental = cls._get_rental(rental_id)
            cls._validate_ownership(rental, customer_email)
            cls._validate_sufficient_balance(account, points_to_redeem)

            account.total_points -= points_to_redeem
            account.lifetime_points_redeemed += points_to_redeem
            account.save(
                update_fields=["total_points", "lifetime_points_redeemed", "updated_at"]
            )

            transaction_record = RewardTransaction.objects.create(
                account=account,
                rental=rental,
                transaction_type=RewardTransaction.Type.REDEEMED,
                points=-points_to_redeem,
                reason=f"Desconto na locacao #{rental.id}",
            )

            units = Decimal(str(points_to_redeem)) / Decimal(str(cls.POINTS_PER_UNIT))
            discount_applied = units * cls.DISCOUNT_PER_UNIT

            return transaction_record, discount_applied

    @classmethod
    def _validate_redeem_amount(cls, points_to_redeem: int) -> None:
        """Valida se a quantidade de pontos atende ao minimo e multiplos."""
        if points_to_redeem < cls.POINTS_PER_UNIT:
            raise ValueError(
                f"O resgate minimo e de {cls.POINTS_PER_UNIT} pontos."
            )
        if points_to_redeem % cls.POINTS_PER_UNIT != 0:
            raise ValueError(
                f"O resgate de pontos deve ser em multiplos de {cls.POINTS_PER_UNIT}."
            )

    @classmethod
    def _get_account_for_update(cls, customer_email: str) -> CustomerRewardAccount:
        """Busca a conta do cliente com lock pessimista."""
        try:
            return CustomerRewardAccount.objects.select_for_update().get(
                customer_email=customer_email
            )
        except CustomerRewardAccount.DoesNotExist:
            raise ValueError("Conta de recompensas nao encontrada para o cliente informado.")

    @classmethod
    def _get_rental(cls, rental_id: int) -> Rental:
        """Busca a locacao pelo ID."""
        try:
            return Rental.objects.get(id=rental_id)
        except Rental.DoesNotExist:
            raise ValueError("Locacao nao encontrada.")

    @classmethod
    def _validate_ownership(cls, rental, customer_email: str) -> None:
        """Verifica se a locacao pertence ao cliente informado."""
        if rental.customer_email != customer_email:
            raise ValueError("Esta locacao nao pertence ao cliente informado.")

    @classmethod
    def _validate_sufficient_balance(
        cls, account: CustomerRewardAccount, points_to_redeem: int
    ) -> None:
        """Verifica se o cliente possui saldo suficiente para o resgate."""
        if account.total_points < points_to_redeem:
            raise ValueError(
                f"Saldo de pontos insuficiente. Saldo atual: {account.total_points}."
            )


class RewardExporterService:
    """Servico para exportacao de dados de recompensas em diferentes formatos."""

    @classmethod
    def export_history_to_csv(cls, customer_email: str) -> HttpResponse:
        """Gera um arquivo CSV com o historico de transacoes de recompensas do cliente."""
        account = CustomerRewardAccount.objects.filter(customer_email=customer_email).first()
        if not account:
            raise ValueError("Conta de recompensas nao encontrada para o cliente informado.")

        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="rewards_history_{customer_email}.csv"'

        writer = csv.writer(response)
        writer.writerow(["ID", "Tipo", "Pontos", "Motivo", "ID Locacao", "Data"])

        transactions = account.transactions.all().order_by("-created_at")
        for tx in transactions:
            writer.writerow([
                tx.id,
                tx.transaction_type,
                tx.points,
                tx.reason,
                tx.rental_id or "",
                tx.created_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            ])

        return response
