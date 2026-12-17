from django import forms

from .models import Customer
from .services import parse_numbers

NUMBERS_HELP = "Номера через пробел, запятую или с новой строки"


class ShipForm(forms.Form):
    customer = forms.ModelChoiceField(Customer.objects.all(), label="Клиент")


class VisitForm(forms.Form):
    customer = forms.ModelChoiceField(Customer.objects.all(), label="Клиент")
    returned = forms.CharField(
        label="Забрали пустые",
        required=False,
        help_text=NUMBERS_HELP,
        widget=forms.Textarea(attrs={"rows": 3, "inputmode": "numeric"}),
    )
    shipped = forms.CharField(
        label="Привезли полные",
        required=False,
        help_text=NUMBERS_HELP,
        widget=forms.Textarea(attrs={"rows": 3, "inputmode": "numeric"}),
    )

    def clean_returned(self) -> list[str]:
        return parse_numbers(self.cleaned_data["returned"])

    def clean_shipped(self) -> list[str]:
        return parse_numbers(self.cleaned_data["shipped"])
