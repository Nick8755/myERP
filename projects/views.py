from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Activity
from .serializers import ActivitySerializer
from .services import ActivityService

class ActivityViewSet(viewsets.ModelViewSet):
    """
    API endpoint for managing Projects and Tasks.
    Supports CRUD and special actions.
    """
    serializer_class = ActivitySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        # Optimized queryset with Eager Loading to prevent N+1 problem.
        queryset = Activity.objects.all() \
            .select_related('parent', 'assigned_to', 'created_by') \
            .prefetch_related('children')

        # ?roots=true -> returns only top-level projects (roots)
        if self.request.query_params.get('roots') == 'true':
            queryset = queryset.filter(parent__isnull=True)

        return queryset

    def perform_create(self, serializer):
        # Automatically assign the creator
        serializer.save(created_by=self.request.user)

    @action(detail=True, methods=['post'])
    def reserve(self, request, pk=None):
        product_id = request.data.get('product_id')
        quantity_raw = request.data.get('quantity')

        if not product_id or quantity_raw is None:
            return Response(
                {'error': 'product_id and quantity are required.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        try:
            quantity = float(quantity_raw)
        except ValueError:
            return Response(
                {'error': 'Quantity must be a number.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            stock_item = ActivityService.reserve_resource(
                activity_id=pk,
                product_id=product_id,
                quantity=quantity,
                user=request.user
            )

            return Response({
                "status": "success",
                "message": f"Reserved {quantity} of {stock_item.product.name}",
                "new_stock_quantity": stock_item.quantity
            })

        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)