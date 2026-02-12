from django.urls import path, include
from rest_framework.routers import DefaultRouter

from warehouse.api.urls import app_name
from .views import ActivityViewSet

app_name = 'projects'

router = DefaultRouter()
# r'activities'  /activities/
router.register(r'activities', ActivityViewSet, basename='activity')

urlpatterns = [
    path('', include(router.urls)),
]