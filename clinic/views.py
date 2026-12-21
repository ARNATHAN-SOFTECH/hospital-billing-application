
from decimal import Decimal, InvalidOperation
from django.db import IntegrityError
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction, IntegrityError
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.db.models import IntegerField
from django.db.models.functions import Cast
from .models import Patient, Treatment, Medicine, Bill, BillItem


# --------------------------------------------------
# HELPER: PATIENT FORM CONTEXT
# --------------------------------------------------

def patient_form_context(form_data=None):
    return {
        "form_data": form_data or {},
        "gender_choices": Patient.GENDER_CHOICES,
    }


# --------------------------------------------------
# DASHBOARD
# --------------------------------------------------

@login_required
def dashboard(request):
    today = timezone.localdate()

    context = {
        "patient_count": Patient.objects.count(),
        "admitted_count": Patient.objects.filter(is_admitted=True).count(),
        "today_bills": Bill.objects.filter(bill_date__date=today).count(),
        "today_total": (
            Bill.objects.filter(bill_date__date=today)
            .aggregate(v=Sum("total"))["v"]
            or Decimal("0.00")
        ),
        "pending_total": (
            Bill.objects.aggregate(v=Sum("balance"))["v"]
            or Decimal("0.00")
        ),
        "recent_bills": Bill.objects.select_related("patient")[:6],
        "recent_patients": Patient.objects.all()[:6],
    }

    return render(request, "clinic/dashboard.html", context)


# --------------------------------------------------
# PATIENT LIST
# --------------------------------------------------

@login_required
def patient_list(request):
    q = request.GET.get("q", "").strip()

    patients = Patient.objects.all()

    if q:
        patients = patients.filter(
            Q(name__icontains=q)
            | Q(op_number__icontains=q)
            | Q(ip_number__icontains=q)
            | Q(phone__icontains=q)
        )

    return render(
        request,
        "clinic/patient_list.html",
        {
            "patients": patients,
            "q": q,
        }
    )


# --------------------------------------------------
# CREATE PATIENT
# --------------------------------------------------

@login_required
def patient_create(request):

    if request.method == "POST":

        op_number = request.POST.get("op_number", "").strip()
        name = request.POST.get("name", "").strip()

        # Validate OP number
        if not op_number:
            messages.error(request, "OP number is required.")
            return render(
                request,
                "clinic/patient_form.html",
                patient_form_context(request.POST)
            )

        # Check duplicate OP number
        if Patient.objects.filter(op_number=op_number).exists():
            messages.error(
                request,
                f"OP number '{op_number}' is already registered. "
                "Please enter a different OP number."
            )

            return render(
                request,
                "clinic/patient_form.html",
                patient_form_context(request.POST)
            )

        # Validate patient name
        if not name:
            messages.error(request, "Patient name is required.")

            return render(
                request,
                "clinic/patient_form.html",
                patient_form_context(request.POST)
            )

        # Validate age
        try:
            age_raw = request.POST.get("age", "").strip()
            age = int(age_raw) if age_raw else None

            if age is not None and not (0 <= age <= 125):
                raise ValueError

        except ValueError:
            messages.error(
                request,
                "Enter a valid age between 0 and 125."
            )

            return render(
                request,
                "clinic/patient_form.html",
                patient_form_context(request.POST)
            )

        # Admission details
        is_admitted = request.POST.get("is_admitted") == "on"

        ip_number = request.POST.get("ip_number", "").strip() or None

        if not is_admitted:
            ip_number = None

        # Check duplicate IP number
        if ip_number and Patient.objects.filter(ip_number=ip_number).exists():
            messages.error(
                request,
                f"IP number '{ip_number}' is already in use."
            )

            return render(
                request,
                "clinic/patient_form.html",
                patient_form_context(request.POST)
            )

        # Validate admission dates
        admission_date_raw = request.POST.get("admission_date", "").strip()
        discharge_date_raw = request.POST.get("discharge_date", "").strip()

        admission_date = None
        discharge_date = None

        if is_admitted:
            if admission_date_raw:
                admission_date = parse_date(admission_date_raw)

                if admission_date is None:
                    messages.error(request, "Enter a valid admission date.")
                    return render(
                        request,
                        "clinic/patient_form.html",
                        patient_form_context(request.POST)
                    )

            if discharge_date_raw:
                discharge_date = parse_date(discharge_date_raw)

                if discharge_date is None:
                    messages.error(request, "Enter a valid discharge date.")
                    return render(
                        request,
                        "clinic/patient_form.html",
                        patient_form_context(request.POST)
                    )

        # Save patient
        try:
            with transaction.atomic():

                patient = Patient.objects.create(
                    op_number=op_number,
                    name=name,
                    age=age,
                    gender=request.POST.get("gender", ""),
                    phone=request.POST.get("phone", "").strip(),
                    alternative_phone = request.POST.get("alternative_phone", "").strip(),
                    email=request.POST.get("email", "").strip(),
                    address=request.POST.get("address", "").strip(),

                    is_admitted=is_admitted,
                    ip_number=ip_number,

                    room_number=(
                        request.POST.get("room_number", "").strip()
                        if is_admitted else ""
                    ),

                    admission_date=admission_date,
                    discharge_date=discharge_date,

                    consulting_doctor=(
                        request.POST.get("consulting_doctor", "").strip()
                        if is_admitted else ""
                    ),
                )

        except IntegrityError:
            messages.error(
                request,
                "The OP number or IP number is already registered. "
                "Please check and try again."
            )

            return render(
                request,
                "clinic/patient_form.html",
                patient_form_context(request.POST)
            )

        messages.success(
            request,
            f"Patient registered successfully. OP Number: {patient.op_number}"
        )

        return redirect("patient_detail", pk=patient.pk)

    return render(
        request,
        "clinic/patient_form.html",
        patient_form_context()
    )


