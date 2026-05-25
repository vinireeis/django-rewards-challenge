from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from rewards.models import CustomerRewardAccount
from rewards.serializers import CustomerRewardSerializer


@api_view(["GET"])
def customer_rewards(request, customer_email):
    account, _ = CustomerRewardAccount.objects.get_or_create(customer_email=customer_email)
    serializer = CustomerRewardSerializer(account)
    return Response(serializer.data, status=status.HTTP_200_OK)
