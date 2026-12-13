import csv
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db.models import F, ProtectedError, Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from accounts.permissions import IsTenantMember, ManagerWrites, OwnerWrites

from . import serializers as s
from .models import AuditLog, Branch, Invoice, InvoiceLine, Product, Stock, StockMovement, Supplier
from .services import (
    audit, cancel_invoice, create_invoice, record_movement, transfer_stock,
)


def scoped(model, user, branch_field=None):
    """The single place that enforces tenant and branch isolation for reads."""
    queryset = model.objects.filter(organization=user.organization)
    if user.role == "staff" and branch_field:
        queryset = queryset.filter(**{branch_field: user.branch_id})
    return queryset


class TenantViewSet(viewsets.ModelViewSet):
    model = None
    branch_field = None
    search_fields = []

    def get_queryset(self):
        queryset = scoped(self.model, self.request.user, self.branch_field)
        term = self.request.query_params.get("search")
        if term and self.search_fields:
            match = Q()
            for field in self.search_fields:
                match |= Q(**{f"{field}__icontains": term})
            queryset = queryset.filter(match)
        return queryset

    def perform_create(self, serializer):
        item = serializer.save(organization=self.request.user.organization)
        audit(self.request.user, f"created {self.model.__name__.lower()}", item.name)

    def perform_update(self, serializer):
        item = serializer.save()
        audit(self.request.user, f"updated {self.model.__name__.lower()}", item.name)

    def perform_destroy(self, item):
        name = item.name
        try:
            item.delete()
        except ProtectedError:
            raise ValidationError({"detail": "This record has history and cannot be deleted."})
        audit(self.request.user, f"deleted {self.model.__name__.lower()}", name)


class BranchViewSet(TenantViewSet):
    model = Branch
    branch_field = "id"
    serializer_class = s.BranchSerializer
    permission_classes = [OwnerWrites]
    search_fields = ["name", "city"]


class ProductViewSet(TenantViewSet):
    model = Product
    serializer_class = s.ProductSerializer
    permission_classes = [ManagerWrites]
    search_fields = ["name", "sku"]


class SupplierViewSet(TenantViewSet):
    model = Supplier
    serializer_class = s.SupplierSerializer
    permission_classes = [ManagerWrites]
    search_fields = ["name", "phone"]

    def get_queryset(self):
        if self.request.user.role == "staff":
            raise PermissionDenied("Only owners and managers can view suppliers.")
        return super().get_queryset()


class InvoiceViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Invoices cannot be edited or deleted, only cancelled."""

    serializer_class = s.InvoiceSerializer
    permission_classes = [IsTenantMember]

    def get_queryset(self):
        return (
            scoped(Invoice, self.request.user, "branch_id")
            .select_related("branch", "organization", "created_by")
            .prefetch_related("lines")
        )

    def create(self, request):
        serializer = s.InvoiceInputSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if request.user.role == "staff" and data["branch"].id != request.user.branch_id:
            raise PermissionDenied("Staff can only bill at their own branch.")
        invoice, created = create_invoice(request.user, **data)
        return Response(self.get_serializer(invoice).data, status=201 if created else 200)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        if request.user.role == "staff":
            raise PermissionDenied("Only owners and managers can cancel invoices.")
        invoice = cancel_invoice(request.user, self.get_object())
        return Response(self.get_serializer(invoice).data)


class StockViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = s.StockSerializer
    permission_classes = [IsTenantMember]

    def get_queryset(self):
        queryset = scoped(Stock, self.request.user, "branch_id").select_related("branch", "product")
        term = self.request.query_params.get("search")
        if term:
            queryset = queryset.filter(
                Q(product__name__icontains=term)
                | Q(product__sku__icontains=term)
                | Q(branch__name__icontains=term)
            )
        if self.request.query_params.get("low") == "true":
            queryset = queryset.filter(quantity__lte=F("product__reorder_level"))
        return queryset


def csv_safe(value):
    """Stops spreadsheet apps from running user text as a formula."""
    text = str(value)
    return f"'{text}" if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


class MovementViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = s.MovementSerializer
    permission_classes = [IsTenantMember]

    def get_queryset(self):
        return scoped(StockMovement, self.request.user, "branch_id").select_related(
            "branch", "product", "created_by"
        )

    def create(self, request):
        serializer = s.MovementInputSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = request.user
        if user.role == "staff":
            raise PermissionDenied("Staff sell through invoices and cannot change stock directly.")
        movement = record_movement(user, **data)
        return Response(s.MovementSerializer(movement).data, status=201)

    @action(detail=False, methods=["post"])
    def transfer(self, request):
        if request.user.role == "staff":
            raise PermissionDenied("Only owners and managers can transfer stock.")
        serializer = s.TransferSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        transfer_stock(request.user, **serializer.validated_data)
        return Response(status=204)

    @action(detail=False)
    def export(self, request):
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="stock-movements.csv"'
        writer = csv.writer(response)
        writer.writerow(["Date", "Branch", "Product", "Type", "Change", "User", "Note"])
        for m in self.get_queryset()[:5000]:
            writer.writerow(
                [
                    timezone.localtime(m.created_at).strftime("%Y-%m-%d %H:%M"),
                    csv_safe(m.branch.name),
                    csv_safe(m.product.name),
                    m.get_kind_display(),
                    m.change,
                    csv_safe(m.created_by.username),
                    csv_safe(m.note),
                ]
            )
        return response


class AuditViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = s.AuditSerializer
    permission_classes = [IsTenantMember]

    def get_queryset(self):
        if self.request.user.role != "owner":
            raise PermissionDenied("Only the owner can view the audit log.")
        return scoped(AuditLog, self.request.user).select_related("user")


@api_view(["GET"])
@permission_classes([IsTenantMember])
def dashboard(request):
    user = request.user
    stock = scoped(Stock, user, "branch_id")
    today = timezone.localdate()
    start = timezone.make_aware(datetime.combine(today - timedelta(days=13), time.min))
    invoices = scoped(Invoice, user, "branch_id").filter(status="paid", created_at__gte=start)

    days = {today - timedelta(days=i): Decimal("0") for i in range(13, -1, -1)}
    by_branch = {}
    for row in invoices.values("created_at", "total", "branch__name"):
        day = timezone.localtime(row["created_at"]).date()
        if day in days:
            days[day] += row["total"]
        by_branch[row["branch__name"]] = by_branch.get(row["branch__name"], 0) + row["total"]

    low = stock.filter(quantity__lte=F("product__reorder_level")).select_related("branch", "product")
    value = stock.aggregate(total=Sum(F("quantity") * F("product__cost_price")))["total"]
    data = {
        "branches": scoped(Branch, user, "id").filter(is_active=True).count(),
        "revenue": float(sum(days.values())),
        "invoices": invoices.count(),
        "low_stock_count": low.count(),
        "low_stock": s.StockSerializer(low.order_by("quantity")[:6], many=True).data,
        "sales_by_day": [{"date": d.isoformat(), "total": float(t)} for d, t in days.items()],
        "sales_by_branch": sorted(
            ({"branch": b, "total": float(t)} for b, t in by_branch.items()),
            key=lambda row: -row["total"],
        ),
    }
    # Cost and profit are for owners and managers only.
    if user.role != "staff":
        lines = InvoiceLine.objects.filter(invoice__in=invoices).aggregate(
            taxable=Sum("taxable"), cost=Sum(F("quantity") * F("unit_cost"))
        )
        data["gross_profit"] = float((lines["taxable"] or 0) - (lines["cost"] or 0))
        data["stock_value"] = float(value or 0)
    return Response(data)
