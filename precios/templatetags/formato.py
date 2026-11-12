from django import template

register = template.Library()


@register.filter
def clp(valor):
    """1299990 -> $1.299.990"""
    if valor is None or valor == "":
        return "—"
    return "$" + f"{int(valor):,}".replace(",", ".")


@register.filter
def pct(valor):
    if valor is None:
        return "—"
    signo = "+" if valor > 0 else ""
    return f"{signo}{valor:.2f}".replace(".", ",") + " %"
