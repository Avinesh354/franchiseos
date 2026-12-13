import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from unittest import skipUnless

from django.core.cache import cache
from django.db import connection, connections
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient, APITestCase

from accounts.models import Organization, User

from .models import Branch, Invoice, Product, Stock, StockMovement, Supplier
from .services import create_invoice, record_movement, split_gst

PASSWORD = "Str0ng!pass99"
APP = {"HTTP_X_REQUESTED_WITH": "FranchiseOS"}


def make_tenant(prefix):
    org = Organization.objects.create(name=prefix)
    branch = Branch.objects.create(organization=org, name="Main", city="Chennai")
    second = Branch.objects.create(organization=org, name="Second", city="Chennai")
    product = Product.objects.create(organization=org, sku="A1", name="Coffee", price=105)
    users = {
        role: User.objects.create_user(
            f"{prefix}_{role}",
            password=PASSWORD,
            organization=org,
            role=role,
            branch=branch if role == "staff" else None,
        )
        for role in ("owner", "manager", "staff")
    }
    return {"org": org, "branch": branch, "second": second, "product": product, **users}


class GstTests(SimpleTestCase):
    def test_parts_always_add_back_to_the_total(self):
        for rate in (0, 5, 18, 40):
            for paise in range(1, 400):
                total = Decimal(paise) / 100
                self.assertEqual(sum(split_gst(total, rate)), total)

    def test_inclusive_price_is_split(self):
        self.assertEqual(
            split_gst(Decimal("105.00"), 5),
            (Decimal("100.00"), Decimal("2.50"), Decimal("2.50")),
        )


class Base(APITestCase):
    def setUp(self):
        cache.clear()
        self.a = make_tenant("alpha")
        self.b = make_tenant("beta")

    def login(self, user):
        self.client.force_authenticate(user)

    def stock(self, quantity, tenant=None, branch=None, unit_cost=None):
        t = tenant or self.a
        record_movement(
            t["owner"], branch or t["branch"], t["product"], "purchase", quantity, unit_cost=unit_cost
        )

    def bill(self, quantity=1, branch=None, product=None, ref=None):
        return self.client.post(
            "/api/invoices/",
            {
                "branch": (branch or self.a["branch"]).id,
                "client_ref": str(ref or uuid.uuid4()),
                "items": [{"product": (product or self.a["product"]).id, "quantity": quantity}],
            },
            format="json",
        )

    def on_hand(self, branch=None):
        return Stock.objects.get(branch=branch or self.a["branch"]).quantity


class AuthTests(Base):
    def sign_in(self, name="alpha_owner", password=PASSWORD):
        return self.client.post(
            "/api/auth/login/", {"username": name, "password": password}, **APP
        )

    def test_refresh_token_is_only_in_an_httponly_cookie(self):
        response = self.sign_in()
        self.assertEqual(list(response.json()), ["access"])
        cookie = response.cookies["franchiseos_refresh"]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Strict")

    @override_settings(DEBUG=False)
    def test_cookie_is_secure_in_production(self):
        self.assertTrue(self.sign_in().cookies["franchiseos_refresh"]["secure"])

    def test_requests_without_the_app_header_are_refused(self):
        self.sign_in()
        self.assertEqual(self.client.post("/api/auth/refresh/").status_code, 403)

    def test_refresh_rotates_and_old_token_stops_working(self):
        old = self.sign_in().cookies["franchiseos_refresh"].value
        self.assertEqual(self.client.post("/api/auth/refresh/", **APP).status_code, 200)
        self.client.cookies["franchiseos_refresh"] = old
        self.assertEqual(self.client.post("/api/auth/refresh/", **APP).status_code, 401)

    def test_logout_revokes_the_session(self):
        token = self.sign_in().cookies["franchiseos_refresh"].value
        self.assertEqual(self.client.post("/api/auth/logout/", **APP).status_code, 204)
        self.client.cookies["franchiseos_refresh"] = token
        self.assertEqual(self.client.post("/api/auth/refresh/", **APP).status_code, 401)

    def test_password_change_revokes_sessions(self):
        token = self.sign_in("alpha_manager").cookies["franchiseos_refresh"].value
        self.login(self.a["owner"])
        response = self.client.patch(
            f"/api/auth/team/{self.a['manager'].id}/", {"password": "An0ther!pass77"}
        )
        self.assertEqual(response.status_code, 200)
        visitor = APIClient()
        visitor.cookies["franchiseos_refresh"] = token
        self.assertEqual(visitor.post("/api/auth/refresh/", **APP).status_code, 401)

    def test_guessing_one_account_is_rate_limited(self):
        codes = [self.sign_in(password="wrong").status_code for _ in range(11)]
        self.assertEqual(codes[-1], 429)

    def test_registration_creates_an_owner_and_reserves_demo_names(self):
        body = {"business_name": "New Co", "username": "newowner", "password": PASSWORD}
        self.assertEqual(self.client.post("/api/auth/register/", body, **APP).status_code, 201)
        self.assertEqual(User.objects.get(username="newowner").role, "owner")
        body["username"] = "demo_fake"
        self.assertEqual(self.client.post("/api/auth/register/", body, **APP).status_code, 400)

    @override_settings(DEMO_MODE=True)
    def test_demo_accounts_cannot_be_changed(self):
        self.a["manager"].username = "demo_manager"
        self.a["manager"].save()
        self.login(self.a["owner"])
        url = f"/api/auth/team/{self.a['manager'].id}/"
        self.assertEqual(self.client.patch(url, {"is_active": False}).status_code, 400)


