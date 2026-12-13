import random
import uuid
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from accounts.models import Organization, User
from operations.models import Branch, Invoice, Product, Supplier
from operations.services import create_invoice, record_movement

PASSWORD = "Demo@12345"


class Command(BaseCommand):
    help = "Create a demo franchise with sample data."

    def bring_up_to_date(self):
        """Moves demo invoice dates forward so the 14-day dashboard is not empty."""
        invoices = Invoice.objects.filter(organization__users__username="demo_owner")
        latest = invoices.order_by("-created_at").first()
        if latest:
            gap = timedelta(days=(timezone.localdate() - timezone.localtime(latest.created_at).date()).days)
            invoices.update(created_at=F("created_at") + gap)

    @transaction.atomic
    def handle(self, *args, **options):
        if not (settings.DEBUG or settings.DEMO_MODE):
            raise CommandError("seed_demo needs DJANGO_DEBUG=True or DEMO_MODE=True.")
        if User.objects.filter(username="demo_owner").exists():
            if settings.DEMO_MODE:
                self.bring_up_to_date()
            self.stdout.write("Demo data already exists.")
            return
        random.seed(7)
        org = Organization.objects.create(name="Filter Kaapi Co.")
        branches = [
            Branch.objects.create(organization=org, name=name, city="Chennai")
            for name in ("Adyar", "T. Nagar", "Velachery")
        ]
        owner = User.objects.create_user("demo_owner", password=PASSWORD, organization=org, role="owner")
        User.objects.create_user("demo_manager", password=PASSWORD, organization=org, role="manager")
        User.objects.create_user(
            "demo_staff", password=PASSWORD, organization=org, role="staff", branch=branches[0]
        )
        supplier = Supplier.objects.create(organization=org, name="Sample Wholesale Traders")
        items = [  # sku, name, price, cost, sample GST rate
            ("COF-250", "Coffee powder 250 g", 180, 130, 5),
            ("TEA-250", "Masala tea 250 g", 150, 105, 5),
            ("CUP-100", "Paper cups (100)", 120, 80, 18),
            ("MLK-1L", "Milk 1 L", 62, 52, 0),
            ("SGR-1K", "Sugar 1 kg", 48, 40, 5),
        ]
        products = []
        for sku, name, price, cost, rate in items:
            product = Product.objects.create(
                organization=org, sku=sku, name=name, price=price, gst_rate=rate
            )
            products.append(product)
            for branch in branches:
                record_movement(
                    owner, branch, product, "purchase", random.randint(70, 140),
                    supplier=supplier, unit_cost=cost,
                )
        for days_ago in range(13, -1, -1):
            for branch in branches:
                basket = [(p, random.randint(1, 4)) for p in random.sample(products, 3)]
                invoice, _ = create_invoice(owner, branch, basket, uuid.uuid4())
                Invoice.objects.filter(pk=invoice.pk).update(
                    created_at=timezone.now() - timedelta(days=days_ago)
                )
        self.stdout.write(f"Demo ready. Log in as demo_owner / {PASSWORD}")
