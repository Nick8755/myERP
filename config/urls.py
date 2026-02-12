from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

#from warehouse.api.urls import urlpatterns

urlpatterns = [
    path('admin/', admin.site.urls),

    path('api/v1/warehouse/', include('warehouse.api.urls', namespace='warehouse_api')),
    path('api/v1/projects/', include('projects.urls', namespace='projects')),
    path('api/v1/finance/', include('finance.urls', namespace='finance')),

    # Schema in the YAML/JSON formats
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    # Swagger interface
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
]