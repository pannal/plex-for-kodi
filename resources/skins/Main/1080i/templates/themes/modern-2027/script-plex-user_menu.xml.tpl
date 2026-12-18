{% extends "base.xml.tpl" %}
{% block window_animation %}{% include "includes/dialog_close_fade.xml.tpl" %}{% endblock %}
{% block backgroundcolor %}{% endblock %}
{% block controls %}
<!-- Compact user menu beside the sidebar (panel left at 325, list at 337, panel top at 42) -->
{% include "includes/option_card_frame.xml.tpl" with list_height=640 & row_height=64 & card_height=58 & line1_y=7 & line2_y=35 & frame_x=337 & frame_y=52 & backdrop_height=404 & shadow_height=484 & list_width=300 & text_width=244 & backdrop_y=-10 & backdrop_width=324 & shadow_y=-50 & shadow_width=404 %}
{% endblock controls %}
