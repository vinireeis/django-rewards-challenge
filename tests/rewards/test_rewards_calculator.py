from decimal import Decimal

from rewards.services import RewardCalculatorService


def test_calculates_economic_car_points_with_on_time_bonus():
    """Carro economico (<R$300): apenas pontos base + pontualidade."""
    points = RewardCalculatorService.calculate_earned_points(
        daily_rate=Decimal("299.99"),
        rental_days=3,
        returned_on_time=True,
    )
    # base: 10*3=30, bonus cat: 0, bonus dur: 0, pontualidade: 25 = 55
    assert points == 55


def test_calculates_standard_car_points_with_duration_bonus():
    """Carro standard (R$300-R$499): +5/dia + bonus 7 dias."""
    points = RewardCalculatorService.calculate_earned_points(
        daily_rate=Decimal("350.00"),
        rental_days=7,
        returned_on_time=True,
    )
    # base: 10*7=70, bonus cat: 5*7=35, bonus dur: 50, pontualidade: 25 = 180
    assert points == 180


def test_calculates_premium_car_points_for_long_rental():
    """Carro premium (R$500+): +10/dia + bonus 14 dias."""
    points = RewardCalculatorService.calculate_earned_points(
        daily_rate=Decimal("600.00"),
        rental_days=14,
        returned_on_time=True,
    )
    # base: 10*14=140, bonus cat: 10*14=140, bonus dur: 150, pontualidade: 25 = 455
    assert points == 455


def test_removes_on_time_bonus_for_late_return():
    """Devolucao atrasada nao recebe bonus de pontualidade."""
    points = RewardCalculatorService.calculate_earned_points(
        daily_rate=Decimal("600.00"),
        rental_days=8,
        returned_on_time=False,
    )
    # base: 10*8=80, bonus cat: 10*8=80, bonus dur: 50, pontualidade: 0 = 210
    assert points == 210


def test_uses_14_day_bonus_instead_of_7_day_bonus():
    """Locacao de 14+ dias recebe bonus de 150 (nao cumulativo com 50)."""
    points = RewardCalculatorService.calculate_earned_points(
        daily_rate=Decimal("500.00"),
        rental_days=14,
        returned_on_time=False,
    )
    # base: 10*14=140, bonus cat: 10*14=140, bonus dur: 150, pontualidade: 0 = 430
    assert points == 430


def test_silver_tier_applies_125x_multiplier():
    """Tier Silver aplica multiplicador de 1.25x sobre o total."""
    points = RewardCalculatorService.calculate_earned_points(
        daily_rate=Decimal("600.00"),
        rental_days=8,
        returned_on_time=True,
        tier="silver",
    )
    # sem multiplicador: 80+80+50+25 = 235; com 1.25x: int(293.75) = 293
    assert points == 293


def test_gold_tier_applies_15x_multiplier():
    """Tier Gold aplica multiplicador de 1.5x sobre o total."""
    points = RewardCalculatorService.calculate_earned_points(
        daily_rate=Decimal("600.00"),
        rental_days=8,
        returned_on_time=True,
        tier="gold",
    )
    # sem multiplicador: 80+80+50+25 = 235; com 1.5x: int(352.5) = 352
    assert points == 352


def test_bronze_tier_applies_1x_multiplier():
    """Tier Bronze (padrao) nao altera a pontuacao."""
    points = RewardCalculatorService.calculate_earned_points(
        daily_rate=Decimal("600.00"),
        rental_days=8,
        returned_on_time=True,
        tier="bronze",
    )
    # sem multiplicador: 80+80+50+25 = 235; com 1.0x: 235
    assert points == 235


def test_unknown_tier_defaults_to_1x_multiplier():
    """Tier desconhecido usa multiplicador padrao de 1.0x."""
    points = RewardCalculatorService.calculate_earned_points(
        daily_rate=Decimal("100.00"),
        rental_days=3,
        returned_on_time=True,
        tier="diamond",
    )
    # base: 30, pontualidade: 25 = 55; com 1.0x: 55
    assert points == 55


def test_minimum_one_day_points():
    """Locacao de 1 dia com carro economico e devolucao atrasada."""
    points = RewardCalculatorService.calculate_earned_points(
        daily_rate=Decimal("100.00"),
        rental_days=1,
        returned_on_time=False,
    )
    # base: 10, sem bonus nenhum = 10
    assert points == 10
