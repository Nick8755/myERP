import logging
from typing import Optional, Dict, Any

from django.db import transaction
from django.core.exceptions import ValidationError, ObjectDoesNotExist
from django.contrib.auth import get_user_model
from django.contrib.auth.base_user import AbstractBaseUser

from warehouse.models import StockItem
from .models import Activity

# Configuring the logger to track critical operations
logger = logging.getLogger(__name__)
User = get_user_model()

class ActivityService:
    """
    Service layer for managing the Activity lifecycle (Projects/Stages/Tasks).
    Ensures data integrity and isolation of business logic from Views.
    """
    @staticmethod
    @transaction.atomic
    def create_activity(
            user: AbstractBaseUser,
            title: str,
            #description: str,
            activity_type: str = Activity.Type.TASK,
            parent_id: Optional[str] = None,
            **extra_fields: Dict[str, Any]
    ) -> Activity:
        try:
            parent = None
            if parent_id:
                try:
                    parent = Activity.objects.get(id=parent_id)
                except Activity.DoesNotExist:
                    logger.error(f"User {user.pk} tried to link non-existent parent {parent_id}")
                    raise ValidationError({"parent_id": "Parent activity not found."})

            # Creating an activity
            activity = Activity(
                title=title,
                activity_type=activity_type,
                parent=parent,
                created_by=user,
                **extra_fields
            )

            activity.full_clean()
            activity.save()

            logger.info(f"Activity created: {activity.id} by {user.get_username()}")
            return activity

        except ValidationError as e:
            raise  e
        except Exception as e:
            logger.exception(f"Error creating activity: {e}")
            raise e

    @staticmethod
    @transaction.atomic
    def reserve_resource(
            activity_id: str,
            product_id: str,
            quantity: float,
            user: AbstractBaseUser,
    ) -> StockItem:
        # Reserves resources for the task.
        if quantity <= 0:
            raise ValidationError({"quantity": "Quantity must be greater than zero."})

        # Check if the task exists.
        try:
            activity = Activity.objects.get(id=activity_id)
        except Activity.DoesNotExist:
            logger.warning(f"Reserve attempt for missing activity: {activity_id}")
            raise ValidationError({"activity_id": "Task not found."})

        # Race Condition
        stock_item = StockItem.objects.select_for_update().filter(
            product__id=product_id,
            quantity__gte=quantity
        ).first()

        if not stock_item:
            logger.warning(f"Stock shortage: Product {product_id}, Qty {quantity} for Activity {activity_id}")
            raise ValidationError(
                {"product_id": "There is not enough stock in the warehouses for reservations."}
            )

        # Update the stock item
        stock_item.quantity -= quantity
        stock_item.reserved_quantity += quantity
        stock_item.save()

        logger.info(
            f"Reserved {quantity} of {stock_item.product.name} "
            f"for Activity {activity.title} by {user.get_username()}"
        )

        return stock_item




