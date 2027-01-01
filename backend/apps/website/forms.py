from apps.website.translations import translate
from django import forms

from .models import PilotEnquiry

INTERESTS = ["pilot", "partner", "investor", "other"]


class PilotEnquiryForm(forms.ModelForm):
    interest = forms.ChoiceField(choices=[])  # filled in __init__, in the visitor's language
    website = forms.URLField(  # honeypot: hidden for humans, attractive for bots
        required=False,
        widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off", "aria-hidden": "true"}),
    )

    def __init__(self, *args, language: str = "en", **kwargs):
        super().__init__(*args, **kwargs)
        text = lambda key: translate(language, key)  # noqa: E731
        errors = {"required": text("form.required"), "invalid": text("form.email_invalid")}
        self.fields["interest"].choices = [(key, text(f"form.interest.{key}")) for key in INTERESTS]
        for name, field in self.fields.items():
            if name != "website":  # the honeypot stays invisible and untranslated
                field.label = text(f"form.{name}")
                field.error_messages = errors

    class Meta:
        model = PilotEnquiry
        fields = ["organisation", "name", "email", "role", "interest", "message"]
        widgets = {"message": forms.Textarea(attrs={"rows": 5})}

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("website"):
            raise forms.ValidationError("Invalid submission.")  # generic: bots learn nothing
        return cleaned
