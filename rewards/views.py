from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from rewards.models import CustomerRewardAccount
from rewards.serializers import (
    CustomerRewardSerializer,
    RedemptionInputSerializer,
    RewardTransactionSerializer,
)
from rewards.services import RewardRedemptionService, RewardExporterService


@api_view(["GET"])
def customer_rewards(request, customer_email):
    """Retorna o saldo e nivel de recompensas de um cliente.

    Cria automaticamente a conta caso o cliente ainda nao possua uma.
    """
    account, _ = CustomerRewardAccount.objects.get_or_create(
        customer_email=customer_email
    )
    serializer = CustomerRewardSerializer(account)
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(["GET"])
def customer_history(request, customer_email):
    """Retorna o historico paginado de transacoes de pontos do cliente.

    Query params opcionais:
        type: Filtra por tipo de transacao (earned, redeemed, adjustment).
        order: Ordenacao por data (asc ou desc). Padrao: desc.
        page: Numero da pagina. Padrao: 1.
        page_size: Tamanho da pagina. Padrao: 10.
    """
    account, _ = CustomerRewardAccount.objects.get_or_create(
        customer_email=customer_email
    )

    transactions = account.transactions.all()

    tx_type = request.query_params.get("type")
    if tx_type:
        transactions = transactions.filter(transaction_type=tx_type)

    order = request.query_params.get("order", "desc")
    ordering = "created_at" if order == "asc" else "-created_at"
    transactions = transactions.order_by(ordering)

    try:
        page = int(request.query_params.get("page", 1))
        page_size = int(request.query_params.get("page_size", 10))
    except ValueError:
        page = 1
        page_size = 10

    total_count = transactions.count()
    start = (page - 1) * page_size
    paginated_transactions = transactions[start:start + page_size]
    serializer = RewardTransactionSerializer(paginated_transactions, many=True)

    return Response({
        "customer_email": customer_email,
        "total_count": total_count,
        "page": page,
        "page_size": page_size,
        "transactions": serializer.data,
    }, status=status.HTTP_200_OK)


@api_view(["POST"])
def redeem_rewards(request):
    """Resgata pontos do cliente para obter desconto em uma locacao.

    Espera um body JSON com rental_id, customer_email e points_to_redeem.
    Retorna o desconto aplicado e detalhes da transacao criada.
    """
    serializer = RedemptionInputSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    data = serializer.validated_data

    try:
        transaction_record, discount_applied = RewardRedemptionService.redeem_points(
            customer_email=data["customer_email"],
            rental_id=data["rental_id"],
            points_to_redeem=data["points_to_redeem"],
        )
    except ValueError as e:
        error_message = str(e)
        http_status = _resolve_error_status(error_message)
        return Response({"error": error_message}, status=http_status)

    return Response({
        "message": "Pontos resgatados com sucesso.",
        "discount_applied": discount_applied,
        "points_redeemed": data["points_to_redeem"],
        "rental_id": data["rental_id"],
        "transaction_id": transaction_record.id,
    }, status=status.HTTP_200_OK)


def _resolve_error_status(message: str) -> int:
    """Mapeia mensagens de erro do service para o HTTP status adequado."""
    not_found_phrases = [
        "nao encontrada",
        "nao encontrado",
    ]
    if any(phrase in message for phrase in not_found_phrases):
        return status.HTTP_404_NOT_FOUND
    return status.HTTP_400_BAD_REQUEST


@api_view(["GET"])
def export_customer_history(request, customer_email):
    """Exporta o historico de transacoes de recompensas do cliente em formato CSV."""
    try:
        return RewardExporterService.export_history_to_csv(customer_email)
    except ValueError as e:
        return Response({"error": str(e)}, status=status.HTTP_404_NOT_FOUND)
