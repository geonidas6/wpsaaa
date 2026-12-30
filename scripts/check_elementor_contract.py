"""Regression checks for editable Elementor documents."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
from provisioner import validate_elementor_content  # noqa: E402


def widget(kind, settings):
    return [{"id": "example", "elType": "container", "settings": {}, "elements": [
        {"id": "child", "elType": "widget", "widgetType": kind, "settings": settings, "elements": []}
    ]}]


assert validate_elementor_content(widget("heading", {"title": "Un vrai titre"})) == set()
assert validate_elementor_content(widget("shortcode", {"shortcode": "[woocommerce_cart]"})) == {"woocommerce_cart"}
for invalid in (
    widget("html", {"html": "<h1>Page entière</h1>"}),
    widget("form", {}),  # Elementor Pro is not installed.
    widget("text-editor", {"editor": "<form><input></form>"}),
    widget("text-editor", {"editor": "<script>alert(1)</script>"}),
    widget("shortcode", {"shortcode": ""}),
):
    try:
        validate_elementor_content(invalid)
    except ValueError:
        continue
    raise AssertionError(f"Invalid Elementor document accepted: {invalid}")
print("Elementor content contract OK")
