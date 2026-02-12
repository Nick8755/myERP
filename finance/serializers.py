from rest_framework import serializers
from .models import Invoice, InvoiceLine, Transaction

class TransactionSerializer(serializers.ModelSerializer):
    """
    Serializer for viewing transactions.
    Transactions are created only through a special action (register_payment),
    so here we allow only read access for most fields.
    """
    class Meta:
        model = Transaction
        fields = [
            'id', 'invoice', 'amount', 'transaction_type',
            'date', 'reference', 'created_at'
        ]
        read_only_fields = ['id', 'date', 'created_at']

class InvoiceLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceLine
        fields = [
            'id', 'product', 'description',
            'quantity', 'unit_price', 'amount'
        ]
        read_only_fields = ['id', 'amount']

class InvoiceSerializer(serializers.ModelSerializer):
    """
    The main serializer of the Account.
    Includes nested lines for convenient display.
    """
    lines = InvoiceLineSerializer(many=True, read_only=True)
    transactions = TransactionSerializer(many=True, read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = Invoice
        fields = [
            'id', 'invoice_id', 'project', 'issuer', 'client_name',
            'issue_date', 'due_date', 'status', 'status_display',
            'total_amount', 'is_locked', 'lines', 'transactions',
            'created_at', 'updated_at'
        ]
        read_only_fields = [
            'id', 'invoice_id', 'issuer', 'total_amount',
            'is_locked', 'created_at', 'updated_at'
        ]
    def validate(self, data):
        """
        Additional validation on API level
        """
        if 'issue_date' in data and 'due_date' in data:
            if data['due_date'] < data['issue_date']:
                raise serializers.ValidationError({
                    "due_date": "Due date cannot be earlier than issue date."
                })
        return data

class PaymentInputSerializer(serializers.Serializer):
    """
    Special serializer for input data of the ‘pay’ action.
    Not directly related to the model, serves to validate POST requests for payment.
    """
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    reference = serializers.CharField(max_length=255, required=False, allow_blank=True)