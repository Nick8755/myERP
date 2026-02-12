from decimal import Decimal
from rest_framework import serializers
from ..models import Product, StockItem
from django.utils.translation import gettext_lazy as _

# Response serializers (READ ONLY)
class ProductShortSerializer(serializers.ModelSerializer):
    """
    Nested serializer for brief product information in the response.
    Optimized for minimizing payload size.
    """
    class Meta:
        model = Product
        fields = ['id', 'name', 'sku']

class StockItemReadSerializer(serializers.ModelSerializer):
    """
    Serializer for the StockItem model.
    Includes the 'available_quantity' calculated property.
    """
    product = ProductShortSerializer(read_only=True)
    available_quantity = serializers.DecimalField(
        max_digits=20,
        decimal_places=3,
        read_only=True,
        help_text=_("Calculated available stock (Quantity - Reserved)")
    )

    class Meta:
        model = StockItem
        fields = [
            'id',
            'product',
            'quantity',
            'reserved_quantity',
            'available_quantity', # @property from models.py
            'updated_at'
        ]

# Serializers for validating incoming requests (WRITE ONLY)
class StockInboundItemSerializer(serializers.Serializer):
    """
    Validates ONE item line in the incoming document.
    """
    product_id = serializers.UUIDField(
        required=True,
        help_text=_("UUID of the product to receive")
    )
    quantity = serializers.DecimalField(
        max_digits=20,
        decimal_places=3, 
        min_value=Decimal('0.001'),
        required=True,
        help_text=_("Qty of the product to receive")
    )

class StockInboundSerializer(serializers.Serializer):
    """
    Validates the ENTIRE request for receiving goods.
    Expects a single field 'items', which is a list.
    """
    warehouse_id = serializers.UUIDField(
        required=True,
        help_text=_("Target Warehouse UUID")
    )
    items = StockInboundItemSerializer(
        many=True,
        allow_empty=False,
        help_text=_("List of items to receive")
    )

    def validate_items(self, value):
        # Business Logic Validation: Check for duplicates in the request.
        product_ids = [item['product_id'] for item in value]
        if len(product_ids) != len(set(product_ids)):
            raise serializers.ValidationError(
                _('Duplicate product IDs found in the items list')
            )
        return value

