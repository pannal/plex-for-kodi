{% extends "base.xml.tpl" %}
{% block window_animation %}{% include "includes/dialog_close_fade.xml.tpl" %}{% endblock %}
{% block backgroundcolor %}{% endblock %}
{% block headers %}
<!-- above the video player's OSD (script-plex-seek_dialog's 100): a dialog without a zorder draws
     beneath it, the OSD's gradients, buttons and bar over this -->
<zorder>101</zorder>
{% endblock %}
{% block controls %}
{% include "includes/option_card_frame.xml.tpl" with list_height=624 & row_height=52 & card_height=46 & line1_y=6 & line2_y=28 & frame_x=1484 & frame_y=149 & backdrop_height=680 & shadow_height=760 & list_width=400 & text_width=324 & backdrop_y=-46 & backdrop_width=424 & shadow_y=-86 & shadow_width=504 %}
{% endblock controls %}
