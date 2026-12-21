
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone


class Patient(models.Model):
    GENDER_CHOICES = [
        ("Male", "Male"),
        ("Female", "Female"),
        ("Other", "Other"),
    ]

    op_number = models.CharField(max_length=20, unique=True)

    name = models.CharField(max_length=150)
    age = models.PositiveSmallIntegerField(null=True, blank=True)
    gender = models.CharField(
        max_length=10,
        choices=GENDER_CHOICES,
        blank=True
    )
    phone = models.CharField(max_length=20, blank=True)
    alternative_phone = models.CharField(
        max_length=15,
        blank=True,
        null=True
    )
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)

    is_admitted = models.BooleanField(default=False)
    ip_number = models.CharField(
        max_length=30,
        blank=True,
        unique=True,
        null=True
    )
    room_number = models.CharField(max_length=30, blank=True)
    admission_date = models.DateField(null=True, blank=True)
    discharge_date = models.DateField(null=True, blank=True)
    consulting_doctor = models.CharField(
        max_length=150,
        blank=True,
        default="Dr.K.V.Sabu"
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.ip_number:
            self.ip_number = None

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.op_number} - {self.name}"


class Treatment(models.Model):
    name = models.CharField(max_length=150, unique=True)
    description = models.CharField(max_length=255, blank=True)
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00")
    )
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Medicine(models.Model):
    name = models.CharField(max_length=150, unique=True)
    medicine_code = models.CharField(max_length=40, blank=True)
    unit = models.CharField(max_length=30, default="unit")
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00")
    )
    stock_quantity = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


# --------------------------------------------------
# TREATMENT BILL NUMBER SEQUENCE
# --------------------------------------------------

class TreatmentBillSequence(models.Model):
    period = models.CharField(
        max_length=2,
        unique=True
    )

    last_number = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"Treatment bill sequence {self.period}: {self.last_number}"


class Bill(models.Model):

    BILL_TYPES = [
        ("treatment", "Treatment"),
        ("medicine", "Medicine"),
    ]

    PAYMENT_METHODS = [
        ("Cash", "Cash"),
        ("UPI", "UPI"),
        ("Card", "Card"),
        ("Bank Transfer", "Bank Transfer"),
    ]

    PAYMENT_STATUSES = [
        ("Pending", "Pending"),
        ("Partial", "Partial"),
        ("Paid", "Paid"),
    ]

    bill_number = models.CharField(
        max_length=32,
        unique=True,
        blank=True
    )

    bill_type = models.CharField(
        max_length=20,
        choices=BILL_TYPES
    )

    patient = models.ForeignKey(
        Patient,
        on_delete=models.PROTECT,
        related_name="bills"
    )

    bill_date = models.DateTimeField(default=timezone.now)

    subtotal = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00")
    )

    discount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00")
    )

    total = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00")
    )

    amount_paid = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00")
    )

    balance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00")
    )

    payment_method = models.CharField(
        max_length=20,
        choices=PAYMENT_METHODS,
        default="Cash"
    )

    payment_status = models.CharField(
        max_length=20,
        choices=PAYMENT_STATUSES,
        default="Pending"
    )

    notes = models.TextField(blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL
    )

    class Meta:
        ordering = ["-bill_date"]

    @staticmethod
    def get_treatment_period(bill_date=None):
        """
        March to February numbering period.

        March 2026 - February 2027 = 26
        March 2027 - February 2028 = 27
        """

        bill_date = bill_date or timezone.localdate()

        if bill_date.month >= 3:
            period_year = bill_date.year
        else:
            period_year = bill_date.year - 1

        return str(period_year)[-2:]

    @classmethod
    def generate_treatment_bill_number(cls, bill_date=None):

        period = cls.get_treatment_period(bill_date)

        # First sequence starts at 285/26.
        # Future periods start at 001.
        initial_number = 284 if period == "26" else 0

        # Check existing bills so old numbers are not repeated.
        existing_numbers = cls.objects.filter(
            bill_type="treatment",
            bill_number__endswith=f"/{period}"
        ).values_list("bill_number", flat=True)

        existing_max = initial_number

        for number in existing_numbers:
            try:
                numeric_part = int(number.split("/")[0])
                existing_max = max(existing_max, numeric_part)
            except (ValueError, IndexError):
                continue

        # Create the sequence row if it does not exist.
        sequence, created = TreatmentBillSequence.objects.get_or_create(
            period=period,
            defaults={"last_number": existing_max}
        )

        # Lock sequence row to prevent duplicate generation.
        sequence = TreatmentBillSequence.objects.select_for_update().get(
            pk=sequence.pk
        )

        # Keep sequence ahead of existing bill numbers.
        sequence.last_number = max(
            sequence.last_number,
            existing_max
        )

        sequence.last_number += 1
        sequence.save(update_fields=["last_number"])

        return f"{sequence.last_number:03d}/{period}"

    def save(self, *args, **kwargs):

        # Generate a number only when creating a new bill.
        if not self.pk and not self.bill_number:

            if self.bill_type == "treatment":

                with transaction.atomic():
                    self.bill_number = (
                        self.generate_treatment_bill_number(
                            self.bill_date.date()
                            if self.bill_date else None
                        )
                    )

                    self.update_payment_details()
                    super().save(*args, **kwargs)

                return

            elif self.bill_type == "medicine":

                raise ValidationError(
                    "Please enter the medicine bill number."
                )

        # Preserve existing bill numbers during editing.
        self.bill_number = self.bill_number.strip()

        if not self.bill_number:
            raise ValidationError("Bill number is required.")

        self.update_payment_details()

        super().save(*args, **kwargs)

    def update_payment_details(self):

        self.balance = max(
            Decimal("0.00"),
            self.total - self.amount_paid
        )

        if self.amount_paid <= 0:
            self.payment_status = "Pending"

        elif self.amount_paid < self.total:
            self.payment_status = "Partial"

        else:
            self.payment_status = "Paid"

    def __str__(self):
        return self.bill_number


class BillItem(models.Model):

    bill = models.ForeignKey(
        Bill,
        on_delete=models.CASCADE,
        related_name="items"
    )

    item_name = models.CharField(max_length=150)

    quantity = models.PositiveIntegerField(default=1)

    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    line_total = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    def __str__(self):
        return f"{self.item_name} x {self.quantity}"