# --------------------------------------------------
# PATIENT DETAIL
# --------------------------------------------------

@login_required
def patient_detail(request, pk):

    patient = get_object_or_404(Patient, pk=pk)

    bills = patient.bills.all()

    return render(
        request,
        "clinic/patient_detail.html",
        {
            "patient": patient,
            "bills": bills,
        }
    )


# --------------------------------------------------
# TREATMENT LIST
# --------------------------------------------------

@login_required
def treatment_list(request):

    return render(
        request,
        "clinic/treatment_list.html",
        {
            "items": Treatment.objects.all()
        }
    )


# --------------------------------------------------
# MEDICINE LIST
# --------------------------------------------------

@login_required
def medicine_list(request):

    return render(
        request,
        "clinic/medicine_list.html",
        {
            "items": Medicine.objects.all()
        }
    )

def validate_bill_unit_price(raw_price):
    try:
        price = Decimal(str(raw_price).strip())
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("Please enter a valid unit price for every item.")

    if not price.is_finite() or price < 0:
        raise ValueError("Unit price cannot be negative or invalid.")

    if price.as_tuple().exponent < -2:
        raise ValueError("Unit price can have a maximum of 2 decimal places.")

    if price >= Decimal("100000000"):
        raise ValueError("Unit price is too large.")

    return price


# --------------------------------------------------
# CREATE BILL
# --------------------------------------------------

