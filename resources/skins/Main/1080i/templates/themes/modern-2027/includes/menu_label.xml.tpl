{# One line of menu text, centred vertically.
   Parameters: visible (Kodi condition, "" for always), x, y, width, height (y and height already scaled), font,
   align, color, scroll (scroll speed, 0 for none), info (the InfoLabel shown, such as ListItem.Label). #}
<control type="label">
    {% if visible %}<visible>{{ visible }}</visible>{% endif %}
    <posx>{{ x }}</posx>
    <posy>{{ y }}</posy>
    <width>{{ width }}</width>
    <height>{{ height }}</height>
    <font>{{ font }}</font>
    <align>{{ align }}</align>
    <aligny>center</aligny>
    <textcolor>{{ color }}</textcolor>
    {% if scroll %}
    <scroll>true</scroll>
    <scrollspeed>{{ scroll }}</scrollspeed>
    {% endif %}
    <label>$INFO[{{ info }}]</label>
</control>
