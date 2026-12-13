from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class TenantModel(models.Model):
    organization = models.ForeignKey("accounts.Organization", on_delete=models.CASCADE)

    class Meta:
        abstract = True


class Branch(TenantModel):
    name = models.CharField(max_length=120)
    city = models.CharField(max_length=80)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "name"], name="uniq_branch_name")
        ]


class Supplier(TenantModel):
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20, blank=True)
    gstin = models.CharField(max_length=15, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "name"], name="uniq_supplier")
        ]


class Product(TenantModel):
    sku = models.CharField(max_length=40)
    name = models.CharField(max_length=120)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    reorder_level = models.PositiveIntegerField(default=10)
    hsn_code = models.CharField(max_length=8, blank=True)
    gst_rate = models.PositiveSmallIntegerField(default=5)  # percent, included in price
    # Weighted average purchase cost, updated on every purchase.
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "sku"], name="uniq_sku"),
            models.CheckConstraint(condition=Q(price__gte=0), name="price_not_negative"),
        ]


class Stock(TenantModel):
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT)
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.IntegerField(default=0)

    class Meta:
        ordering = ["product__name", "branch__name", "id"]
        constraints = [
            models.UniqueConstraint(fields=["branch", "product"], name="uniq_stock_row"),
            models.CheckConstraint(condition=Q(quantity__gte=0), name="stock_not_negative"),
        ]


class Invoice(TenantModel):
    class Status(models.TextChoices):
        PAID = "paid", "Paid"
        CANCELLED = "cancelled", "Cancelled"

    class Payment(models.TextChoices):
        CASH = "cash", "Cash"
        UPI = "upi", "UPI"
        CARD = "card", "Card"

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT)
    number = models.PositiveIntegerField()
    client_ref = models.UUIDField()  # makes a retried submit return the same invoice
    customer_name = models.CharField(max_length=120, blank=True)
    payment_mode = models.CharField(max_length=4, choices=Payment.choices, default="cash")
    status = models.CharField(max_length=9, choices=Status.choices, default="paid")
    taxable = models.DecimalField(max_digits=12, decimal_places=2)
    cgst = models.DecimalField(max_digits=12, decimal_places=2)
    sgst = models.DecimalField(max_digits=12, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-number"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "number"], name="uniq_invoice_no"),
            models.UniqueConstraint(fields=["organization", "client_ref"], name="uniq_client_ref"),
        ]
        indexes = [models.Index(fields=["organization", "status", "created_at"])]


class InvoiceLine(models.Model):
    """Name, price, tax and cost are copied so old invoices never change."""

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    product_name = models.CharField(max_length=120)
    hsn_code = models.CharField(max_length=8, blank=True)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    unit_cost = models.DecimalField(max_digits=10, decimal_places=2)
    gst_rate = models.PositiveSmallIntegerField()
    taxable = models.DecimalField(max_digits=12, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)


class StockMovement(TenantModel):
    """Append-only ledger. Stock.quantity changes only together with a row here."""

    class Kind(models.TextChoices):
        PURCHASE = "purchase", "Purchase"
        SALE = "sale", "Sale"
        RETURN = "return", "Cancelled sale"
        ADJUSTMENT = "adjustment", "Adjustment"
        TRANSFER_IN = "transfer_in", "Transfer in"
        TRANSFER_OUT = "transfer_out", "Transfer out"

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT)
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    kind = models.CharField(max_length=15, choices=Kind.choices)
    change = models.IntegerField()
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, null=True)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, null=True)
    unit_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    note = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["organization", "kind", "created_at"])]


class AuditLog(TenantModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=60)
    target = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