@login_required
def create_bill(request, bill_type):

    if bill_type not in ("treatment", "medicine"):
        return redirect("dashboard")

    patients = Patient.objects.all().order_by("name")

    if bill_type == "treatment":
        catalogue = Treatment.objects.filter(
            active=True
        ).order_by("name")

    else:
        catalogue = Medicine.objects.filter(
            active=True
        ).annotate(
            numeric_code=Cast("medicine_code", IntegerField())
        ).order_by(
            "numeric_code", "name"
        )

    if request.method == "POST":

        patient_mode = request.POST.get(
            "patient_mode", "existing"
        )

        patient = None

        try:
            with transaction.atomic():

                # ----------------------------------
                # MEDICINE BILL NUMBER
                # ----------------------------------

                manual_bill_number = ""

                if bill_type == "medicine":

                    manual_bill_number = request.POST.get(
                        "bill_number", ""
                    ).strip()

                    if not manual_bill_number:
                        raise ValueError(
                            "Please enter the medicine bill number."
                        )

                    if len(manual_bill_number) > 32:
                        raise ValueError(
                            "Medicine bill number cannot exceed 32 characters."
                        )

                    if Bill.objects.filter(
                        bill_number=manual_bill_number
                    ).exists():
                        raise ValueError(
                            f"Bill number '{manual_bill_number}' "
                            "already exists. Please enter a different number."
                        )

                # ----------------------------------
                # NEW PATIENT
                # ----------------------------------

                if patient_mode == "new":

                    new_op_number = request.POST.get(
                        "new_op_number", ""
                    ).strip()

                    name = request.POST.get(
                        "new_name", ""
                    ).strip()

                    if not new_op_number:
                        raise ValueError(
                            "Enter the new patient's OP number."
                        )

                    if Patient.objects.filter(
                        op_number=new_op_number
                    ).exists():
                        raise ValueError(
                            f"OP number '{new_op_number}' is already registered."
                        )

                    if not name:
                        raise ValueError(
                            "Enter the new patient's name."
                        )

                    age_text = request.POST.get(
                        "new_age", ""
                    ).strip()

                    try:
                        age = int(age_text) if age_text else None
                    except ValueError:
                        raise ValueError(
                            "Enter a valid patient age."
                        )

                    if age is not None and not 0 <= age <= 125:
                        raise ValueError(
                            "Enter a valid patient age between 0 and 125."
                        )

                    admitted = (
                        request.POST.get("new_is_admitted") == "on"
                    )

                    new_ip_number = (
                        request.POST.get(
                            "new_ip_number", ""
                        ).strip() or None
                    ) if admitted else None

                    if new_ip_number and Patient.objects.filter(
                        ip_number=new_ip_number
                    ).exists():
                        raise ValueError(
                            f"IP number '{new_ip_number}' is already in use."
                        )

                    admission_date_raw = request.POST.get(
                        "new_admission_date", ""
                    ).strip()

                    discharge_date_raw = request.POST.get(
                        "new_discharge_date", ""
                    ).strip()

                    admission_date = (
                        parse_date(admission_date_raw)
                        if admitted and admission_date_raw else None
                    )

                    discharge_date = (
                        parse_date(discharge_date_raw)
                        if admitted and discharge_date_raw else None
                    )

                    if admitted and admission_date_raw and not admission_date:
                        raise ValueError(
                            "Enter a valid admission date."
                        )

                    if admitted and discharge_date_raw and not discharge_date:
                        raise ValueError(
                            "Enter a valid discharge date."
                        )

                    if admission_date and discharge_date:
                        if discharge_date < admission_date:
                            raise ValueError(
                                "Discharge date cannot be before admission date."
                            )

                    patient = Patient.objects.create(
                        op_number=new_op_number,
                        name=name,
                        age=age,
                        gender=request.POST.get("new_gender", ""),
                        phone=request.POST.get(
                            "new_phone", ""
                        ).strip(),
                        alternative_phone=request.POST.get(
                            "alternative_phone", ""
                        ).strip(),
                        address=request.POST.get(
                            "new_address", ""
                        ).strip(),
                        is_admitted=admitted,
                        ip_number=new_ip_number,
                        room_number=(
                            request.POST.get(
                                "new_room_number", ""
                            ).strip()
                            if admitted else ""
                        ),
                        admission_date=admission_date,
                        discharge_date=discharge_date,
                        consulting_doctor=(
                            request.POST.get(
                                "new_consulting_doctor", ""
                            ).strip()
                            if admitted else ""
                        ),
                    )

                # ----------------------------------
                # EXISTING PATIENT
                # ----------------------------------

                else:

                    patient_id = request.POST.get(
                        "patient_id", ""
                    ).strip()

                    if not patient_id:
                        raise ValueError(
                            "Select a patient."
                        )

                    patient = Patient.objects.get(
                        pk=patient_id
                    )

                # ----------------------------------
                # BILL ITEMS
                # ----------------------------------

                selected_ids = request.POST.getlist("item_id")
                quantities = request.POST.getlist("quantity")
                prices = request.POST.getlist("unit_price")

                if not selected_ids:
                    raise ValueError(
                        "Add at least one item to the bill."
                    )

                if not (
                    len(selected_ids)
                    == len(quantities)
                    == len(prices)
                ):
                    raise ValueError(
                        "Bill item details are incomplete. Please try again."
                    )

                # ----------------------------------
                # CREATE BILL
                # ----------------------------------

                bill = Bill.objects.create(
                    bill_number=manual_bill_number,
                    bill_type=bill_type,
                    patient=patient,
                    discount=Decimal("0.00"),
                    amount_paid=Decimal("0.00"),
                    payment_method=request.POST.get(
                        "payment_method", "Cash"
                    ),
                    notes=request.POST.get(
                        "notes", ""
                    ).strip(),
                    created_by=request.user,
                )

                subtotal = Decimal("0.00")

                # ----------------------------------
                # PROCESS BILL ITEMS
                # ----------------------------------

                for item_id, quantity_text, price_raw in zip(
                    selected_ids, quantities, prices
                ):

                    try:
                        quantity = int(quantity_text)
                    except (ValueError, TypeError):
                        raise ValueError(
                            "Quantity must be a positive whole number."
                        )

                    if quantity < 1:
                        raise ValueError(
                            "Quantity must be at least 1."
                        )

                    if quantity > 2147483647:
                        raise ValueError(
                            "Quantity is too large."
                        )

                    unit_price = validate_bill_unit_price(
                        price_raw
                    )

                    # Treatment item
                    if bill_type == "treatment":

                        item = Treatment.objects.select_for_update().get(
                            pk=item_id,
                            active=True
                        )

                    # Medicine item
                    else:

                        item = Medicine.objects.select_for_update().get(
                            pk=item_id,
                            active=True
                        )

                        if item.stock_quantity < quantity:
                            raise ValueError(
                                f"Not enough stock for {item.name}. "
                                f"Available: {item.stock_quantity}."
                            )

                        # Deduct medicine stock
                        item.stock_quantity -= quantity

                        item.save(
                            update_fields=["stock_quantity"]
                        )

                    # Calculate item total
                    line_total = unit_price * quantity

                    if line_total > Decimal("9999999999.99"):
                        raise ValueError(
                            "Bill item total is too large."
                        )

                    BillItem.objects.create(
                        bill=bill,
                        item_name=item.name,
                        quantity=quantity,
                        unit_price=unit_price,
                        line_total=line_total,
                    )

                    subtotal += line_total

                    if subtotal > Decimal("9999999999.99"):
                        raise ValueError(
                            "Bill subtotal is too large."
                        )

                # ----------------------------------
                # DISCOUNT AND PAYMENT
                # ----------------------------------

                try:
                    discount = Decimal(
                        request.POST.get("discount", "0") or "0"
                    )

                    amount_paid = Decimal(
                        request.POST.get("amount_paid", "0") or "0"
                    )

                except (InvalidOperation, ValueError):
                    raise ValueError(
                        "Enter valid discount and payment amounts."
                    )

                if (
                    not discount.is_finite()
                    or not amount_paid.is_finite()
                ):
                    raise ValueError(
                        "Enter valid discount and payment amounts."
                    )

                if (
                    discount < 0
                    or amount_paid < 0
                    or discount.as_tuple().exponent < -2
                    or amount_paid.as_tuple().exponent < -2
                ):
                    raise ValueError(
                        "Enter valid non-negative amounts "
                        "with at most 2 decimal places."
                    )

                if discount > subtotal:
                    raise ValueError(
                        "Discount cannot be greater than the subtotal."
                    )

                total = subtotal - discount

                if amount_paid > total:
                    raise ValueError(
                        "Amount paid cannot exceed the bill total."
                    )

                # ----------------------------------
                # SAVE FINAL BILL TOTALS
                # ----------------------------------

                bill.subtotal = subtotal
                bill.discount = discount
                bill.total = total
                bill.amount_paid = amount_paid

                bill.save()

        # ----------------------------------
        # ERROR HANDLING
        # ----------------------------------

        except Patient.DoesNotExist:

            messages.error(
                request,
                "The selected patient could not be found."
            )

            return render(
                request,
                "clinic/bill_form.html",
                {
                    "bill_type": bill_type,
                    "patients": patients,
                    "catalogue": catalogue,
                    "form_data": request.POST,
                }
            )

        except (
            ValueError,
            Treatment.DoesNotExist,
            Medicine.DoesNotExist
        ) as exc:

            messages.error(request, str(exc))

            return render(
                request,
                "clinic/bill_form.html",
                {
                    "bill_type": bill_type,
                    "patients": patients,
                    "catalogue": catalogue,
                    "form_data": request.POST,
                }
            )

        except IntegrityError:

            messages.error(
                request,
                "A database conflict occurred. "
                "The bill was not created. Please check the entered details."
            )

            return render(
                request,
                "clinic/bill_form.html",
                {
                    "bill_type": bill_type,
                    "patients": patients,
                    "catalogue": catalogue,
                    "form_data": request.POST,
                }
            )

        # ----------------------------------
        # SUCCESS
        # ----------------------------------

        messages.success(
            request,
            f"{bill.get_bill_type_display()} bill "
            f"{bill.bill_number} generated successfully."
        )

        return redirect(
            "bill_detail",
            pk=bill.pk
        )

    # ----------------------------------
    # GET REQUEST
    # ----------------------------------

    return render(
        request,
        "clinic/bill_form.html",
        {
            "bill_type": bill_type,
            "patients": patients,
            "catalogue": catalogue,
            "form_data": {},
        }
    )

