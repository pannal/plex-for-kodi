{% extends "base.xml.tpl" %}
{% block headers %}<defaultcontrol always="true">100</defaultcontrol>{% endblock %}
{% block backgroundcolor %}<backgroundcolor>FF000000</backgroundcolor>{% endblock %}
{% block controls %}
<!-- The server picker (lib/windows/serverpicker.py): a 640-wide column per server type. Both layouts are 640 wide so
     the logos never move; the focused card is drawn wider (723, from x = -41) over its neighbours, which Kodi allows
     as it draws the focused item last. Art, logo, accent and edge are each item's properties. The card keeps 24 px
     from the screen's edges, as far as its glow reaches (Kodi draws nothing past the screen): the first and last
     tiles' cards move inward, their heading, logo and prompt centred in them. -->
<control type="list" id="100">
    <posx>0</posx>
    <posy>0</posy>
    <width>1920</width>
    <height>1080</height>
    <orientation>horizontal</orientation>
    <scrolltime>0</scrolltime>
    <onleft>noop</onleft>
    <onright>noop</onright>
    <onup>noop</onup>
    <ondown>noop</ondown>
    <itemlayout width="640" height="1080">
        <control type="image">
            <posx>0</posx>
            <posy>0</posy>
            <width>640</width>
            <height>1080</height>
            <texture>$INFO[ListItem.Property(blur)]</texture>
        </control>
        <control type="image">
            <posx>0</posx>
            <posy>0</posy>
            <width>640</width>
            <height>1080</height>
            <texture colordiffuse="C8000000">script.plex/white-square.png</texture>
        </control>
        <control type="image">
            <posx>40</posx>
            <posy>{{ vscale(365) }}</posy>
            <width>560</width>
            <height>{{ vscale(200) }}</height>
            <aspectratio>keep</aspectratio>
            <texture colordiffuse="94FFFFFF">$INFO[ListItem.Property(logo)]</texture>
        </control>
    </itemlayout>
    <focusedlayout width="640" height="1080">
        {% include "includes/server_picker_card.xml.tpl" with card_x=0 & edge="" %}
        {% include "includes/server_picker_card.xml.tpl" with card_x=65 & edge="left" %}
        {% include "includes/server_picker_card.xml.tpl" with card_x=-66 & edge="right" %}
    </focusedlayout>
</control>
{% endblock %}
