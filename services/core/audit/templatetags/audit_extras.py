from django import template
from django.utils.safestring import mark_safe

register = template.Library()

STATUS_CLASS = {
    "queued": "grey",
    "running": "blue",
    "done": "green",
    "failed": "red",
    "cancelled": "grey",
}


@register.filter
def verdict_icon(verdict):
    if verdict == "pass":
        return mark_safe('<span class="v-pass" title="Réussi">✓</span>')
    if verdict == "fail":
        return mark_safe('<span class="v-fail" title="Échoué">✗</span>')
    return mark_safe('<span class="v-none">—</span>')


@register.filter
def status_class(status):
    return STATUS_CLASS.get(status, "grey")


@register.filter
def rate(value):
    """{'passed': 47, 'total': 60, 'pct': 78} -> '47 / 60'."""
    if not value:
        return "—"
    return f"{value['passed']} / {value['total']}"


@register.filter
def pct(value):
    if not value:
        return ""
    return f"{value['pct']} %"


@register.filter
def ms(value):
    if value is None:
        return "—"
    if value >= 1000:
        return f"{value / 1000:.1f} s".replace(".", ",")
    return f"{int(value)} ms"


@register.filter
def num2(value):
    if value is None:
        return "—"
    return f"{value:.2f}".replace(".", ",")


@register.filter
def percent_float(value):
    if value is None:
        return "—"
    return f"{round(value * 100)} %"


@register.filter
def usd(value):
    if value is None:
        return "—"
    return f"{value:.4f} $".replace(".", ",")


@register.filter
def truncate_question(value, size=70):
    value = str(value)
    return value if len(value) <= size else value[: size - 1].rstrip() + "…"
