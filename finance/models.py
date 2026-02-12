import uuid
from decimal import Decimal
from datetime import date

from django.db import models
from django.conf import settings
from django.utils.translation import gettext_lazy as _
from django.core.validators import MinValueValidator
from django.core.exceptions import ValidationError
from core.models import BaseModel

class Invoice(BaseModel):
    """
    Invoice Template.
    This is the central document linking work (Projects), goods (Warehouse), and money.
    """
    class Status(models.TextChoices):
        DRAFT = 'DRAFT', _('Draft')
        SENT = 'SENT', _('Sent')
        PAID = 'PAID', _('Paid')
        CANCELLED = 'CANCELLED', _('Cancelled')
        OVERDUE = 'OVERDUE', _('Overdue')

    # Userfriendly ID (not UUID)
    # db_index = True for faster database
    invoice_id = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        blank=True,
        verbose_name=_('Invoice_ID')
    )

    # Relationship with projects
    project = models.ForeignKey(
        'projects.Activity',
        on_delete=models.PROTECT,
        related_name='invoices',
        verbose_name=_('Project/Step'),
        null=True,
        blank=True
    )

    # Who created the invoice (Manager)
    issuer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name= 'issued_invoices',
        verbose_name=_('Issuer')
    )

    # Client (MVP: String, Future: FK to CRM Contact)
    client_name = models.CharField(
        max_length=255,
        db_index=True,
        verbose_name=_('Client Name')
    )

    # Dates
    issue_date = models.DateField(db_index=True, default=date.today, verbose_name=_('Issue Date'))
    due_date = models.DateField(db_index=True, verbose_name=_('Due Date'))

    # Finance
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
        verbose_name=_('Status')
    )

    # Total amount of the document. Stored in a denormalized form for quick access.
    # Recalculated in services when rows are added.
    total_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name=_('Total Amount')
    )

    # Immutability pattern
    is_locked = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name=_('Is Locked'),
        help_text=_('If True, the invoice cannot be edited (it has been paid or sent).')
    )

    class Meta:
        verbose_name = _('Invoice')
        verbose_name_plural = _('Invoices')
        ordering = ['-issue_date', '-created_at']
        indexes = [
            models.Index(fields=['status', 'issue_date']),
            models.Index(fields=['client_name'])
        ]

    def __str__(self):
        return f'{self.invoice_id} ({self.get_status_display()}) | {self.total_amount}'

    def save(self, *args, **kwargs):
        # Autogenerate ID
        if not self.invoice_id:
            today_str = date.today().strftime('%Y-%m-%d')
            short_uuid = str(uuid.uuid4())[:8].upper()
            self.invoice_id = f"INV-{today_str}-{short_uuid}"

        if self.status == self.Status.PAID:
            self.is_locked = True

        super().save(*args, **kwargs)


class InvoiceLine(BaseModel):
    # Position of item in the invoice.
    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.CASCADE,
        related_name='lines',
        verbose_name=_('Invoice')
    )

    # Connection to the warehouse.
    product = models.ForeignKey(
        'core.Product', # Corrected from 'warehouse.Product'
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='invoice_lines',
        verbose_name=_('Product')
    )

    description = models.CharField(max_length=255, verbose_name=_('Description'))

    quantity = models.DecimalField(
        max_digits=10,
        decimal_places=3,
        validators=[MinValueValidator(Decimal('0.001'))],
        verbose_name=_('Quantity')
    )

    unit_price = models.DecimalField(
        max_digits=14,
        decimal_places=4,
        validators=[MinValueValidator(Decimal('0.0001'))],
        verbose_name=_('Unit Price')
    )

    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        editable=False,
        verbose_name=_('Amount')
    )

    def save(self, *args, **kwargs):
        if self.invoice.is_locked:
            raise ValidationError(_("Cannot modify lines of a locked invoice."))
        raw_amount = self.quantity * self.unit_price
        self.amount = raw_amount.quantize(Decimal('0.01'))
        super().save(*args, **kwargs)

    class Meta:
        verbose_name = _('Invoice Line')
        verbose_name_plural = _('Invoice Lines')

class Transaction(BaseModel):
    # An invoice is an “intention,” a transaction is a “fact.”
    class Type(models.TextChoices):
        INCOME = 'IN', _('INCOMING')
        OUTGOING = 'OUT', _('OUTGOING')
        TIP = 'TIP', _('TIP')

    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='transactions',
        verbose_name=_('Invoice')
    )

    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        verbose_name=_('Amount'),
        validators=[MinValueValidator(Decimal('0.01'))],
    )

    transaction_type = models.CharField(
        max_length=20,
        choices=Type.choices,
        db_index=True,
        verbose_name=_('Transaction Type')
    )

    date = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        verbose_name=_('Date')
    )

    # link to the bank transaction or ID or reference
    reference = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        verbose_name=_('Reference'),
        help_text=_('Bank transaction ID or reference.')
    )

    class Meta:
        verbose_name = _('Transaction')
        verbose_name_plural = _('Transactions')
        ordering = ['-date']
        indexes = [
            models.Index(fields=['transaction_type', 'date']),
        ]
