{# One of the player OSD's standardized inline icon buttons (script-plex-seek_dialog.xml.tpl).
   Box, hitrect, focus pill, icon folder and cluster spacing come from theme.osd_row (lib/templating/context.py),
   shared by Modern (2027) and Modern (2027) Compact. Idle state is borderless; focus draws a high-contrast neutral
   translucent bordered pill (F25A5A64 fill + 1px B8FFFFFF border).

   Params:
     id - the button's control id
     icon - icon file name without .png (when alt_icon is set, the primary icon)
     alt_icon - optional secondary icon for a togglebutton (e.g. Play when paused); "" for a regular button
     usealt - optional Kodi boolean condition for togglebutton alt state
     icon_dir - optional icon folder override (defaults to theme.osd_row.icon_path)
     prop - window property the button shows with, or "" for always; carried on both group and button so Kodi
       skips a hidden button along its onleft/onright chain
     onleft, onright, onup, ondown - explicit D-pad navigation #}
{% with folder = icon_dir|default(theme.osd_row.icon_path) %}
<control type="group">
    {% if prop %}<visible>!String.IsEmpty(Window.Property({{ prop }}))</visible>{% endif %}
    <width>{{ theme.osd_row.buttons.width }}</width>
    <height>{{ theme.osd_row.buttons.height|vscale }}</height>
    <!-- Borderless at rest; neutral translucent bordered pill on focus -->
    <control type="image">
        <visible>Control.HasFocus({{ id }})</visible>
        <posx>{{ theme.osd_row.pill.x }}</posx>
        <posy>{{ theme.osd_row.pill.y|vscale }}</posy>
        <width>{{ theme.osd_row.pill.w }}</width>
        <height>{{ theme.osd_row.pill.h|vscale }}</height>
        <texture border="10">script.plex/menu/row-focus-10.png</texture>
        <colordiffuse>F25A5A64</colordiffuse>
    </control>
    <control type="image">
        <visible>Control.HasFocus({{ id }})</visible>
        <posx>{{ theme.osd_row.pill.x }}</posx>
        <posy>{{ theme.osd_row.pill.y|vscale }}</posy>
        <width>{{ theme.osd_row.pill.w }}</width>
        <height>{{ theme.osd_row.pill.h|vscale }}</height>
        <texture border="10">script.plex/menu/row-border-10.png</texture>
        <colordiffuse>B8FFFFFF</colordiffuse>
    </control>
    {% if alt_icon %}
    <control type="togglebutton" id="{{ id }}">
        {% if prop %}<visible>!String.IsEmpty(Window.Property({{ prop }}))</visible>{% endif %}
        <hitrect x="{{ theme.osd_row.hitrect.x }}" y="{{ theme.osd_row.hitrect.y|vscale }}" w="{{ theme.osd_row.hitrect.w }}" h="{{ theme.osd_row.hitrect.h|vscale }}" />
        <posx>0</posx>
        <posy>0</posy>
        <width>{{ theme.osd_row.buttons.width }}</width>
        <height>{{ theme.osd_row.buttons.height|vscale }}</height>
        <font>font12</font>
        <onup>{{ onup }}</onup>
        <ondown>{{ ondown }}</ondown>
        <onleft>{{ onleft }}</onleft>
        <onright>{{ onright }}</onright>
        <texturefocus colordiffuse="FFFFFFFF">{{ folder }}{{ icon }}.png</texturefocus>
        <texturenofocus colordiffuse="B8FFFFFF">{{ folder }}{{ icon }}.png</texturenofocus>
        <usealttexture>{{ usealt }}</usealttexture>
        <alttexturefocus colordiffuse="FFFFFFFF">{{ folder }}{{ alt_icon }}.png</alttexturefocus>
        <alttexturenofocus colordiffuse="B8FFFFFF">{{ folder }}{{ alt_icon }}.png</alttexturenofocus>
        <label> </label>
    </control>
    {% else %}
    <control type="button" id="{{ id }}">
        {% if prop %}<visible>!String.IsEmpty(Window.Property({{ prop }}))</visible>{% endif %}
        <hitrect x="{{ theme.osd_row.hitrect.x }}" y="{{ theme.osd_row.hitrect.y|vscale }}" w="{{ theme.osd_row.hitrect.w }}" h="{{ theme.osd_row.hitrect.h|vscale }}" />
        <posx>0</posx>
        <posy>0</posy>
        <width>{{ theme.osd_row.buttons.width }}</width>
        <height>{{ theme.osd_row.buttons.height|vscale }}</height>
        <font>font12</font>
        <onup>{{ onup }}</onup>
        <ondown>{{ ondown }}</ondown>
        <onleft>{{ onleft }}</onleft>
        <onright>{{ onright }}</onright>
        <texturefocus colordiffuse="FFFFFFFF">{{ folder }}{{ icon }}.png</texturefocus>
        <texturenofocus colordiffuse="B8FFFFFF">{{ folder }}{{ icon }}.png</texturenofocus>
        <label> </label>
    </control>
    {% endif %}
</control>
{% endwith %}
