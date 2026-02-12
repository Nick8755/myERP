from django.contrib import admin
from .models import Product, ProductCategory, Tax, UnitOfMeasure

@admin.register(ProductCategory)
class ProductCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'parent')
    prepopulated_fields = {'slug': ('name',)}

@admin.register(Tax)
class TaxAdmin(admin.ModelAdmin):
    list_display = ('name', 'amount', 'tax_type', 'calculation_type')

@admin.register(UnitOfMeasure)
class UnitOfMeasureAdmin(admin.ModelAdmin):
    list_display = ('name', 'short_name')

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'sku', 'category', 'uom', 'product_type', 'sale_price')
    search_fields = ('name', 'sku', 'barcode')
    list_filter = ('category', 'product_type', 'is_active')

    list_select_related = ('category', 'uom')
    filter_horizontal = ('purchase_taxes', 'sales_taxes')
