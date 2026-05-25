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
    def calculate_earned_points(cls, daily_rate: Decimal, rental_days: int, returned_on_time: bool) -> int:
        base_points = cls.BASE_POINTS_PER_DAY * rental_days
        category_bonus = cls._category_bonus_per_day(daily_rate) * rental_days
        duration_bonus = cls._duration_bonus(rental_days)
        punctuality_bonus = cls.ON_TIME_RETURN_BONUS if returned_on_time else 0
        return base_points + category_bonus + duration_bonus + punctuality_bonus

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
        earned_points = RewardCalculatorService.calculate_earned_points(
            daily_rate=rental.car.daily_rate,
            rental_days=rental_days,
            returned_on_time=returned_on_time,
        )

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
            account.save(update_fields=["total_points", "lifetime_points_earned", "updated_at"])

            return earned_transaction, True