# --------------------------------------------------
# BILL LIST
# --------------------------------------------------

@login_required
def bill_list(request):

    q = request.GET.get("q", "").strip()
    bill_type = request.GET.get("type", "").strip()

    bills = Bill.objects.select_related("patient").all()

    if q:
        bills = bills.filter(
            Q(bill_number__icontains=q)
            | Q(patient__name__icontains=q)
            | Q(patient__op_number__icontains=q)
            | Q(patient__phone__icontains=q)
        )

    if bill_type in ("treatment", "medicine"):
        bills = bills.filter(bill_type=bill_type)

    return render(
        request,
        "clinic/bill_list.html",
        {
            "bills": bills,
            "q": q,
            "bill_type": bill_type,
        }
    )


# --------------------------------------------------
# BILL DETAIL
# --------------------------------------------------

@login_required
def bill_detail(request, pk):

    bill = get_object_or_404(
        Bill.objects.select_related(
            "patient",
            "created_by"
        ).prefetch_related("items"),
        pk=pk
    )

    return render(
        request,
        "clinic/bill_detail.html",
        {
            "bill": bill
        }
    )



# --------------------------------------------------
# EDIT PATIENT
# --------------------------------------------------

@login_required
def patient_edit(request, pk):

    patient = get_object_or_404(Patient, pk=pk)

    if request.method == "POST":

        op_number = request.POST.get("op_number", "").strip()
        name = request.POST.get("name", "").strip()

        if not op_number:
            messages.error(request, "OP number is required.")

        elif Patient.objects.filter(
            op_number=op_number
        ).exclude(pk=patient.pk).exists():

            messages.error(
                request,
                f"OP number '{op_number}' is already registered."
            )

        elif not name:
            messages.error(request, "Patient name is required.")

        else:
            try:
                age_raw = request.POST.get("age", "").strip()
                age = int(age_raw) if age_raw else None

                if age is not None and not 0 <= age <= 125:
                    raise ValueError("Enter a valid age between 0 and 125.")

                gender = request.POST.get("gender", "")

                if gender and gender not in dict(Patient.GENDER_CHOICES):
                    raise ValueError("Select a valid gender.")

                is_admitted = request.POST.get("is_admitted") == "on"

                ip_number = (
                    request.POST.get("ip_number", "").strip() or None
                ) if is_admitted else None

                if ip_number and Patient.objects.filter(
                    ip_number=ip_number
                ).exclude(pk=patient.pk).exists():

                    raise ValueError(
                        f"IP number '{ip_number}' is already in use."
                    )

                admission_date_raw = request.POST.get(
                    "admission_date", ""
                ).strip()

                discharge_date_raw = request.POST.get(
                    "discharge_date", ""
                ).strip()

                admission_date = (
                    parse_date(admission_date_raw)
                    if is_admitted and admission_date_raw else None
                )

                discharge_date = (
                    parse_date(discharge_date_raw)
                    if is_admitted and discharge_date_raw else None
                )

                if is_admitted and admission_date_raw and not admission_date:
                    raise ValueError("Enter a valid admission date.")

                if is_admitted and discharge_date_raw and not discharge_date:
                    raise ValueError("Enter a valid discharge date.")

                if admission_date and discharge_date:
                    if discharge_date < admission_date:
                        raise ValueError(
                            "Discharge date cannot be before admission date."
                        )

                patient.op_number = op_number
                patient.name = name
                patient.age = age
                patient.gender = gender
                patient.phone = request.POST.get("phone", "").strip()
                patient.alternative_phone = (
                    request.POST.get("alternative_phone", "").strip() or None
                )
                patient.email = request.POST.get("email", "").strip()
                patient.address = request.POST.get("address", "").strip()

                patient.is_admitted = is_admitted
                patient.ip_number = ip_number

                patient.room_number = (
                    request.POST.get("room_number", "").strip()
                    if is_admitted else ""
                )

                patient.admission_date = admission_date
                patient.discharge_date = discharge_date

                patient.consulting_doctor = (
                    request.POST.get("consulting_doctor", "").strip()
                    if is_admitted else ""
                )

                patient.save()

                messages.success(
                    request,
                    "Patient details updated successfully."
                )

                return redirect("patient_detail", pk=patient.pk)

            except ValueError as exc:
                messages.error(request, str(exc))

            except IntegrityError:
                messages.error(
                    request,
                    "OP number or IP number already exists."
                )

    form_data = {
        "op_number": patient.op_number,
        "name": patient.name,
        "age": patient.age,
        "gender": patient.gender,
        "phone": patient.phone,
        "alternative_phone": patient.alternative_phone or "",
        "email": patient.email,
        "address": patient.address,
        "is_admitted": patient.is_admitted,
        "ip_number": patient.ip_number or "",
        "room_number": patient.room_number,
        "admission_date": (
            patient.admission_date.isoformat()
            if patient.admission_date else ""
        ),
        "discharge_date": (
            patient.discharge_date.isoformat()
            if patient.discharge_date else ""
        ),
        "consulting_doctor": patient.consulting_doctor,
    }

    return render(
        request,
        "clinic/patient_edit.html",
        {
            "patient": patient,
            "form_data": form_data,
            "gender_choices": Patient.GENDER_CHOICES,
        }
    )



