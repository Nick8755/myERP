from django.contrib import admin
from .models import Product, Warehouse, StockItem, StockMove

@admin.register(Warehouse)
class WarehouseAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'address')
    search_fields = ('name', 'code')

@admin.register(StockItem)
class StockItemAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'quantity', 'reserved_quantity', 'available_quantity')

    list_select_related = ('product', 'warehouse')

    list_filter = ('warehouse', 'product__category', 'product__product_type')
    search_fields = ('product__name', 'product__sku','warehouse__name')

@admin.register(StockMove)
class StockMoveAdmin(admin.ModelAdmin):
    list_display = (
        'created_at',
        'move_type',
        'product',
        'quantity',
        'source_warehouse',
        'destination_warehouse',
        'status'
    )
    list_filter = ('move_type', 'status', 'created_at')
    search_fields = ('reference', 'product__name')

    readonly_fields = ('date_done',)

    actions = ['execute_move']

    @admin.action(description='Process selected moves')
    def process_moves(self, request, queryset):
        count = 0
        for move in queryset:
            if move.status == 'draft':
                try:
                    move.execute_move()
                    count += 1
                except Exception as e:
                    self.message_user(request, f"Error processing {move}: {e}", level='error')
        self.message_user(request, f"Successfully processed {count} moves.")