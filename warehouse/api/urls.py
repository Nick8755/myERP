from django.urls import path
from .views import StockInboundView

# app_name helps Django distinguish URL addresses with the same names in different apps.
# This is necessary for using the reverse() function.
app_name = 'warehouse_api'

urlpatterns = [
    # URL: domain.com/api/v1/warehouse/inbound/
    path('inbound/', StockInboundView.as_view(), name='inbound'),
]