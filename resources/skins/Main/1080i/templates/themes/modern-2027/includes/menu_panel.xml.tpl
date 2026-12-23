{# The Modern (2027) menu surface: a GPU-tinted fill (menu.surface) under a hairline border (menu.border).
   Parameters: fill_id, border_id (control ids, "" for none), x, y, width, height (y and height already scaled). #}
<control type="image"{% if fill_id %} id="{{ fill_id }}"{% endif %}>
    <posx>{{ x }}</posx>
    <posy>{{ y }}</posy>
    <width>{{ width }}</width>
    <height>{{ height }}</height>
    <texture border="16">script.plex/menu/panel-fill-15.png</texture>
    <colordiffuse>$INFO[Window(10000).Property(script.plex.menu.surface)]</colordiffuse>
</control>
<control type="image"{% if border_id %} id="{{ border_id }}"{% endif %}>
    <posx>{{ x }}</posx>
    <posy>{{ y }}</posy>
    <width>{{ width }}</width>
    <height>{{ height }}</height>
    <texture border="16">script.plex/menu/panel-border-15.png</texture>
    <colordiffuse>$INFO[Window(10000).Property(script.plex.menu.border)]</colordiffuse>
</control>
