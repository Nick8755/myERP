from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import InvoiceViewSet, TransactionViewSet

app_name = 'finance'

# Initialize DRF router
router = DefaultRouter()

# Register ViewSets
# This automatically creates endpoints:
# /api/finance/invoices/ (GET, POST)
# /api/finance/invoices/{id}/ (GET, PUT, PATCH, DELETE)
# /api/finance/invoices/{id}/pay/ (POST)
# /api/finance/invoices/{id}/add-line/ (POST)
router.register(r'invoices', InvoiceViewSet, basename='invoice')

# /api/finance/transactions/ (GET only)
router.register(r'transactions', TransactionViewSet, basename='transaction')

urlpatterns = [
    path('', include(router.urls)),
]