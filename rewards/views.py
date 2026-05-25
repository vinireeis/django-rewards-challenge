from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from rewards.models import CustomerRewardAccount, RewardTransaction
from rewards.serializers import CustomerRewardSerializer, RewardTransactionSerializer
from rewards.services import RewardRedemptionService


@api_view(["GET"])
def customer_rewards(request, customer_email):
    account, _ = CustomerRewardAccount.objects.get_or_create(customer_email=customer_email)
    serializer = CustomerRewardSerializer(account)
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(["GET"])
def customer_history(request, customer_email):
    account, _ = CustomerRewardAccount.objects.get_or_create(customer_email=customer_email)
    
    # Obter transações
    transactions = account.transactions.all()
    
    # Filtragem por tipo de transação (se fornecido)
    tx_type = request.query_params.get("type")
    if tx_type:
        transactions = transactions.filter(transaction_type=tx_type)
        
    # Ordenação (padrão desc por data)
    order = request.query_params.get("order", "desc")
    if order == "asc":
        transactions = transactions.order_by("created_at")
    else:
        transactions = transactions.order_by("-created_at")
        
    # Paginação simples
    try:
        page = int(request.query_params.get("page", 1))
        page_size = int(request.query_params.get("page_size", 10))
    except ValueError:
        page = 1
        page_size = 10
        
    total_count = transactions.count()
    start = (page - 1) * page_size
    end = start + page_size
    
    paginated_transactions = transactions[start:end]
    serializer = RewardTransactionSerializer(paginated_transactions, many=True)
    
    return Response({
        "customer_email": customer_email,
        "total_count": total_count,
        "page": page,
        "page_size": page_size,
        "transactions": serializer.data
    }, status=status.HTTP_200_OK)


@api_view(["POST"])
def apply_rewards(request):
    rental_id = request.data.get("rental_id")
    customer_email = request.data.get("customer_email")
    points_to_redeem = request.data.get("points_to_redeem")

    if not rental_id or not customer_email or points_to_redeem is None:
        return Response(
            {"error": "Os campos rental_id, customer_email e points_to_redeem sao obrigatorios."},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        points_to_redeem = int(points_to_redeem)
    except ValueError:
        return Response(
            {"error": "O campo points_to_redeem deve ser um numero inteiro."},
            status=status.HTTP_400_BAD_REQUEST
        )

    # Validar se a conta existe antes de prosseguir (para retornar 404 correto para o teste)
    if not CustomerRewardAccount.objects.filter(customer_email=customer_email).exists():
        return Response(
            {"error": "Conta de recompensas nao encontrada para o e-mail informado."},
            status=status.HTTP_404_NOT_FOUND
        )

    from rentals.models import Rental
    if not Rental.objects.filter(id=rental_id).exists():
        return Response(
            {"error": "Locacao nao encontrada."},
            status=status.HTTP_404_NOT_FOUND
        )

    try:
        transaction_record, discount_applied = RewardRedemptionService.redeem_points(
            customer_email=customer_email,
            rental_id=rental_id,
            points_to_redeem=points_to_redeem
        )
    except ValueError as e:
        return Response(
            {"error": str(e)},
            status=status.HTTP_400_BAD_REQUEST
        )

    return Response({
        "message": "Pontos resgatados com sucesso.",
        "discount_applied": discount_applied,
        "points_redeemed": points_to_redeem,
        "rental_id": rental_id,
        "transaction_id": transaction_record.id
    }, status=status.HTTP_200_OK)
