import logging
from decimal import Decimal
from typing import List, Optional

from django.db import transaction
from django.db.models import Sum
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from .models import Invoice, InvoiceLine, Transaction

# Configuring the logger to record financial events (Audit)
logger = logging.getLogger(__name__)

class FinanceService:
    # Service layer for financial management.
    # Implements the ‘Transaction Script’ pattern for critical operations.
    @staticmethod
    @transaction.atomic
    def recalculate_invoice_total(invoice_id: str) -> Invoice:

        # 1. We receive a transaction with a “FOR UPDATE” lock.
        # This will cause other processes to wait until we finish the recalculation.
        try:
            invoice = Invoice.objects.select_for_update().get(id=invoice_id)
        except Invoice.DoesNotExist:
            logger.error(f"FinanceService: Invoice {invoice_id} not found for recalculation.")
            raise ValidationError(_("Invoice not found."))

        # Blocking check (Safety).
        # If the account is blocked, its amount cannot be changed (although the lines should not have changed).
        if invoice.is_locked:
            logger.warning(f"FinanceService: Attempt to recalculate locked invoice {invoice.invoice_id}")
            return invoice

        # 2. Aggregate the total amount of the invoice
        result = invoice.lines.aggregate(total=Sum('amount'))
        new_total = result['total'] or Decimal('0.00')

        # 3. Update the amount if the total has changed
        if invoice.total_amount != new_total:
            old_total = invoice.total_amount
            invoice.total_amount = new_total
            # SQL optimization: update only specific field
            invoice.save(update_fields=['total_amount'])

            logger.info(
                f"Invoice {invoice.invoice_id} recalculated: {old_total} -> {new_total}"
            )
        return invoice

    @staticmethod
    @transaction.atomic
    def create_invoice_line(invoice: Invoice, **data) -> InvoiceLine:
        # Safety create an account position with automatic recalculation of the total.
        if invoice.is_locked:
            raise ValidationError(_("Cannot add lines to a locked invoice."))

        line = InvoiceLine.objects.create(invoice=invoice, **data)

        FinanceService.recalculate_invoice_total(invoice.id)

        return line

    @staticmethod
    @transaction.atomic
    def register_payment(
            invoice_id: str,
            amount: Decimal,
            reference: str = "",
            user=None
    ) -> list[Transaction]:
        """
        Incoming payment registration.
        Smart distribution logic:
        - Covers the debt.
        - If the amount exceeds the debt -> the balance is recorded as ‘Tip’.
        - Automatically changes the account status to PAID if the debt is closed.
        """
        if amount <= 0:
            raise ValidationError(_("Payment amount must be positive."))

        # Blocking the account so that no one pays for it twice in a sametime.
        try:
            invoice = Invoice.objects.select_for_update().get(id=invoice_id)
        except Invoice.DoesNotExist:
            raise ValidationError(_("Invoice not found."))

        # 1. Calculate how much has already been paid (INCOME)
        already_paid_agg = Transaction.objects.filter(
            invoice=invoice,
            transaction_type=Transaction.Type.INCOME
        ).aggregate(sum=Sum('amount'))

        already_paid = already_paid_agg['sum'] or Decimal('0.00')

        # Current debt balance
        remaining_balance = invoice.total_amount - already_paid
        if remaining_balance < 0:
            remaining_balance = Decimal('0.00')

        transactions_created = []

        # 2. The logic of splitting the amount
        if amount > remaining_balance:
            # Tip
            income_amount = remaining_balance
            tip_amount = amount - remaining_balance
        else:
            # Partial or full payment without overpayment
            income_amount = amount
            tip_amount = Decimal('0.00')

        # 3. Create a debt repayment transaction (INCOME)
        if income_amount > 0:
            trx_income = Transaction.objects.create(
                invoice=invoice,
                amount=income_amount,
                transaction_type=Transaction.Type.INCOME,
                reference=reference
            )
            transactions_created.append(trx_income)

        # 4. Create a tip transaction (TIP)
        if tip_amount > 0:
            ref_text = f"{reference} (Overpayment/Tip)" if reference else "Overpayment/Tip"
            trx_tip = Transaction.objects.create(
                invoice=invoice,
                amount=tip_amount,
                transaction_type=Transaction.Type.TIP,
                reference=ref_text
            )
            transactions_created.append(trx_tip)
            logger.info(f"Tip registered for invoice {invoice.invoice_id}: {tip_amount}")

        # 5. Update the invoice status
        # If we covered the entire balance (or overpaid)
        if amount >= remaining_balance:
            if invoice.status != Invoice.Status.PAID:
                invoice.status = Invoice.Status.PAID
                invoice.is_locked = True

                invoice.save(update_fields=['status', 'is_locked'])

                logger.info(f"Invoice {invoice.invoice_id} fully PAID by user {user}")

                # TODO: signal for AGI/Neo4j (The customer has paid, analyze it.)

        elif invoice.status == Invoice.Status.DRAFT:
            # If any money has been received, the invoice is no longer a draft, but “In progress/Sent.”
            invoice.status = Invoice.Status.SENT
            invoice.save(update_fields=['status'])

        return transactions_created

