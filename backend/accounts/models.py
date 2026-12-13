from django.contrib.auth.models import AbstractUser
from django.db import models


class Organization(models.Model):
    """A tenant: one franchise business."""

    name = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class User(AbstractUser):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        MANAGER = "manager", "Manager"
        STAFF = "staff", "Staff"

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, null=True, related_name="users"
    )
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STAFF)
    branch = models.ForeignKey(
        "operations.Branch", on_delete=models.PROTECT, null=True, blank=True
    )
