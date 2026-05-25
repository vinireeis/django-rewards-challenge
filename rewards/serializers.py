from rest_framework import serializers

from rewards.models import CustomerRewardAccount, RewardTransaction


class CustomerRewardSerializer(serializers.ModelSerializer):
    """Serializer para exibicao do saldo e nivel de recompensas do cliente."""

    points_to_next_tier = serializers.IntegerField(read_only=True)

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


class RewardTransactionSerializer(serializers.ModelSerializer):
    """Serializer para exibicao de transacoes de pontos no historico."""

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


class RedemptionInputSerializer(serializers.Serializer):
    """Serializer de validacao de entrada para o endpoint de resgate de pontos."""

    rental_id = serializers.IntegerField()
    customer_email = serializers.EmailField()
    points_to_redeem = serializers.IntegerField()
