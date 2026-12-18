{% extends "base:script-plex-user_select.xml.tpl" %}
{# no fallback art behind the users: the plain background only #}
{% block background %}<control type="group">
    <visible>String.IsEmpty(Window.Property(use_solid_background))</visible>
    <control type="image">
        <visible>String.IsEmpty(Window.Property(use_solid_background)) + String.IsEmpty(Window.Property(background_static))</visible>
        <posx>0</posx>
        <posy>0</posy>
        <width>1920</width>
        <height>1080</height>
        <texture>script.plex/home/background-fallback_black.png</texture>
    </control>
</control>{% endblock %}
{# the header bar at Modern (2027)'s header height #}
{% block header_bar %}<height>{{ vscale(125) }}</height>
    <control type="image">
        <posx>0</posx>
        <posy>0</posy>
        <width>1920</width>
        <height>{{ vscale(125) }}</height>
        <texture>script.plex/white-square.png</texture>
        <colordiffuse>19000000</colordiffuse>
    </control>{% endblock %}
{# the theme's clock (includes/clock_fields.xml.tpl), no wordmark #}
{% block header_clock %}<control type="label">
        {% include "includes/clock_fields.xml.tpl" with dx=0 & dy=0 %}
        <textcolor>FFFFFFFF</textcolor>
    </control>{% endblock %}
