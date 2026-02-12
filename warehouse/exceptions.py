from typing import Any

class WarehouseError(Exception):
    """Base exception class for the warehouse module."""
    pass

class StockUpdateError(WarehouseError):
    """Raised when updating stock balances fails (e.g., negative inventory or validation errors)."""
    pass

class ProductNotFound(WarehouseError):
    """Raised when one or more products are not found or are inactive."""
    def __init__(self, product_ids: Any):
        self.product_ids = product_ids
        super().__init__(f"Product(s) with IDs {product_ids} not found or is(are) inactive")

class WarehouseNotFound(WarehouseError):
    """Raised when the target warehouse is not found or is inactive."""
    def __init__(self, warehouse_id: Any):
        self.warehouse_id = warehouse_id
        super().__init__(f"Warehouse with ID {warehouse_id} not found or is inactive.")
