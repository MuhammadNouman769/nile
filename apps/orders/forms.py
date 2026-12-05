import re
from django import forms
from .models import City


def clean_phone(value):
    digits = re.sub(r"[\s\-()+]", "", value)
    if not (digits.isdigit() and 10 <= len(digits) <= 15):
        raise forms.ValidationError("Enter a valid phone number.")
    # +92 300..., 0092 300... and 0300... are the same Pakistani number
    if digits.startswith("0092"):
        digits = digits[2:]
    if digits.startswith("92") and len(digits) == 12:
        digits = "0" + digits[2:]
    return digits


class CheckoutForm(forms.Form):
    name = forms.CharField(max_length=80)
    phone = forms.CharField(max_length=20)
    email = forms.EmailField(required=False)
    city = forms.ModelChoiceField(queryset=City.objects.filter(is_active=True))
    address = forms.CharField(max_length=250)
    method = forms.ChoiceField(label="Payment method", choices=[("cash", "Cash on delivery"), ("bank", "Bank transfer"), ("online", "Online (team will share payment details)")])
    schedule = forms.ChoiceField(label="Delivery", required=False, choices=[("once", "One time"), ("daily", "Daily"), ("weekly", "Weekly"), ("monthly", "Monthly")],
                                 help_text="For repeat delivery our team confirms the days with you. This places the first order.")
    notes = forms.CharField(max_length=300, required=False)

    def clean_phone(self):
        return clean_phone(self.cleaned_data["phone"])
