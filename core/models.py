import uuid
from decimal import Decimal
from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _
from .middleware import get_current_user

class ActiveManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(is_active=True)

# 1. An abstract base model that provides common fields for all models (DRY).
class BaseModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False) # UUID primary key for Graph DB compatibility
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_('Created At'))
    updated_at = models.DateTimeField(auto_now=True, verbose_name=_('Updated At'))
    is_active = models.BooleanField(default=True, db_index= True, verbose_name=_('Is Active'))

    # Traceability properties
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_%(class)ss',
        verbose_name=_('Created By'),
    )

    objects = models.Manager()
    active_objects = ActiveManager()

    class Meta:
        abstract = True
        ordering = ['-created_at']

    # Automatic filling of the “created by” field
    def save(self, *args, **kwargs):
        if not self.created_by:
            user = get_current_user()
            if user and user.is_authenticated:
                self.created_by = user
        super().save(*args, **kwargs)

# 2. Catalog
class Tax(BaseModel):
    class TaxType(models.TextChoices):
        SALE = 'sale', _('Sales')
        PURCHASE = 'purchase', _('Purchase')

    class CalculationType(models.TextChoices):
        PERCENT= 'percent', _('Percent')
        FIXED = 'fixed', _('Fixed Amount')

    name = models.CharField(max_length=100, verbose_name=_('Tax Name'))
    amount = models.DecimalField(
        max_digits=6, decimal_places=4,
        verbose_name=_('Tax Amount'),
        help_text=_('Percent value or Fixed amount')
    )
    tax_type = models.CharField(
        max_length=50,
        choices=TaxType.choices,
        default=TaxType.SALE,
        verbose_name=_('Tax Scope')
    )
    calculation_type = models.CharField(
        max_length=50,
        choices=CalculationType.choices,
        default=CalculationType.PERCENT,
        verbose_name=_('Calculation Type')
    )

    class Meta(BaseModel.Meta):
        verbose_name = _('Tax')
        verbose_name_plural = _('Taxes')

    def __str__(self):
        suffix = '%' if self.calculation_type == 'percent' else ''
        return f"{self.name} ({self.amount:.2f}{suffix})"

class UnitOfMeasure(BaseModel):
    name = models.CharField(max_length=50, unique=True, verbose_name=_('Unit Name'))
    short_name = models.CharField(max_length=20, unique=True, verbose_name=_('Short Name'))

    class Meta(BaseModel.Meta):
        verbose_name = _('Unit of Measure')
        verbose_name_plural = _('Units of Measure')

    def __str__(self):
        return self.short_name

class ProductCategory(BaseModel):
    name = models.CharField(max_length=255, verbose_name=_('Product Category'))
    slug = models.SlugField(max_length=255, unique=True, db_index=True, verbose_name=_('URL Slug'))

    parent = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='subcategories',
        verbose_name='Parent Category'
    )

    class Meta(BaseModel.Meta):
        verbose_name = _('Product Category')
        verbose_name_plural = _('Product Categories')
        unique_together = ('parent', 'name')

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name)
            if ProductCategory.objects.filter(slug=base_slug).exists():
                self.slug = f'{base_slug}-{str(uuid.uuid4())[:8]}'
            else:
                self.slug = base_slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

class Product(BaseModel):
    class ProductType(models.TextChoices):
        STORABLE = 'storable', _('Storable Product') # Physical goods that can be stored in inventory
        CONSUMABLE = 'consumable', _('Consumable Product') # Goods that are consumed upon use
        SERVICE = 'service', _('Service') # Non-physical goods, services

    name = models.CharField(max_length=255, db_index=True, verbose_name=_('Product Name'))
    sku = models.CharField(max_length=100, unique=True, db_index=True, verbose_name=_('SKU'))
    barcode = models.CharField(max_length=100, blank=True, null=True, db_index=True, verbose_name=_('Barcode'))

    category = models.ForeignKey(
        ProductCategory,
        on_delete=models.PROTECT,
        related_name='products',
        verbose_name=_('Category')
    )
    uom = models.ForeignKey(
        UnitOfMeasure,
        on_delete=models.PROTECT,
        verbose_name=_('Unit of Measure')
    )
    product_type = models.CharField(
        max_length=50,
        choices=ProductType.choices,
        default=ProductType.STORABLE,
        verbose_name=_('Product Type')
    )
    image = models.ImageField(upload_to='products/', blank=True, null=True, verbose_name=_('Product Image'))

    purchase_price = models.DecimalField(
        max_digits=12, decimal_places=4,default=0,
        validators=[MinValueValidator(Decimal('0.0000'))],
        verbose_name=_('Purchase Price')
    )

    sale_price = models.DecimalField(
        max_digits=12, decimal_places=4,default=0,
        validators=[MinValueValidator(Decimal('0.0000'))],
        verbose_name=_('Sale Price')
    )

    purchase_taxes = models.ManyToManyField(
        Tax, blank=True, related_name='purchase_taxes',
        limit_choices_to={'tax_type': Tax.TaxType.PURCHASE},
        verbose_name=_('Purchase Taxes')
    )
    sales_taxes = models.ManyToManyField(
        Tax, blank=True, related_name='sales_taxes',
        limit_choices_to={'tax_type': Tax.TaxType.SALE},
        verbose_name=_('Sales Taxes')
    )

    weight = models.DecimalField(max_digits=12, decimal_places=3, default=0, verbose_name=_('Weight'), help_text=_('kg'))
    volume = models.DecimalField(max_digits=12, decimal_places=3, default=0, verbose_name=_('Volume'), help_text=_('m³'))

    class Meta(BaseModel.Meta):
        verbose_name = _('Product')
        verbose_name_plural = _('Products')

    def __str__(self):
        return f'{self.name} ({self.sku})'