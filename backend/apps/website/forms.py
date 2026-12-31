from django import forms

from .models import PilotEnquiry

INTERESTS = [
    ("pilot", "Pilot with synthetic data"),
    ("partner", "Integration partner"),
    ("investor", "Investor"),
    ("other", "Other"),
]


class PilotEnquiryForm(forms.ModelForm):
    interest = forms.ChoiceField(choices=INTERESTS)
    website = forms.URLField(  # honeypot: hidden for humans, attractive for bots
        required=False,
        widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off", "aria-hidden": "true"}),
    )

    class Meta:
        model = PilotEnquiry
        fields = ["organisation", "name", "email", "role", "interest", "message"]
        widgets = {"message": forms.Textarea(attrs={"rows": 5})}

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("website"):
            raise forms.ValidationError("Invalid submission.")  # generic: bots learn nothing
        return cleaned
