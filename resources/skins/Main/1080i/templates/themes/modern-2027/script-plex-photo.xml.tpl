{% extends "base:script-plex-photo.xml.tpl" %}
{# the flat base under the photo: Kodi clears to it #}
{% block backgroundcolor %}<backgroundcolor>0xff111111</backgroundcolor>{% endblock %}
{# The neutral colour panel, as other screens with no art of their own (PhotoWindow.paintInitialBackground()), and
   no hero box: it showed the blurred copy of the photo the screen used to fetch, in the top-right vignette (the
   user, 2026-10-28). #}
{% block background %}{% include "includes/default_background.xml.tpl" with suppress_hero_art=True %}{% endblock %}
{# the thumbnail strip's fallback and focus frame: Modern (2027)'s own art #}
{% block strip_item_fallback %}<texture>script.plex/modern-2027/thumb_fallbacks/photo.png</texture>{% endblock %}
{% block strip_focus_fallback %}<texture>script.plex/modern-2027/thumb_fallbacks/photo.png</texture>{% endblock %}
{% block strip_selected_frame %}<texture border="10">script.plex/modern-2027/home/selected.png</texture>{% endblock %}
