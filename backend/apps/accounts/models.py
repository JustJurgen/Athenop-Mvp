"""Custom user: email is the login name. UUID primary key everywhere."""

import uuid

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email: str, password: str | None = None, **extra):
        if not email:
            raise ValueError("email is required")
        user = self.model(email=self.normalize_email(email).lower(), **extra)
        user.set_password(password or self.make_random_password(32))
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        if extra.get("is_staff") is not True or extra.get("is_superuser") is not True:
            raise ValueError("superuser needs is_staff=True and is_superuser=True")
        return self.create_user(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True, max_length=254)
    full_name = models.CharField(max_length=120)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]
    objects = UserManager()

    class Meta:
        ordering = ["full_name"]

    def __str__(self) -> str:
        return self.full_name or self.email

    def get_short_name(self) -> str:
        return self.full_name.split(" ")[0] if self.full_name else self.email

    # -- role helpers (denied by default) -------------------------------------
    def patient_profile_or_none(self):
        """`patient_profile` comes from PatientProfile.user (OneToOne, related_name)."""
        # RelatedObjectDoesNotExist subclasses AttributeError, so getattr returns None when absent.
        return getattr(self, "patient_profile", None)

    @property
    def is_patient(self) -> bool:
        return self.patient_profile_or_none() is not None

    def active_membership(self, organisation_id):
        return self.memberships.filter(organisation_id=organisation_id, is_active=True).first()

    def has_any_active_membership(self) -> bool:
        return self.memberships.filter(is_active=True).exists()


class LoginAttempt(models.Model):
    """Operational throttle data (not an audit record). Short retention: 30 days."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.CharField(max_length=254, db_index=True)
    client_ip = models.GenericIPAddressField(null=True, blank=True)
    succeeded = models.BooleanField()
    at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-at"]
