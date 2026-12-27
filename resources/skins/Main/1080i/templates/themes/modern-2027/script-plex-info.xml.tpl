{% extends "base:script-plex-info.xml.tpl" %}
{% block scrollbar %}
        <control type="scrollbar" id="152">
            <left>1784</left>
            <top>{{ vscale(157) }}</top>
            <width>36</width>
            <height>{{ vscale(718) }}</height>
            <visible>true</visible>
            {% include "includes/scrollbar_style.xml.tpl" with bar=8 & inset=4 & cap=4 & track="30000000" & color="66FFFFFF" & focus="DDFFFFFF" %}
            <onleft>204</onleft>
        </control>
{% endblock scrollbar %}
