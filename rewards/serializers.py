from rest_framework import serializers

from rewards.models import CustomerRewardAccount


class CustomerRewardSerializer(serializers.ModelSerializer):
    points_to_next_tier = serializers.SerializerMethodField()

    class Meta:
        model = CustomerRewardAccount
        fields = [
            "customer_email",
            "total_points",
            "tier",
            "points_to_next_tier",
            "lifetime_points_earned",
            "lifetime_points_redeemed",
        ]

    def get_points_to_next_tier(self, obj) -> int:
        if obj.tier == CustomerRewardAccount.Tier.BRONZE:
            return max(0, 500 - obj.lifetime_points_earned)
        if obj.tier == CustomerRewardAccount.Tier.SILVER:
            return max(0, 1000 - obj.lifetime_points_earned)
        return 0
