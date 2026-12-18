{# A tile's round play/restart badge: a dark disc with the icon tile_icon in it, tinted tile_icon_color when given. #}
<control type="image">
    <posx>0</posx>
    <posy>0</posy>
    <width>64</width>
    <height>{{ vscale(64) }}</height>
    <texture colordiffuse="99000000">script.plex/indicators/circle-152.png</texture>
</control>
<control type="image">
    <posx>12.625</posx>
    <posy>{{ vscale(12.625) }}</posy>
    <width>38.75</width>
    <height>{{ vscale(38.75) }}</height>
    <texture>script.plex/indicators/{{ tile_icon }}</texture>
    {% if tile_icon_color %}<colordiffuse>{{ tile_icon_color }}</colordiffuse>{% endif %}
</control>
