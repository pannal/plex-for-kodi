{% extends "base.xml.tpl" %}
{% block headers %}<defaultcontrol always="true">100</defaultcontrol>{% endblock %}
{% block backgroundcolor %}<backgroundcolor>FF000000</backgroundcolor>{% endblock %}
{% block controls %}
<!-- The server picker (lib/windows/serverpicker.py): a 640-wide column per server type. Both layouts are 640 wide so
     the logos never move; the focused card is drawn wider (723, from x = -41) over its neighbours, which Kodi allows
     as it draws the focused item last. Art, logo and accent are each item's properties. -->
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
        <control type="image">
            <!-- the accent glow around the card -->
            <posx>-81</posx>
            <posy>{{ vscale(-31) }}</posy>
            <width>803</width>
            <height>{{ vscale(1140) }}</height>
            <texture border="72" colordiffuse="$INFO[ListItem.Property(accent)]">script.plex/server_picker/glow.png</texture>
        </control>
        <control type="image">
            <posx>-41</posx>
            <posy>{{ vscale(9) }}</posy>
            <width>723</width>
            <height>{{ vscale(1060) }}</height>
            <aspectratio>scale</aspectratio>
            <texture diffuse="script.plex/server_picker/card-mask.png">$INFO[ListItem.Property(art)]</texture>
        </control>
        <control type="image">
            <posx>-41</posx>
            <posy>{{ vscale(9) }}</posy>
            <width>723</width>
            <height>{{ vscale(1060) }}</height>
            <texture border="40" colordiffuse="E6FFFFFF">script.plex/server_picker/frame.png</texture>
        </control>
        <control type="label">
            <posx>-41</posx>
            <posy>{{ vscale(330) }}</posy>
            <width>723</width>
            <height>{{ vscale(48) }}</height>
            <font>font13</font>
            <align>center</align>
            <aligny>center</aligny>
            <textcolor>FFFFFFFF</textcolor>
            <shadowcolor>A0000000</shadowcolor>
            <label>$ADDON[{{ core.addon_id }} 35404]</label>
        </control>
        <control type="image">
            <posx>40</posx>
            <posy>{{ vscale(365) }}</posy>
            <width>560</width>
            <height>{{ vscale(200) }}</height>
            <aspectratio>keep</aspectratio>
            <texture>$INFO[ListItem.Property(logo)]</texture>
        </control>
        <control type="label">
            <posx>-41</posx>
            <posy>{{ vscale(962) }}</posy>
            <width>723</width>
            <height>{{ vscale(44) }}</height>
            <font>font12</font>
            <align>center</align>
            <aligny>center</aligny>
            <textcolor>FFFFFFFF</textcolor>
            <shadowcolor>A0000000</shadowcolor>
            <label>$ADDON[{{ core.addon_id }} 35405]</label>
        </control>
    </focusedlayout>
</control>
{% endblock %}
