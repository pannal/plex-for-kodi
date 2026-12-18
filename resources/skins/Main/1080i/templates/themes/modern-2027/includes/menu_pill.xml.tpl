{# A focused-row pill: the row-focus fill under its row-border hairline.
   Parameters: visible (Kodi condition), x, y, width, height (y and height already scaled), fill and border
   (colordiffuse values; border "" draws the fill alone). #}
<control type="image">
    <visible>{{ visible }}</visible>
    <posx>{{ x }}</posx>
    <posy>{{ y }}</posy>
    <width>{{ width }}</width>
    <height>{{ height }}</height>
    <texture border="12">script.plex/menu/row-focus-10.png</texture>
    <colordiffuse>{{ fill }}</colordiffuse>
</control>
{% if border %}
<control type="image">
    <visible>{{ visible }}</visible>
    <posx>{{ x }}</posx>
    <posy>{{ y }}</posy>
    <width>{{ width }}</width>
    <height>{{ height }}</height>
    <texture border="12">script.plex/menu/row-border-10.png</texture>
    <colordiffuse>{{ border }}</colordiffuse>
</control>
{% endif %}