# ==================================================
# EDIT TREATMENT
# ==================================================

@login_required
def treatment_edit(request, pk):
    item = get_object_or_404(Treatment, pk=pk)

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        description = request.POST.get("description", "").strip()
        price_raw = request.POST.get("price", "0").strip()
        active = request.POST.get("active") == "on"

        try:
            if not name:
                raise ValueError("Treatment name is required.")

            if Treatment.objects.filter(name__iexact=name).exclude(pk=pk).exists():
                raise ValueError("This treatment name already exists.")

            price = Decimal(price_raw)

            if not price.is_finite() or price < 0:
                raise ValueError("Enter a valid treatment price.")

            if price.as_tuple().exponent < -2:
                raise ValueError("Price can have a maximum of 2 decimal places.")

            if price >= Decimal("100000000"):
                raise ValueError("Treatment price is too large.")

            item.name = name
            item.description = description
            item.price = price
            item.active = active
            item.save()

            messages.success(request, "Treatment updated successfully.")
            return redirect("treatment_list")

        except (ValueError, InvalidOperation) as exc:
            messages.error(request, str(exc))

    form_data = {
        "name": request.POST.get("name", item.name) if request.method == "POST" else item.name,
        "description": request.POST.get("description", item.description) if request.method == "POST" else item.description,
        "price": request.POST.get("price", str(item.price)) if request.method == "POST" else item.price,
        "active": (
            request.POST.get("active") == "on"
            if request.method == "POST"
            else item.active
        ),
    }

    return render(request, "clinic/treatment_edit.html", {
        "item": item,
        "form_data": form_data,
    })


