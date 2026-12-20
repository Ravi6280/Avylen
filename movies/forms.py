from decimal import Decimal

from django import forms


RATING_CHOICES = [
    (f"{value / 2:.1f}", f"{value / 2:.1f} / 5")
    for value in range(1, 11)
]


class RatingForm(forms.Form):
    rating = forms.DecimalField(
        min_value=Decimal("0.5"),
        max_value=Decimal("5.0"),
        decimal_places=1,
        widget=forms.Select(choices=RATING_CHOICES, attrs={"class": "rating-select"}),
    )

    def clean_rating(self):
        rating = self.cleaned_data["rating"]
        if rating * 2 != (rating * 2).to_integral_value():
            raise forms.ValidationError("Choose a rating in 0.5-star increments.")
        return rating
