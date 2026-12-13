from rest_framework import serializers

from .models import (
    AuditLog, Branch, Invoice, InvoiceLine, Product, Stock, StockMovement, Supplier,
)


class TenantUniqueMixin:
    """Turns a per-tenant uniqueness clash into a 400 instead of a database error."""

    unique_field = None

    def validate(self, attrs):
        value = attrs.get(self.unique_field)
        if value:
            clash = self.Meta.model.objects.filter(
                organization=self.context["request"].user.organization,
                **{f"{self.unique_field}__iexact": value},
            )
            if self.instance:
                clash = clash.exclude(pk=self.instance.pk)
            if clash.exists():
                raise serializers.ValidationError({self.unique_field: "Already exists."})
        return attrs


class BranchSerializer(TenantUniqueMixin, serializers.ModelSerializer):
    unique_field = "name"

    class Meta:
        model = Branch
        fields = ["id", "name", "city", "is_active"]


class SupplierSerializer(TenantUniqueMixin, serializers.ModelSerializer):
    unique_field = "name"
    gstin = serializers.RegexField(
        r"^\d{2}[A-Z0-9]{13}$", required=False, allow_blank=True,
        error_messages={"invalid": "A GSTIN has 15 characters and starts with a state code."},
    )

    class Meta:
        model = Supplier
        fields = ["id", "name", "phone", "gstin"]


class ProductSerializer(TenantUniqueMixin, serializers.ModelSerializer):
    unique_field = "sku"
    price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)
    gst_rate = serializers.ChoiceField(choices=[0, 5, 18, 40], default=5)

    class Meta:
        model = Product
        fields = ["id", "sku", "name", "price", "gst_rate", "hsn_code", "reorder_level", "cost_price"]
        read_only_fields = ["cost_price"]

    def to_representation(self, product):
        data = super().to_representation(product)
        if self.context["request"].user.role == "staff":
            data.pop("cost_price")
        return data


class StockSerializer(serializers.ModelSerializer):
    branch_name = serializers.CharField(source="branch.name")
    product_name = serializers.CharField(source="product.name")
    sku = serializers.CharField(source="product.sku")
    low = serializers.SerializerMethodField()

    class Meta:
        model = Stock
        fields = ["id", "branch", "branch_name", "product", "product_name", "sku", "quantity", "low"]

    def get_low(self, stock):
        return stock.quantity <= stock.product.reorder_level


class MovementSerializer(serializers.ModelSerializer):
    branch_name = serializers.CharField(source="branch.name")
    product_name = serializers.CharField(source="product.name")
    user = serializers.CharField(source="created_by.username")

    class Meta:
        model = StockMovement
        fields = ["id", "created_at", "branch_name", "product_name", "kind", "change", "user", "note"]


class TenantInputSerializer(serializers.Serializer):
    """Related ids are looked up only inside the caller's own organization."""

    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.none())
    quantity = serializers.IntegerField(min_value=-100000, max_value=100000)
    note = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    branch_fields = []

    def get_fields(self):
        fields = super().get_fields()
        organization = self.context["request"].user.organization
        fields["product"].queryset = Product.objects.filter(organization=organization)
        for name in self.branch_fields:
            fields[name] = serializers.PrimaryKeyRelatedField(
                queryset=Branch.objects.filter(organization=organization, is_active=True)
            )
        return fields


class MovementInputSerializer(TenantInputSerializer):
    """Sales are not accepted here: they must go through an invoice."""

    branch_fields = ["branch"]
    kind = serializers.ChoiceField(choices=["purchase", "adjustment"])
    supplier = serializers.PrimaryKeyRelatedField(
        queryset=Supplier.objects.none(), required=False, allow_null=True
    )
    unit_cost = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=0, required=False, allow_null=True
    )

    def get_fields(self):
        fields = super().get_fields()
        organization = self.context["request"].user.organization
        fields["supplier"].queryset = Supplier.objects.filter(organization=organization)
        return fields

    def validate(self, attrs):
        if attrs["quantity"] == 0 or (attrs["kind"] == "purchase" and attrs["quantity"] < 0):
            raise serializers.ValidationError({"quantity": "Enter a positive quantity."})
        return attrs


class TransferSerializer(TenantInputSerializer):
    branch_fields = ["source", "destination"]

    def validate(self, attrs):
        if attrs["quantity"] <= 0:
            raise serializers.ValidationError({"quantity": "Enter a positive quantity."})
        if attrs["source"] == attrs["destination"]:
            raise serializers.ValidationError({"destination": "Choose a different branch."})
        return attrs


class AuditSerializer(serializers.ModelSerializer):
    user = serializers.CharField(source="user.username")

    class Meta:
        model = AuditLog
        fields = ["id", "created_at", "user", "action", "target"]


class InvoiceItemSerializer(serializers.Serializer):
    product = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=1, max_value=10000)


class InvoiceInputSerializer(serializers.Serializer):
    branch = serializers.PrimaryKeyRelatedField(queryset=Branch.objects.none())
    items = InvoiceItemSerializer(many=True, allow_empty=False, max_length=50)
    client_ref = serializers.UUIDField()
    customer_name = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    payment_mode = serializers.ChoiceField(choices=["cash", "upi", "card"], default="cash")

    def get_fields(self):
        fields = super().get_fields()
        organization = self.context["request"].user.organization
        fields["branch"].queryset = Branch.objects.filter(organization=organization, is_active=True)
        return fields

    def validate_items(self, items):
        organization = self.context["request"].user.organization
        found = Product.objects.filter(organization=organization).in_bulk(
            [item["product"] for item in items]
        )
        if any(item["product"] not in found for item in items):
            raise serializers.ValidationError("Unknown product.")
        return [(found[item["product"]], item["quantity"]) for item in items]


class LineSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceLine
        fields = ["id", "product_name", "hsn_code", "quantity", "unit_price", "gst_rate", "taxable", "total"]


class InvoiceSerializer(serializers.ModelSerializer):
    lines = LineSerializer(many=True)
    branch_name = serializers.CharField(source="branch.name")
    business = serializers.CharField(source="organization.name")
    user = serializers.CharField(source="created_by.username")

    class Meta:
        model = Invoice
        fields = [
            "id", "number", "created_at", "business", "branch_name", "customer_name",
            "payment_mode", "status", "taxable", "cgst", "sgst", "total", "user", "lines",
        ]
