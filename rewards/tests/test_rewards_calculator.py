from decimal import Decimal

from django.test import SimpleTestCase

from rewards.services import RewardCalculatorService


class TestRewardCalculatorService(SimpleTestCase):
    def test_calculates_economic_car_points_with_on_time_bonus(self):
        points = RewardCalculatorService.calculate_earned_points(
            daily_rate=Decimal("299.99"),
            rental_days=3,
            returned_on_time=True,
        )

        self.assertEqual(points, 55)

    def test_calculates_standard_car_points_with_duration_bonus(self):
        points = RewardCalculatorService.calculate_earned_points(
            daily_rate=Decimal("350.00"),
            rental_days=7,
            returned_on_time=True,
        )

        self.assertEqual(points, 180)

    def test_calculates_premium_car_points_for_long_rental(self):
        points = RewardCalculatorService.calculate_earned_points(
            daily_rate=Decimal("600.00"),
            rental_days=14,
            returned_on_time=True,
        )

        self.assertEqual(points, 455)

    def test_removes_on_time_bonus_for_late_return(self):
        points = RewardCalculatorService.calculate_earned_points(
            daily_rate=Decimal("600.00"),
            rental_days=8,
            returned_on_time=False,
        )

        self.assertEqual(points, 210)

    def test_uses_14_day_bonus_instead_of_7_day_bonus(self):
        points = RewardCalculatorService.calculate_earned_points(
            daily_rate=Decimal("500.00"),
            rental_days=14,
            returned_on_time=False,
        )

        self.assertEqual(points, 430)
