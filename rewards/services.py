from decimal import Decimal

from django.db import transaction

from rewards.models import CustomerRewardAccount, RewardTransaction


class RewardCalculatorService:
    BASE_POINTS_PER_DAY = 10
    STANDARD_BONUS_PER_DAY = 5
    PREMIUM_BONUS_PER_DAY = 10
    ON_TIME_RETURN_BONUS = 25
    BONUS_SEVEN_DAYS = 50
    BONUS_FOURTEEN_DAYS = 150

    @classmethod
    def calculate_earned_points(
        cls, daily_rate: Decimal, rental_days: int, returned_on_time: bool, tier: str = "bronze"
    ) -> int:
        base_points = cls.BASE_POINTS_PER_DAY * rental_days
        category_bonus = cls._category_bonus_per_day(daily_rate) * rental_days
        duration_bonus = cls._duration_bonus(rental_days)
        punctuality_bonus = cls.ON_TIME_RETURN_BONUS if returned_on_time else 0
        
        points_before_multiplier = base_points + category_bonus + duration_bonus + punctuality_bonus
        
        multiplier = Decimal("1.0")
        if tier == CustomerRewardAccount.Tier.SILVER:
            multiplier = Decimal("1.25")
        elif tier == CustomerRewardAccount.Tier.GOLD:
            multiplier = Decimal("1.5")
            
        return int(Decimal(str(points_before_multiplier)) * multiplier)

    @classmethod
    def _category_bonus_per_day(cls, daily_rate: Decimal) -> int:
        if daily_rate >= Decimal("500"):
            return cls.PREMIUM_BONUS_PER_DAY
        if daily_rate >= Decimal("300"):
            return cls.STANDARD_BONUS_PER_DAY
        return 0

    @classmethod
    def _duration_bonus(cls, rental_days: int) -> int:
        if rental_days >= 14:
            return cls.BONUS_FOURTEEN_DAYS
        if rental_days >= 7:
            return cls.BONUS_SEVEN_DAYS
        return 0


class RewardLedgerService:
    @classmethod
    def grant_points_for_rental_return(cls, rental):
        rental_days = max((rental.end_date - rental.start_date).days, 1)
        returned_on_time = rental.actual_return_date <= rental.end_date

        with transaction.atomic():
            account, _ = CustomerRewardAccount.objects.select_for_update().get_or_create(
                customer_email=rental.customer_email
            )

            existing_transaction = RewardTransaction.objects.filter(
                account=account,
                rental=rental,
                transaction_type=RewardTransaction.Type.EARNED,
            ).first()
            if existing_transaction is not None:
                return existing_transaction, False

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

            # Atualizar Tier com base no lifetime_points_earned
            if account.lifetime_points_earned >= 1000:
                account.tier = CustomerRewardAccount.Tier.GOLD
            elif account.lifetime_points_earned >= 500:
                account.tier = CustomerRewardAccount.Tier.SILVER
            else:
                account.tier = CustomerRewardAccount.Tier.BRONZE

            account.save(update_fields=["total_points", "lifetime_points_earned", "tier", "updated_at"])

            return earned_transaction, True


class RewardRedemptionService:
    POINTS_PER_UNIT = 100
    DISCOUNT_PER_UNIT = Decimal("50.00")

    @classmethod
    def redeem_points(cls, customer_email: str, rental_id: int, points_to_redeem: int):
        from rentals.models import Rental

        # Validar mínimo e múltiplos
        if points_to_redeem < cls.POINTS_PER_UNIT:
            raise ValueError(f"O resgate minimo e de {cls.POINTS_PER_UNIT} pontos.")
        
        if points_to_redeem % cls.POINTS_PER_UNIT != 0:
            raise ValueError(f"O resgate de pontos deve ser em multiplos de {cls.POINTS_PER_UNIT}.")

        with transaction.atomic():
            # Buscar a conta do cliente de forma segura contra concorrência
            try:
                account = CustomerRewardAccount.objects.select_for_update().get(customer_email=customer_email)
            except CustomerRewardAccount.DoesNotExist:
                raise ValueError("Conta de recompensas nao encontrada para o cliente informado.")

            # Buscar a locação
            try:
                rental = Rental.objects.get(id=rental_id)
            except Rental.DoesNotExist:
                raise ValueError("Locacao nao encontrada.")

            # Validar se a locação pertence ao cliente
            if rental.customer_email != customer_email:
                raise ValueError("Esta locacao nao pertence ao cliente informado.")

            # Validar saldo de pontos
            if account.total_points < points_to_redeem:
                raise ValueError(f"Saldo de pontos insuficiente. Saldo atual: {account.total_points}.")

            # Realizar a dedução de pontos
            account.total_points -= points_to_redeem
            account.lifetime_points_redeemed += points_to_redeem
            account.save(update_fields=["total_points", "lifetime_points_redeemed", "updated_at"])

            # Criar a transação
            transaction_record = RewardTransaction.objects.create(
                account=account,
                rental=rental,
                transaction_type=RewardTransaction.Type.REDEEMED,
                points=-points_to_redeem,
                reason=f"Desconto na locacao #{rental.id}",
            )

            # Calcular o desconto
            discount_applied = (Decimal(str(points_to_redeem)) / Decimal(str(cls.POINTS_PER_UNIT))) * cls.DISCOUNT_PER_UNIT

            return transaction_record, discount_applied
