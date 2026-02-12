from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from django.core.exceptions import ValidationError as DjangoValidationError

from .models import Invoice, Transaction
from .serializers import (
    InvoiceSerializer,
    TransactionSerializer,
    PaymentInputSerializer,
    InvoiceLineSerializer
)
from .services import FinanceService

class InvoiceViewSet(viewsets.ModelViewSet):
    """
    API endpoint for account management.
    Supports:
    - CRUD (Create, Read, Update, Delete)
    - Search and filtering
    - Special actions: ‘pay’ (payment) and ‘add_line’ (adding items)
    """
    # SQL optimization
    queryset = Invoice.objects.select_related('project', 'issuer') \
                .prefetch_related('lines', 'transactions').all()
    serializer_class = InvoiceSerializer
    permission_classes = [IsAuthenticated]

    # Search and filter settings
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['status', 'client_name', 'project', 'is_locked']
    search_fields = ['invoice_id', 'client_name', 'lines__description']
    ordering_fields = ['issue_date', 'total_amount', 'created_at']
    ordering = ['-issue_date']

    def perform_create(self, serializer):
        # Automatically assign the creator
        serializer.save(issuer=self.request.user)

    @action(detail=True, methods=['post'], url_path='pay')
    def pay(self, request, pk=None) -> Response:
        """
        Example
        POST /api/finance/invoices/{id}/pay/
        Body: {"amount": 100.00, "reference": "Bank Transfer #123"}
        """
        invoice = self.get_object()

        # 1. Validation of input data
        input_serializer = PaymentInputSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)

        amount = input_serializer.validated_data['amount']
        reference = input_serializer.validated_data.get('reference', '')

        try:
            # 2. Business logic of payment
            transactions = FinanceService.register_payment(
                invoice_id=invoice.id,
                amount=amount,
                reference=reference,
                user=request.user
            )
        except DjangoValidationError as e:
            return Response({"error": e.message}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

        # 3. Returning created transactions
        response_serializer = TransactionSerializer(transactions, many=True)
        return Response(response_serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='add-line')
    def add_line(self, request:Request, pk=None):
        """
        Example
        POST /api/finance/invoices/{id}/add-line/
        Body: {"description": "Service", "quantity": 1, "unit_price": 100}
        """
        invoice = self.get_object()

        # Validating line data
        line_serializer = InvoiceLineSerializer(data=request.data)
        line_serializer.is_valid(raise_exception=True)

        try:
            new_line = FinanceService.create_invoice_line(
                invoice=invoice,
                **line_serializer.validated_data
            )
        except DjangoValidationError as e:
            return Response({"error": e.message}, status=status.HTTP_400_BAD_REQUEST)

        return Response(InvoiceLineSerializer(new_line).data, status=status.HTTP_201_CREATED)

class TransactionViewSet(viewsets.ReadOnlyModelViewSet):
    """
    API for viewing transaction history.
    Read-only, as transactions cannot be deleted or edited manually.
    This is the ‘Ledger’.
    """
    queryset = Transaction.objects.select_related('invoice').all()
    serializer_class = TransactionSerializer
    permission_classes = [IsAuthenticated]

    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['transaction_type', 'invoice', 'date']
    ordering = ['-date']