from django import forms

from .models import Run, TestCase

LANGUAGE_CHOICES = [("fr", "Français"), ("ary", "Darija")]


class NewRunForm(forms.Form):
    mode = forms.ChoiceField(choices=Run.MODES, initial="strict")
    languages = forms.MultipleChoiceField(
        choices=LANGUAGE_CHOICES, initial=["fr", "ary"], widget=forms.CheckboxSelectMultiple,
        error_messages={"required": "Choisissez au moins une langue."},
    )
    call_limit = forms.IntegerField(min_value=1, max_value=100000, initial=400, label="Appels maximum")

    def clean(self):
        data = super().clean()
        languages = data.get("languages")
        if languages and not TestCase.objects.filter(
            set_version="v1", language__in=languages
        ).exists():
            raise forms.ValidationError("Le jeu de questions est vide pour ces langues.")
        return data