class IsolationAndRoleTests(Base):
    def test_health_is_public_and_data_is_not(self):
        self.assertEqual(self.client.get("/api/health/").json()["status"], "ok")
        self.assertEqual(self.client.get("/api/branches/").status_code, 401)

    def test_tenant_cannot_see_or_change_another_tenants_records(self):
        self.stock(5, self.b)
        invoice, _ = create_invoice(
            self.b["owner"], self.b["branch"], [(self.b["product"], 1)], uuid.uuid4()
        )
        self.login(self.a["owner"])
        url = f"/api/branches/{self.b['branch'].id}/"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(url, {"name": "Hacked"}).status_code, 404)
        self.assertEqual(self.client.get(f"/api/invoices/{invoice.id}/").status_code, 404)
        self.assertEqual(self.client.post(f"/api/invoices/{invoice.id}/cancel/").status_code, 404)
        self.assertEqual(self.client.get("/api/invoices/").json()["count"], 0)

    def test_tenant_cannot_use_another_tenants_ids(self):
        self.stock(5)
        self.login(self.a["owner"])
        self.assertEqual(self.bill(branch=self.b["branch"]).status_code, 400)
        self.assertEqual(self.bill(product=self.b["product"]).status_code, 400)
        supplier = Supplier.objects.create(organization=self.b["org"], name="Theirs")
        response = self.client.post(
            "/api/movements/",
            {"branch": self.a["branch"].id, "product": self.a["product"].id,
             "kind": "purchase", "quantity": 1, "supplier": supplier.id},
        )
        self.assertEqual(response.status_code, 400)

    def test_staff_limits(self):
        self.stock(10)
        self.stock(10, branch=self.a["second"])
        self.login(self.a["staff"])
        self.assertEqual(self.bill().status_code, 201)
        self.assertEqual(self.bill(branch=self.a["second"]).status_code, 403)
        self.assertEqual(self.client.get("/api/stock/").json()["count"], 1)
        for url in ("/api/suppliers/", "/api/audit/", "/api/auth/team/"):
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.assertNotIn("cost_price", self.client.get("/api/products/").json()["results"][0])
        self.assertNotIn("gross_profit", self.client.get("/api/dashboard/").json())
        response = self.client.post(
            "/api/movements/",
            {"branch": self.a["branch"].id, "product": self.a["product"].id,
             "kind": "adjustment", "quantity": 100},
        )
        self.assertEqual(response.status_code, 403)

    def test_manager_cannot_create_branch(self):
        self.login(self.a["manager"])
        response = self.client.post("/api/branches/", {"name": "X", "city": "Y"})
        self.assertEqual(response.status_code, 403)

    def test_duplicate_sku_and_bad_gstin_are_rejected(self):
        self.login(self.a["owner"])
        response = self.client.post("/api/products/", {"sku": "a1", "name": "Dup", "price": 1})
        self.assertEqual(response.status_code, 400)
        response = self.client.post("/api/suppliers/", {"name": "S", "gstin": "123"})
        self.assertEqual(response.status_code, 400)


