from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("branches", views.BranchViewSet, basename="branch")
router.register("products", views.ProductViewSet, basename="product")
router.register("stock", views.StockViewSet, basename="stock")
router.register("movements", views.MovementViewSet, basename="movement")
router.register("invoices", views.InvoiceViewSet, basename="invoice")
router.register("suppliers", views.SupplierViewSet, basename="supplier")
router.register("audit", views.AuditViewSet, basename="audit")

urlpatterns = [path("dashboard/", views.dashboard)] + router.urls
