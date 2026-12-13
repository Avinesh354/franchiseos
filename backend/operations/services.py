"""Every stock change goes through this module.

Each operation locks the organization row first, so stock writes for one business
run one at a time and cannot deadlock or interleave. Different businesses do not
block each other.
"""
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum
from rest_framework.exceptions import ValidationError

from accounts.models import Organization

from .models import AuditLog, Invoice, InvoiceLine, Product, Stock, StockMovement

PAISA = Decimal("0.01")


def rupees(value):
    return value.quantize(PAISA, rounding=ROUND_HALF_UP)


def split_gst(total, rate):
    """Split a GST-inclusive amount into (taxable, cgst, sgst) that add back to it."""
    taxable = rupees(total * 100 / (100 + rate))
    tax = total - taxable
    cgst = rupees(tax / 2)
    return taxable, cgst, tax - cgst


def audit(user, action, target):
    AuditLog.objects.create(
        organization=user.organization, user=user, action=action, target=target
    )


def lock_organization(user):
    Organization.objects.select_for_update().get(pk=user.organization_id)


def _apply(user, branch, product, kind, change, **extra):
    stock, _ = Stock.objects.get_or_create(
        organization=user.organization, branch=branch, product=product
    )
    stock = Stock.objects.select_for_update().get(pk=stock.pk)
    if stock.quantity + change < 0:
        raise ValidationError(
            {"quantity": f"Only {stock.quantity} units of {product.name} at {branch.name}."}
        )
    stock.quantity += change
    stock.save(update_fields=["quantity"])
    extra.setdefault("unit_cost", product.cost_price)
    return StockMovement.objects.create(
        organization=user.organization,
        branch=branch,
        product=product,
        kind=kind,
        change=change,
        created_by=user,
        **extra,
    )


@transaction.atomic
def record_movement(user, branch, product, kind, quantity, note="", supplier=None, unit_cost=None):
    lock_organization(user)
    product = Product.objects.get(pk=product.pk)  # re-read cost under the lock
    extra = {"note": note}
    if kind == "purchase":
        cost = product.cost_price if unit_cost is None else unit_cost
        on_hand = Stock.objects.filter(product=product).aggregate(n=Sum("quantity"))["n"] or 0
        product.cost_price = rupees(
            (on_hand * product.cost_price + quantity * cost) / (on_hand + quantity)
        )
        product.save(update_fields=["cost_price"])
        extra.update(supplier=supplier, unit_cost=cost)
    movement = _apply(user, branch, product, kind, quantity, **extra)
    audit(user, f"recorded {kind}", f"{quantity:+d} {product.sku} at {branch.name}")
    return movement


@transaction.atomic
def transfer_stock(user, source, destination, product, quantity, note=""):
    lock_organization(user)
    _apply(user, source, product, "transfer_out", -quantity, note=note)
    _apply(user, destination, product, "transfer_in", quantity, note=note)
    audit(user, "transferred stock", f"{quantity} {product.sku}: {source.name} to {destination.name}")


@transaction.atomic
def create_invoice(user, branch, items, client_ref, customer_name="", payment_mode="cash"):
    """items is a list of (product, quantity). Returns (invoice, created)."""
    lock_organization(user)
    existing = Invoice.objects.filter(organization=user.organization, client_ref=client_ref).first()
    if existing:
        if user.role == "staff" and existing.branch_id != user.branch_id:
            raise ValidationError({"client_ref": "Already used."})
        return existing, False

    quantities = {}
    for product, quantity in items:
        quantities[product.pk] = quantities.get(product.pk, 0) + quantity
    products = Product.objects.filter(organization=user.organization).in_bulk(quantities)

    lines, totals = [], [Decimal("0")] * 4
    for pk, quantity in quantities.items():
        product = products[pk]
        total = rupees(product.price * quantity)
        taxable, cgst, sgst = split_gst(total, product.gst_rate)
        totals = [a + b for a, b in zip(totals, (taxable, cgst, sgst, total))]
        lines.append(
            InvoiceLine(
                product=product,
                product_name=product.name,
                hsn_code=product.hsn_code,
                quantity=quantity,
                unit_price=product.price,
                unit_cost=product.cost_price,
                gst_rate=product.gst_rate,
                taxable=taxable,
                total=total,
            )
        )

    last = Invoice.objects.filter(organization=user.organization).order_by("-number").first()
    invoice = Invoice.objects.create(
        organization=user.organization,
        branch=branch,
        number=last.number + 1 if last else 1,
        client_ref=client_ref,
        customer_name=customer_name,
        payment_mode=payment_mode,
        taxable=totals[0],
        cgst=totals[1],
        sgst=totals[2],
        total=totals[3],
        created_by=user,
    )
    for line in lines:
        line.invoice = invoice
        _apply(user, branch, line.product, "sale", -line.quantity, invoice=invoice)
    InvoiceLine.objects.bulk_create(lines)
    audit(user, "created invoice", f"#{invoice.number} at {branch.name}")
    return invoice, True


@transaction.atomic
def cancel_invoice(user, invoice):
    lock_organization(user)
    invoice = Invoice.objects.get(pk=invoice.pk)
    if invoice.status == "cancelled":
        raise ValidationError({"detail": "This invoice is already cancelled."})
    for line in invoice.lines.select_related("product"):
        _apply(user, invoice.branch, line.product, "return", line.quantity,
               invoice=invoice, unit_cost=line.unit_cost)
    invoice.status = "cancelled"
    invoice.save(update_fields=["status"])
    audit(user, "cancelled invoice", f"#{invoice.number}")
    return invoice
