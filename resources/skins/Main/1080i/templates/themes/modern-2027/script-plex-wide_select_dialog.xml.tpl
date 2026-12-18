{% extends "base.xml.tpl" %}
{% block window_animation %}{% include "includes/dialog_close_fade.xml.tpl" %}{% endblock %}
{% block backgroundcolor %}{% endblock %}
{% block headers %}
<zorder>101</zorder>
{% endblock %}
{% block controls %}
<!-- Wide option picker (~480px) for long Audio and Subtitles track names -->
{% include "includes/option_card_frame.xml.tpl" with list_height=624 & row_height=52 & card_height=46 & line1_y=6 & line2_y=28 & frame_x=1428 & frame_y=149 & backdrop_height=680 & shadow_height=760 & list_width=456 & text_width=380 & backdrop_y=-46 & backdrop_width=480 & shadow_y=-86 & shadow_width=560 %}
{% endblock controls %}
