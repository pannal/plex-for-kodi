<!-- Shared GPU-tinted radio circle for Modern (2027) floating menus.
     Parameters: x (int), y (int, unscaled 1080i), focused (bool), check_current (bool). -->
<control type="image">
    <visible>!String.IsEmpty(ListItem.Property(radio)) + String.IsEmpty(ListItem.Property(selected)){% if check_current %} + String.IsEmpty(ListItem.Property(current)){% endif %}</visible>
    <posx>{{ x }}</posx>
    <posy>{{ y|vscale }}</posy>
    <width>18</width>
    <height>{{ vscale(18) }}</height>
    <texture>script.plex/menu/radio-ring.png</texture>
    <colordiffuse>{% if focused %}BBFFFFFF{% else %}$INFO[Window(10000).Property(script.plex.menu.chevron)]{% endif %}</colordiffuse>
    <aspectratio>keep</aspectratio>
</control>
<control type="image">
    <visible>!String.IsEmpty(ListItem.Property(radio)) + {% if check_current %}[!String.IsEmpty(ListItem.Property(selected)) | !String.IsEmpty(ListItem.Property(current))]{% else %}!String.IsEmpty(ListItem.Property(selected)){% endif %}</visible>
    <posx>{{ x }}</posx>
    <posy>{{ y|vscale }}</posy>
    <width>18</width>
    <height>{{ vscale(18) }}</height>
    <texture>script.plex/menu/radio-ring.png</texture>
    <colordiffuse>$INFO[Window(10000).Property(script.plex.{% if focused %}menu.accent_focus{% else %}menu.accent{% endif %})]</colordiffuse>
    <aspectratio>keep</aspectratio>
</control>
<control type="image">
    <visible>!String.IsEmpty(ListItem.Property(radio)) + {% if check_current %}[!String.IsEmpty(ListItem.Property(selected)) | !String.IsEmpty(ListItem.Property(current))]{% else %}!String.IsEmpty(ListItem.Property(selected)){% endif %}</visible>
    <posx>{{ x }}</posx>
    <posy>{{ y|vscale }}</posy>
    <width>18</width>
    <height>{{ vscale(18) }}</height>
    <texture>script.plex/menu/radio-dot.png</texture>
    <colordiffuse>$INFO[Window(10000).Property(script.plex.{% if focused %}menu.accent_focus{% else %}menu.accent{% endif %})]</colordiffuse>
    <aspectratio>keep</aspectratio>
</control>
