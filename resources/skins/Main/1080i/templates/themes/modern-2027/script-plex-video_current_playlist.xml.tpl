{% extends "base:script-plex-video_current_playlist.xml.tpl" %}
{% block panel_bg %}
        <control type="image">
            <posx>0</posx>
            <posy>0</posy>
            <width>1170</width>
            <height>{{ vscale(800) }}</height>
            <texture border="20" colordiffuse="$INFO[Window.Property(menu.surface)]">script.plex/menu/panel-fill-15.png</texture>
        </control>
        <control type="image">
            <posx>0</posx>
            <posy>0</posy>
            <width>1170</width>
            <height>{{ vscale(800) }}</height>
            <texture border="20" colordiffuse="$INFO[Window.Property(menu.border)]">script.plex/menu/panel-border-15.png</texture>
        </control>
{% endblock panel_bg %}
{% block item_divider_color %}$INFO[Window.Property(menu.divider)]{% endblock item_divider_color %}
{% block focused_divider_color %}$INFO[Window.Property(menu.divider)]{% endblock focused_divider_color %}
{% block scrollbar %}
        <control type="scrollbar" id="152">
            <left>1148</left>
            <top>33</top>
            <width>22</width>
            <height>{{ vscale(734) }}</height>
            <visible>true</visible>
            {% include "includes/scrollbar_style.xml.tpl" with bar=8 & inset=4 & cap=4 & track="30000000" & color="66FFFFFF" & focus="DDFFFFFF" %}
        </control>
{% endblock scrollbar %}
