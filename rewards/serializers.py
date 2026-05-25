from rest_framework import serializers

from rewards.models import CustomerRewardAccount, RewardTransaction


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


class RewardTransactionSerializer(serializers.ModelSerializer):
    type = serializers.CharField(source="transaction_type")
    rental_id = serializers.IntegerField(read_only=True)
    timestamp = serializers.DateTimeField(source="created_at")

    class Meta:
        model = RewardTransaction
        fields = [
            "id",
            "type",
            "points",
            "reason",
            "rental_id",
            "timestamp",
        ]

