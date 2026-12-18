{% extends "base.xml.tpl" %}
{% block headers %}<defaultcontrol>101</defaultcontrol>{% endblock %}
{% block controls %}
<control type="image">
    <posx>0</posx>
    <posy>0</posy>
    <width>1920</width>
    <height>1080</height>
    <texture background="true">script.plex/home/background-fallback_black.png</texture>
</control>
<control type="image">
    <visible>!String.IsEmpty(Window.Property(pin.image.0))</visible>
    <posx>0</posx>
    <posy>{% if core.needs_scaling %}{{ vperc(vscale(1080)) }}{% else %}0{% endif %}</posy>
    <width>1920</width>
    <height>{{ vscale(1080) }}</height>
    <texture>script.plex/sign_in/pin-display.jpg</texture>
</control>
<control type="image">
    <visible>String.IsEmpty(Window.Property(pin.image.0)) + String.IsEmpty(Window.Property(linking))</visible>
    <posx>0</posx>
    <posy>{% if core.needs_scaling %}{{ vperc(vscale(1080)) }}{% else %}0{% endif %}</posy>
    <width>1920</width>
    <height>{{ vscale(1080) }}</height>
    <texture>script.plex/sign_in/generating-code.jpg</texture>
</control>
<control type="image">
    <visible>!String.IsEmpty(Window.Property(linking))</visible>
    <posx>0</posx>
    <posy>{% if core.needs_scaling %}{{ vperc(vscale(1080)) }}{% else %}0{% endif %}</posy>
    <width>1920</width>
    <height>{{ vscale(1080) }}</height>
    <texture>script.plex/sign_in/linking-account.jpg</texture>
</control>

<control type="label">
    <posx>270</posx>
    <posy>{{ vscale(674) }}</posy>
    <width>800</width>
    <height>{{ vscale(153) }}</height>
    <font>WeatherTemp</font>
    <align>left</align>
    <aligny>center</aligny>
    <textcolor>FFFFFFFF</textcolor>
    <label>$INFO[Window.Property(pin)]</label>
</control>

<control type="grouplist" id="400">
    <defaultcontrol>406</defaultcontrol>
    <posx>265</posx>
    <posy>{{ vscale(650) }}</posy>
    <width>1000</width>

    <height>{{ vscale(200) }}</height>
    <align>left</align>
    <itemgap>0</itemgap>
    <orientation>horizontal</orientation>
    <control type="image">
        <width>200</width>
        <height>{{ vscale(200) }}</height>
        <texture>$INFO[Window.Property(pin.image.0)]</texture>
    </control>
    <control type="image">
        <width>200</width>
        <height>{{ vscale(200) }}</height>
        <texture>$INFO[Window.Property(pin.image.1)]</texture>
    </control>
    <control type="image">
        <width>200</width>
        <height>{{ vscale(200) }}</height>
        <texture>$INFO[Window.Property(pin.image.2)]</texture>
    </control>
    <control type="image">
        <width>200</width>
        <height>{{ vscale(200) }}</height>
        <texture>$INFO[Window.Property(pin.image.3)]</texture>
    </control>

</control>
<control type="image">
    <visible>!String.IsEmpty(Window.Property(qr)) + String.IsEmpty(Window.Property(linking))</visible>
    <posx>1145</posx>
    <posy>{{ vscale(580) }}</posy>
    <width>340</width>
    <height>{{ vscale(340) }}</height>
    <aspectratio>keep</aspectratio>
    <texture background="true">$INFO[Window.Property(qr)]</texture>
</control>

<control type="label">
    <visible>!String.IsEmpty(Window.Property(qr)) + String.IsEmpty(Window.Property(linking))</visible>
    <posx>210</posx>
    <posy>{{ vscale(505) }}</posy>
    <width>1500</width>
    <height>{{ vscale(50) }}</height>
    <font>font13</font>
    <align>left</align>
    <aligny>center</aligny>
    <textcolor>FFA0A0A0</textcolor>
    <label>$ADDON[{{ core.addon_id }} 35423]</label>
</control>

<control type="button" id="101">
    <posx>265</posx>
    <posy>{{ vscale(972) }}</posy>
    <width>420</width>
    <height>{{ vscale(60) }}</height>
    <font>font10</font>
    <align>center</align>
    <aligny>center</aligny>
    <textcolor>FFD4D4D8</textcolor>
    <focusedcolor>FFFFFFFF</focusedcolor>
    <texturefocus colordiffuse="FFFFFFFF" border="10">script.plex/white-outline-rounded.png</texturefocus>
    <texturenofocus colordiffuse="40FFFFFF" border="10">script.plex/white-outline-rounded.png</texturenofocus>
    <onright>102</onright>
    <label>$ADDON[{{ core.addon_id }} 35022]</label>
</control>

<control type="button" id="102">
    <posx>705</posx>
    <posy>{{ vscale(972) }}</posy>
    <width>520</width>
    <height>{{ vscale(60) }}</height>
    <font>font10</font>
    <align>center</align>
    <aligny>center</aligny>
    <textcolor>FFD4D4D8</textcolor>
    <focusedcolor>FFFFFFFF</focusedcolor>
    <texturefocus colordiffuse="FFFFFFFF" border="10">script.plex/white-outline-rounded.png</texturefocus>
    <texturenofocus colordiffuse="40FFFFFF" border="10">script.plex/white-outline-rounded.png</texturenofocus>
    <onleft>101</onleft>
    <label>$ADDON[{{ core.addon_id }} 35422]</label>
</control>
{% endblock controls %}