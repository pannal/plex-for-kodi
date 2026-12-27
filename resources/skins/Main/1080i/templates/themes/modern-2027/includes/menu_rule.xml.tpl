{# A 1 px hairline in the menu's divider colour (menu.divider).
   Parameters: visible (Kodi condition, "" for always), x, y (already scaled), width. #}
<control type="image">
    {% if visible %}<visible>{{ visible }}</visible>{% endif %}
    <posx>{{ x }}</posx>
    <posy>{{ y }}</posy>
    <width>{{ width }}</width>
    <height>1</height>
    <texture>script.plex/white-square.png</texture>
    <colordiffuse>$INFO[Window(10000).Property(script.plex.menu.divider)]</colordiffuse>
</control>
