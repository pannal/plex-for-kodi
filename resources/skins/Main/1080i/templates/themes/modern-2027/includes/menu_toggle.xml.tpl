<!-- Shared GPU-tinted On/Off toggle slider for Modern (2027) floating menus.
     Parameters: x (int), y (int, unscaled 1080i), focused (bool), prefix (optional Kodi visibility prefix ending with ' + '). -->
<control type="image">
    <visible>{{ prefix }}!String.IsEmpty(ListItem.Property(toggle)) + String.IsEmpty(ListItem.Property(checked))</visible>
    <posx>{{ x }}</posx>
    <posy>{{ y|vscale }}</posy>
    <width>36</width>
    <height>{{ vscale(20) }}</height>
    <texture>script.plex/menu/toggle-track.png</texture>
    <colordiffuse>{% if focused %}38FFFFFF{% else %}26FFFFFF{% endif %}</colordiffuse>
</control>
<control type="image">
    <visible>{{ prefix }}!String.IsEmpty(ListItem.Property(toggle)) + String.IsEmpty(ListItem.Property(checked))</visible>
    <posx>{{ x }}</posx>
    <posy>{{ y|vscale }}</posy>
    <width>36</width>
    <height>{{ vscale(20) }}</height>
    <texture>script.plex/menu/toggle-track-border.png</texture>
    <colordiffuse>{% if focused %}75FFFFFF{% else %}55FFFFFF{% endif %}</colordiffuse>
</control>
<control type="image">
    <visible>{{ prefix }}!String.IsEmpty(ListItem.Property(toggle)) + String.IsEmpty(ListItem.Property(checked))</visible>
    <posx>{{ x + 3 }}</posx>
    <posy>{{ (y + 3)|vscale }}</posy>
    <width>14</width>
    <height>{{ vscale(14) }}</height>
    <texture>script.plex/menu/toggle-knob.png</texture>
    <colordiffuse>{% if focused %}FFFFFFFF{% else %}CCFFFFFF{% endif %}</colordiffuse>
</control>
<control type="image">
    <visible>{{ prefix }}!String.IsEmpty(ListItem.Property(toggle)) + !String.IsEmpty(ListItem.Property(checked))</visible>
    <posx>{{ x }}</posx>
    <posy>{{ y|vscale }}</posy>
    <width>36</width>
    <height>{{ vscale(20) }}</height>
    <texture>script.plex/menu/toggle-track.png</texture>
    <colordiffuse>$INFO[Window(10000).Property(script.plex.{% if focused %}menu.accent_focus{% else %}menu.accent{% endif %})]</colordiffuse>
</control>
<control type="image">
    <visible>{{ prefix }}!String.IsEmpty(ListItem.Property(toggle)) + !String.IsEmpty(ListItem.Property(checked))</visible>
    <posx>{{ x + 19 }}</posx>
    <posy>{{ (y + 3)|vscale }}</posy>
    <width>14</width>
    <height>{{ vscale(14) }}</height>
    <texture>script.plex/menu/toggle-knob.png</texture>
    <colordiffuse>FFFFFFFF</colordiffuse>
</control>
