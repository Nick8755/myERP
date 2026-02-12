import logging
from collections import defaultdict
from uuid import UUID
from decimal import Decimal
from dataclasses import dataclass
from typing import Union

from django.db import transaction
from django.db.models import F
from django.utils.translation import gettext_lazy as _

from .models import Product, Warehouse, StockItem
from .exceptions import WarehouseNotFound, ProductNotFound

# Configuring the logger to track operations in production
logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class StockReceiveItemDTO:
    product_id: UUID
    quantity: Decimal

    def __post_init__(self):
        if self.quantity <= 0:
            raise ValueError(_("Quantity must be positive. Got: {qty}").format(qty=self.quantity))

class StockService:
    # Service for managing warehouse stock. Optimized for bulk operations and API usage.
    @staticmethod
    @transaction.atomic
    def receive_goods(
        warehouse_id: Union[str, UUID],
        items: list[StockReceiveItemDTO]
    ) -> list[StockItem]:
        """
        Receives goods into the warehouse using bulk operations.
        :param warehouse_id: ID of the warehouse.
        :param items: List of DTOs with product data and quantities.
        :return: StockReceiveResult object with updated stock items and errors.
        :raises: WarehouseNotFound, ProductNotFound, StockUpdateError
        """
        # 1. Verification of warehouse existence
        try:
            warehouse = Warehouse.objects.get(id=warehouse_id, is_active=True)
        except Warehouse.DoesNotExist:
            logger.error(f"Inbound failed. Warehouse not found: {warehouse_id}")
            raise WarehouseNotFound(warehouse_id)

        if not items:
            return []

        # Transfer DTO into dict {product_id: quantity}
        items_map: dict[UUID, Decimal] = defaultdict(Decimal)
        for item in items:
            items_map[item.product_id] += item.quantity
        incoming_product_ids = set(items_map.keys())
        
        # 2. Verification of product existence (Bulk Read).
        existing_product_ids = set(
            Product.objects.filter(
                id__in=incoming_product_ids,
                is_active=True
            ).values_list('id', flat=True)
        )
        
        # Check if all products were found
        missing_product_ids = incoming_product_ids - existing_product_ids
        if missing_product_ids:
            logger.warning(f"Inbound rejected. Products not found: {missing_product_ids}")
            raise ProductNotFound(list(missing_product_ids))

        # 3. Concurrency Control
        existing_stock_items = StockItem.objects.select_for_update().filter(
            warehouse=warehouse,
            product_id__in=existing_product_ids
        )

        stocks_to_update = []
        existing_stock_pids = set()

        # Split items to "Update" and "Create"
        for stock in existing_stock_items:
            qty_to_add = items_map[stock.product_id]
            stock.quantity = F('quantity') + qty_to_add
            stocks_to_update.append(stock)
            existing_stock_pids.add(stock.product_id)

        new_product_ids = existing_product_ids - existing_stock_pids

        stocks_to_create = [
            StockItem(
                warehouse=warehouse,
                product_id=pid,
                quantity=items_map[pid],
                reserved_quantity=Decimal('0.000')
            )
            for pid in new_product_ids
        ]

        # 4. Bulk Write
        if stocks_to_update:
            StockItem.objects.bulk_update(stocks_to_update, ['quantity'])

        if stocks_to_create:
            StockItem.objects.bulk_create(stocks_to_create)

        logger.info(
            f"Inbound Success | Wh: {warehouse.name} | "
            f"Upd: {len(stocks_to_update)} | New: {len(stocks_to_create)}"
        )

        # 5. Return new data (F() to API)
        return list(StockItem.objects.filter(
            warehouse=warehouse,
            product_id__in=incoming_product_ids
        ).select_related('product', 'warehouse'))