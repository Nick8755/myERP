import logging
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from rest_framework.request import Request
from django.utils.translation import gettext_lazy as _

from ..services import StockService, StockReceiveItemDTO
from ..exceptions import WarehouseNotFound, ProductNotFound, StockUpdateError
from .serializers import StockItemReadSerializer, StockInboundSerializer

logger = logging.getLogger(__name__)

class StockInboundView(APIView): # API endpoint for processing inbound goods.
    # ERP system is closed to outsiders
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request: Request) -> Response:
        """
        Create a stock inbound transaction.
        Updates stock balances atomically using bulk operations.
        """
        # 1. Validation Layer (Serializer) for data type, UUID and fields
        serializer = StockInboundSerializer(data=request.data)
        serializer.is_valid(raise_exception=True) # If invalid, DRF will automatically return 400 Bad Request
        validated_data = serializer.validated_data # getting clean data (dict)

        # 2. Adaptation Layer (Dict -> DTO)
        try:
            items_dtos = [
                StockReceiveItemDTO(
                    product_id=item['product_id'],
                    quantity=item['quantity'],
                ) for item in validated_data['items']
            ]
        except ValueError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

        # 3. Service Layer (Business Logic)
        try:
            updated_stocks = StockService.receive_goods(
                warehouse_id=validated_data['warehouse_id'],
                items=items_dtos
            )
        # 4. Exception Handling (Python Exception -> HTTP Response)
        except WarehouseNotFound as e:
            return Response({"detail": str(e)}, status=status.HTTP_404_NOT_FOUND)

        except ProductNotFound as e:
            return Response(
                {
                    "detail": _("One or more product(s) not found"),
                    "missing_ids": e.product_ids
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        except StockUpdateError as e:
            return Response(
                {"detail": str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

        except Exception as e:
            logger.exception("Critical error during stock inbound.")
            return Response(
                {"detail": _("An unexpected server error occurred.")},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        # 5. Response Layer (Serializer)
        response_serializer = StockItemReadSerializer(updated_stocks, many=True)
        return Response(response_serializer.data, status=status.HTTP_200_OK)
