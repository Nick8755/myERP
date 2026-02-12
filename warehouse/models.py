from decimal import Decimal
from django.db import models, transaction
from django.db.models import F, Q, UniqueConstraint, Sum
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from django.utils import timezone
from django.core.validators import MinValueValidator
from core.models import BaseModel, Product

# 1. Custom QuerySets (logic Layer)
class StockItemQuerySet(models.QuerySet):
    # Adds a virtual field ‘available_qty’, calculated at the database level.
    def with_availability(self):
        return self.annotate(
            available_qty=F('quantity') - F('reserved_quantity')
        )

    def get_locked(self, product, warehouse):
        return self.select_for_update().filter(
            product=product,
            warehouse=warehouse
        ).first()

# 2. Inventory Management
class Warehouse(BaseModel):
    name = models.CharField(max_length=255, verbose_name=_('Warehouse Name'))
    code = models.CharField(max_length=20, unique=True, db_index=True, verbose_name=_('Warehouse Code'))
    address = models.TextField(max_length=255, blank=True, verbose_name=_('Address'))
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    class Meta(BaseModel.Meta):
        verbose_name = _('Warehouse')
        verbose_name_plural = _('Warehouses')

    def __str__(self):
        return f"{self.name} ({self.code})"

class StockItem(BaseModel):
    '''
    The exact balance of product in a warehouse.
    Contains the physical qty and qty reserved for orders.
    '''
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE,
        related_name='stock_items', verbose_name=_('Product')
    )
    warehouse = models.ForeignKey(
        Warehouse, on_delete=models.CASCADE,
        related_name='stock_items', verbose_name=_('Warehouse')
    )
    # Total physical qty
    quantity = models.DecimalField(
        max_digits=15, decimal_places=3,
        default=Decimal('0.000'),
        validators=[MinValueValidator(Decimal('0.000'))],
        verbose_name=_('Quantity in Stock')
    )
    # Qty reserved for orders
    reserved_quantity = models.DecimalField(
        max_digits=15, decimal_places=3,
        default=Decimal('0.000'),
        validators=[MinValueValidator(Decimal('0.000'))],
        verbose_name=_('Reserved Quantity')
    )

    # Connecting our custom manager
    objects: StockItemQuerySet = StockItemQuerySet.as_manager()

    class Meta(BaseModel.Meta):
        verbose_name = _('Stock Item')
        verbose_name_plural = _('Stock Items')
        constraints = [
           UniqueConstraint(fields=['product', 'warehouse'], name='unique_stock_item'),
            models.CheckConstraint(condition=Q(quantity__gte=0), name='quantity_gte_0'),
            models.CheckConstraint(condition=Q(reserved_quantity__gte=0), name='reserved_quantity_gte_0')
        ]

    @property
    def available_quantity(self) -> Decimal:
        return self.quantity - self.reserved_quantity

    def __str__(self):
        return (
            f"{self.product} ({self.warehouse}) " 
            f"[Avail:{self.available_quantity:g} from {self.quantity:g}]"
        )

# 3. Transfer Management
class StockMove(BaseModel):
    class MoveType(models.TextChoices):
        INCOMING = 'in', _('Incoming(Purchase)')
        OUTGOING = 'out', _('Outgoing(Sale)')
        INTERNAL = 'internal', _('Internal Transfer')

    class Status(models.TextChoices):
        DRAFT = 'draft', _('Draft')
        DONE = 'done', _('Done')
        CANCELLED = 'cancelled', _('Cancelled')

    # Reference to an external document
    reference = models.CharField(max_length=255, blank=True, db_index=True, verbose_name=_('Source Document'))

    source_warehouse = models.ForeignKey(
        Warehouse, on_delete=models.PROTECT,
        related_name='moves_out',
        verbose_name=_('Source Warehouse'),
        null=True, blank=True
    )
    destination_warehouse = models.ForeignKey(
        Warehouse, on_delete=models.PROTECT,
        related_name='moves_in',
        verbose_name=_('Destination Warehouse'),
        null=True, blank=True
    )

    product = models.ForeignKey(Product, on_delete=models.PROTECT, verbose_name=_('Product'))

    move_type = models.CharField(
        max_length=20,
        choices=MoveType.choices,
        default=MoveType.OUTGOING,
        verbose_name=_('Operation Type')
    )
    quantity = models.DecimalField(
        max_digits=20, decimal_places=3,
        validators=[MinValueValidator(Decimal('0.001'))],
        verbose_name=_('Quantity')
    )
    status = models.CharField(
        max_length=20, choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
        verbose_name=_('Status')
    )
    date_done = models.DateTimeField(null=True, blank=True, verbose_name=_('Date Processed'))

    class Meta(BaseModel.Meta):
        verbose_name = _('Stock Move')
        verbose_name_plural = _('Stock Moves')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['created_at']),
        ]

    def clean(self):
        if self.move_type == self.MoveType.INTERNAL:
            if not self.source_warehouse or not self.destination_warehouse:
                raise ValidationError(_("Internal transfers require both source and destination warehouses."))
            if self.source_warehouse == self.destination_warehouse:
                raise ValidationError(_("Source and destination warehouses cannot be the same."))

        if self.move_type == self.MoveType.OUTGOING and not self.source_warehouse:
            raise ValidationError(_("Outgoing transfers require a source warehouse."))

        if self.move_type == self.MoveType.INCOMING and not self.destination_warehouse:
            raise ValidationError(_("Incoming transfers require a destination warehouse."))

    def __str__(self) -> str:
        return f"{self.get_move_type_display()} {self.product.name} x {self.quantity}"

    # Business Logic
    @transaction.atomic
    def execute_move(self):
        '''
        The only entry point for performing a warehouse operation.
        Called explicitly (from View or Serializer), rather than through save().
        '''
        self.full_clean()

        # 1. Checks before execution
        if self.status == self.Status.DONE:
            raise ValidationError(_("Move is already processed."))

        # We update the object from the database to ensure that the status is current.
        self.refresh_from_db()
        if self.status != self.Status.DRAFT:
            raise ValidationError(_("Only Draft moves can be processed."))

        # 2. Execution depending on type
        if self.move_type == self.MoveType.INCOMING:
            self._process_incoming()
        elif self.move_type == self.MoveType.OUTGOING:
            self._process_outgoing()
        elif self.move_type == self.MoveType.INTERNAL:
            self._process_outgoing()
            self._process_incoming()

        # 3. Finalization
        self.status = self.Status.DONE
        self.date_done = timezone.now()
        self.save(update_fields=['status', 'date_done'])

    def _process_incoming(self):
        # Atomic increase of balance
        stock_item, _ = StockItem.objects.get_or_create(
            warehouse=self.destination_warehouse,
            product=self.product
        )
        # F-expression prevents race conditions during simultaneous arrivals.
        stock_item.quantity = F('quantity') + self.quantity
        stock_item.save(update_fields=['quantity'])

    def _process_outgoing(self):
        # No one else can write off this product right now.
        stock_item = StockItem.objects.get_locked(
            product=self.product,
            warehouse=self.source_warehouse
        )

        if not stock_item:
            raise ValidationError(
                _(f"Product {self.product.name} not found in {self.source_warehouse.name}")
            )

        if stock_item.available_quantity < self.quantity:
            raise ValidationError(
                _(f"Not enough stock for {self.product.name}. "
                  f"Required: {self.quantity}, Available: {stock_item.available_quantity}")
            )

        # Atomic decrease
        stock_item.quantity = F('quantity') - self.quantity
        stock_item.save(update_fields=['quantity'])