# ==================================================
# EDIT MEDICINE
# ==================================================

@login_required
def medicine_edit(request, pk):
    item = get_object_or_404(Medicine, pk=pk)

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        medicine_code = request.POST.get("medicine_code", "").strip()
        unit = request.POST.get("unit", "").strip()
        price_raw = request.POST.get("price", "0").strip()
        stock_raw = request.POST.get("stock_quantity", "0").strip()
        active = request.POST.get("active") == "on"

        try:
            if not name:
                raise ValueError("Medicine name is required.")

            if Medicine.objects.filter(name__iexact=name).exclude(pk=pk).exists():
                raise ValueError("This medicine name already exists.")

            if not unit:
                raise ValueError("Medicine unit is required.")

            price = Decimal(price_raw)
            stock = int(stock_raw)

            if not price.is_finite() or price < 0:
                raise ValueError("Enter a valid medicine price.")

            if price.as_tuple().exponent < -2:
                raise ValueError("Price can have a maximum of 2 decimal places.")

            if price >= Decimal("100000000"):
                raise ValueError("Medicine price is too large.")

            if stock < 0:
                raise ValueError("Stock cannot be negative.")

            if len(name) > 150 or len(medicine_code) > 40 or len(unit) > 30:
                raise ValueError("One or more fields exceed the allowed length.")

            item.name = name
            item.medicine_code = medicine_code
            item.unit = unit
            item.price = price
            item.stock_quantity = stock
            item.active = active
            item.save()

            messages.success(request, "Medicine updated successfully.")
            return redirect("medicine_list")

        except (ValueError, InvalidOperation) as exc:
            messages.error(request, str(exc))

    form_data = {
        "name": request.POST.get("name", item.name) if request.method == "POST" else item.name,
        "medicine_code": request.POST.get("medicine_code", item.medicine_code) if request.method == "POST" else item.medicine_code,
        "unit": request.POST.get("unit", item.unit) if request.method == "POST" else item.unit,
        "price": request.POST.get("price", str(item.price)) if request.method == "POST" else item.price,
        "stock_quantity": request.POST.get("stock_quantity", str(item.stock_quantity)) if request.method == "POST" else item.stock_quantity,
        "active": (
            request.POST.get("active") == "on"
            if request.method == "POST"
            else item.active
        ),
    }

    return render(request, "clinic/medicine_edit.html", {
        "item": item,
        "form_data": form_data,
    })


