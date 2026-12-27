{% extends "base.xml.tpl" %}
{# The Modern (2027) floating menus (dropdown, dropdown_header, card_list): no full-screen dim, a fade as they close,
   a full-screen button (700) that takes clicks off the menu, and the menu group (100) each window fills in its
   {% block menu %}. {% block menu_headers %} adds window headers after these. #}
{% block backgroundcolor %}{% endblock %}
{% block headers %}
<onload>SetProperty(dropdown,1)</onload>
<defaultcontrol>100</defaultcontrol>
{% block menu_headers %}{% endblock %}
{% endblock %}
{% block window_animation %}{% include "includes/dialog_close_fade.xml.tpl" %}{% endblock %}
{% block controls %}
<control type="button" id="700">
    <!-- dummy for clicks off list -->
    <posx>0</posx>
    <posy>0</posy>
    <width>1920</width>
    <height>1080</height>
    <texturefocus>-</texturefocus>
    <texturenofocus>-</texturenofocus>
</control>
<control type="group" id="100">
    <defaultcontrol>250</defaultcontrol>
    <visible>!String.IsEmpty(Window.Property(show)) + !String.IsEmpty(Window.Property(initialized))</visible>
    {% if core.panel_crossfade %}
    <animation effect="fade" start="0" end="100" time="90">Visible</animation>
    {% endif %}
    <posx>0</posx>
    <posy>0</posy>
{% block menu %}{% endblock %}
</control>
{% endblock controls %}