class BillingTests(Base):
    def test_invoice_totals_stock_and_numbering(self):
        self.stock(10)
        self.login(self.a["owner"])
        first = self.bill(2).json()
        self.assertEqual(
            (first["number"], first["total"], first["taxable"], first["cgst"], first["sgst"]),
            (1, "210.00", "200.00", "5.00", "5.00"),
        )
        self.assertEqual(self.bill().json()["number"], 2)
        self.assertEqual(self.on_hand(), 7)

    def test_retried_submit_does_not_bill_twice(self):
        self.stock(10)
        self.login(self.a["owner"])
        ref = uuid.uuid4()
        self.assertEqual(self.bill(ref=ref).status_code, 201)
        self.assertEqual(self.bill(ref=ref).status_code, 200)
        self.assertEqual(Invoice.objects.count(), 1)
        self.assertEqual(self.on_hand(), 9)

    def test_one_short_item_cancels_the_whole_invoice(self):
        self.stock(10)
        other = Product.objects.create(organization=self.a["org"], sku="B1", name="Tea", price=10)
        self.login(self.a["owner"])
        response = self.client.post(
            "/api/invoices/",
            {"branch": self.a["branch"].id, "client_ref": str(uuid.uuid4()),
             "items": [{"product": self.a["product"].id, "quantity": 2},
                       {"product": other.id, "quantity": 1}]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Invoice.objects.count(), 0)
        self.assertEqual(self.on_hand(), 10)

    def test_cancel_restores_stock_once(self):
        self.stock(10)
        self.login(self.a["owner"])
        url = f"/api/invoices/{self.bill(4).json()['id']}/cancel/"
        self.assertEqual(self.client.post(url).status_code, 200)
        self.assertEqual(self.client.post(url).status_code, 400)
        self.assertEqual(self.on_hand(), 10)
        self.assertEqual(self.client.get("/api/dashboard/").json()["revenue"], 0)

    def test_average_cost_and_profit(self):
        self.stock(10, unit_cost=Decimal("40"))
        self.stock(10, unit_cost=Decimal("60"))
        self.a["product"].refresh_from_db()
        self.assertEqual(self.a["product"].cost_price, Decimal("50.00"))
        self.login(self.a["owner"])
        self.bill(2)
        data = self.client.get("/api/dashboard/").json()
        self.assertEqual((data["revenue"], data["gross_profit"]), (210, 100))

    def test_old_invoices_keep_their_price(self):
        self.stock(10)
        self.login(self.a["owner"])
        invoice = self.bill().json()
        self.client.patch(f"/api/products/{self.a['product'].id}/", {"price": 999})
        kept = self.client.get(f"/api/invoices/{invoice['id']}/").json()
        self.assertEqual(kept["lines"][0]["unit_price"], "105.00")

    def test_transfer_is_all_or_nothing(self):
        self.stock(5)
        self.login(self.a["owner"])
        body = {"source": self.a["branch"].id, "destination": self.a["second"].id,
                "product": self.a["product"].id, "quantity": 9}
        self.assertEqual(self.client.post("/api/movements/transfer/", body).status_code, 400)
        self.assertEqual(StockMovement.objects.count(), 1)
        body["quantity"] = 3
        self.assertEqual(self.client.post("/api/movements/transfer/", body).status_code, 204)
        self.assertEqual((self.on_hand(), self.on_hand(self.a["second"])), (2, 3))

    def test_csv_export_neutralises_formulas(self):
        self.login(self.a["owner"])
        record_movement(
            self.a["owner"], self.a["branch"], self.a["product"], "purchase", 1, "=HYPERLINK(1)"
        )
        self.assertIn(b"'=HYPERLINK(1)", self.client.get("/api/movements/export/").content)


@skipUnless(connection.features.has_select_for_update, "needs row locks")
class ConcurrencyTests(TransactionTestCase):
    def test_parallel_invoices_cannot_oversell_or_reuse_numbers(self):
        t = make_tenant("race")
        record_movement(t["owner"], t["branch"], t["product"], "purchase", 5)

        def sell(_):
            try:
                create_invoice(t["owner"], t["branch"], [(t["product"], 1)], uuid.uuid4())
                return True
            except ValidationError:
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(sell, range(10)))

        self.assertEqual(results.count(True), 5)
        self.assertEqual(Stock.objects.get().quantity, 0)
        self.assertEqual(sorted(Invoice.objects.values_list("number", flat=True)), [1, 2, 3, 4, 5])