# ==================================================
# EDIT BILL
# ==================================================



@login_required
def bill_edit(request, pk):

    bill = get_object_or_404(
        Bill.objects.select_related("patient").prefetch_related("items"),
        pk=pk
    )

    patients = Patient.objects.all().order_by("name")

    if bill.bill_type == "treatment":
        catalogue = Treatment.objects.filter(
            active=True
        ).order_by("name")
    else:
        catalogue = Medicine.objects.filter(active=True).annotate(
            numeric_code=Cast("medicine_code", IntegerField())
        ).order_by("numeric_code", "name")

    if request.method == "POST":

        try:
            with transaction.atomic():

                # Lock the bill while editing.
                bill = Bill.objects.select_for_update().get(pk=pk)

                # ----------------------------------
                # VALIDATE BILL NUMBER
                # ----------------------------------

                edited_bill_number = request.POST.get(
                    "bill_number", ""
                ).strip()

                if not edited_bill_number:
                    raise ValueError("Bill number is required.")

                if len(edited_bill_number) > 32:
                    raise ValueError(
                        "Bill number cannot exceed 32 characters."
                    )

                if Bill.objects.filter(
                    bill_number=edited_bill_number
                ).exclude(pk=bill.pk).exists():
                    raise ValueError(
                        f"Bill number '{edited_bill_number}' already exists. "
                        "Please enter a different number."
                    )

                # ----------------------------------
                # VALIDATE PATIENT
                # ----------------------------------

                patient_id = request.POST.get(
                    "patient_id", ""
                ).strip()

                if not patient_id:
                    raise ValueError("Please select a patient.")

                patient = Patient.objects.get(pk=patient_id)

                # ----------------------------------
                # GET BILL ITEMS
                # ----------------------------------

                selected_ids = request.POST.getlist("item_id")
                quantities = request.POST.getlist("quantity")
                prices = request.POST.getlist("unit_price")

                if not selected_ids:
                    raise ValueError("Add at least one item to the bill.")

                if not (
                    len(selected_ids) == len(quantities) == len(prices)
                ):
                    raise ValueError(
                        "Bill item details are incomplete. Please try again."
                    )

                # ----------------------------------
                # DISCOUNT AND PAYMENT
                # ----------------------------------

                try:
                    discount = Decimal(
                        request.POST.get("discount", "0") or "0"
                    )

                    amount_paid = Decimal(
                        request.POST.get("amount_paid", "0") or "0"
                    )

                except (InvalidOperation, ValueError):
                    raise ValueError(
                        "Enter valid discount and payment amounts."
                    )

                if not discount.is_finite() or not amount_paid.is_finite():
                    raise ValueError(
                        "Enter valid discount and payment amounts."
                    )

                if (
                    discount < 0
                    or amount_paid < 0
                    or discount.as_tuple().exponent < -2
                    or amount_paid.as_tuple().exponent < -2
                ):
                    raise ValueError(
                        "Enter valid non-negative amounts with at most 2 decimal places."
                    )

                # ----------------------------------
                # VALIDATE UPDATED ITEMS
                # ----------------------------------

                new_items = []
                subtotal = Decimal("0.00")

                for item_id, quantity_text, price_raw in zip(
                    selected_ids, quantities, prices
                ):

                    try:
                        quantity = int(quantity_text)
                    except (ValueError, TypeError):
                        raise ValueError(
                            "Quantity must be a positive whole number."
                        )

                    if quantity < 1:
                        raise ValueError(
                            "Quantity must be at least 1."
                        )

                    if quantity > 2147483647:
                        raise ValueError("Quantity is too large.")

                    unit_price = validate_bill_unit_price(price_raw)

                    if bill.bill_type == "treatment":

                        item = Treatment.objects.select_for_update().get(
                            pk=item_id,
                            active=True
                        )

                    else:

                        item = Medicine.objects.select_for_update().get(
                            pk=item_id,
                            active=True
                        )

                    line_total = unit_price * quantity

                    if line_total > Decimal("9999999999.99"):
                        raise ValueError("Bill item total is too large.")

                    new_items.append({
                        "item": item,
                        "quantity": quantity,
                        "unit_price": unit_price,
                        "line_total": line_total,
                    })

                    subtotal += line_total

                    if subtotal > Decimal("9999999999.99"):
                        raise ValueError("Bill subtotal is too large.")

                if discount > subtotal:
                    raise ValueError(
                        "Discount cannot be greater than the subtotal."
                    )

                total = subtotal - discount

                if amount_paid > total:
                    raise ValueError(
                        "Amount paid cannot exceed the bill total."
                    )

                # ----------------------------------
                # RESTORE AND UPDATE MEDICINE STOCK
                # ----------------------------------

                if bill.bill_type == "medicine":

                    old_items = list(bill.items.all())
                    old_medicine_quantities = {}

                    for old_item in old_items:

                        try:
                            medicine = Medicine.objects.select_for_update().get(
                                name=old_item.item_name
                            )

                        except Medicine.DoesNotExist:
                            raise ValueError(
                                f"Cannot edit this bill because medicine "
                                f"'{old_item.item_name}' no longer exists "
                                f"in the medicine catalogue."
                            )

                        old_medicine_quantities[medicine.pk] = (
                            old_medicine_quantities.get(medicine.pk, 0)
                            + old_item.quantity
                        )

                    # Restore original quantities.
                    for medicine_id, old_quantity in (
                        old_medicine_quantities.items()
                    ):

                        medicine = Medicine.objects.select_for_update().get(
                            pk=medicine_id
                        )

                        medicine.stock_quantity += old_quantity

                        medicine.save(
                            update_fields=["stock_quantity"]
                        )

                    # Calculate updated quantities.
                    new_medicine_quantities = {}

                    for entry in new_items:

                        medicine = entry["item"]

                        new_medicine_quantities[medicine.pk] = (
                            new_medicine_quantities.get(medicine.pk, 0)
                            + entry["quantity"]
                        )

                    # Check available stock after restoration.
                    for medicine_id, new_quantity in (
                        new_medicine_quantities.items()
                    ):

                        medicine = Medicine.objects.select_for_update().get(
                            pk=medicine_id
                        )

                        if medicine.stock_quantity < new_quantity:
                            raise ValueError(
                                f"Not enough stock for {medicine.name}. "
                                f"Available: {medicine.stock_quantity}."
                            )

                    # Deduct updated quantities.
                    for medicine_id, new_quantity in (
                        new_medicine_quantities.items()
                    ):

                        medicine = Medicine.objects.select_for_update().get(
                            pk=medicine_id
                        )

                        medicine.stock_quantity -= new_quantity

                        medicine.save(
                            update_fields=["stock_quantity"]
                        )

                # ----------------------------------
                # UPDATE BILL
                # ----------------------------------

                bill.bill_number = edited_bill_number
                bill.patient = patient
                bill.discount = discount
                bill.subtotal = subtotal
                bill.total = total
                bill.amount_paid = amount_paid

                bill.payment_method = request.POST.get(
                    "payment_method", "Cash"
                )

                bill.notes = request.POST.get(
                    "notes", ""
                ).strip()

                bill.save()

                # Replace previous bill items.
                bill.items.all().delete()

                for entry in new_items:

                    BillItem.objects.create(
                        bill=bill,
                        item_name=entry["item"].name,
                        quantity=entry["quantity"],
                        unit_price=entry["unit_price"],
                        line_total=entry["line_total"],
                    )

        except Patient.DoesNotExist:

            messages.error(
                request,
                "The selected patient was not found."
            )

        except (Treatment.DoesNotExist, Medicine.DoesNotExist):

            messages.error(
                request,
                "One of the selected catalogue items could not be found."
            )

        except ValueError as exc:

            messages.error(request, str(exc))

        except IntegrityError:

            messages.error(
                request,
                "A database error occurred. The bill was not updated."
            )

        else:

            messages.success(
                request,
                f"Bill {bill.bill_number} updated successfully."
            )

            return redirect("bill_detail", pk=bill.pk)

        bill.refresh_from_db()

    bill_items = bill.items.all()

    # Preserve the entered bill number if validation fails.
    form_data = {
        "bill_number": (
            request.POST.get("bill_number", bill.bill_number)
            if request.method == "POST"
            else bill.bill_number
        )
    }

    return render(
        request,
        "clinic/bill_edit.html",
        {
            "bill": bill,
            "patients": patients,
            "catalogue": catalogue,
            "bill_items": bill_items,
            "bill_type": bill.bill_type,
            "payment_methods": Bill._meta.get_field("payment_method").choices,
            "form_data": form_data,
        }
    )

from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from django.contrib import messages

# Import your existing Bill model
from .models import Bill


@login_required
@require_POST
def bill_delete(request, pk):
    bill = get_object_or_404(Bill, pk=pk)

    bill.delete()

    messages.success(request, "Bill deleted successfully.")

    return redirect('bill_list')