
from django import template

register = template.Library()

ONES = [
    "", "One", "Two", "Three", "Four", "Five",
    "Six", "Seven", "Eight", "Nine", "Ten",
    "Eleven", "Twelve", "Thirteen", "Fourteen",
    "Fifteen", "Sixteen", "Seventeen", "Eighteen",
    "Nineteen"
]

TENS = [
    "", "", "Twenty", "Thirty", "Forty", "Fifty",
    "Sixty", "Seventy", "Eighty", "Ninety"
]


def convert_number(number):
    if number == 0:
        return "Zero"

    if number < 20:
        return ONES[number]

    if number < 100:
        return TENS[number // 10] + (
            " " + ONES[number % 10] if number % 10 else ""
        )

    if number < 1000:
        return ONES[number // 100] + " Hundred" + (
            " " + convert_number(number % 100)
            if number % 100 else ""
        )

    if number < 100000:
        return convert_number(number // 1000) + " Thousand" + (
            " " + convert_number(number % 1000)
            if number % 1000 else ""
        )

    if number < 10000000:
        return convert_number(number // 100000) + " Lakh" + (
            " " + convert_number(number % 100000)
            if number % 100000 else ""
        )

    return convert_number(number // 10000000) + " Crore" + (
        " " + convert_number(number % 10000000)
        if number % 10000000 else ""
    )


@register.filter
def amount_in_words(value):
    try:
        amount = round(float(value), 2)
        rupees = int(amount)
        paise = round((amount - rupees) * 100)

        if paise == 100:
            rupees += 1
            paise = 0

        result = convert_number(rupees) + " Rupees"

        if paise:
            result += " and " + convert_number(paise) + " Paise"

        return result + " Only"

    except (ValueError, TypeError):
        return "Zero Rupees Only"
