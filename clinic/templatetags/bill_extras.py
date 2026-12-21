from decimal import Decimal, ROUND_HALF_UP
from django import template
from num2words import num2words

register = template.Library()


@register.filter
def rupees_in_words(value):
    if value is None or value == "":
        return ""

    amount = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    rupees = int(amount)
    paise = int((amount - Decimal(rupees)) * 100)

    rupees_words = num2words(rupees, lang="en_IN").replace(",", "").title()

    if paise:
        paise_words = num2words(paise, lang="en_IN").replace(",", "").title()
        return f"{rupees_words} Rupees and {paise_words} Paise Only"

    return f"{rupees_words} Rupees Only"
