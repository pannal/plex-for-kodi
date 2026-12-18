{# One of the player OSD's icon buttons (script-plex-seek_dialog.xml.tpl's row 400), on its own pill. Its box and
   hitrect are theme.action_row's, Pre-play's/Seasons'/Episodes' button; its pill, its icon folder and the row's spacing
   are theme.osd_row's (both lib/templating/context.py), for Modern (2027) and Compact alike.

   Params:
     id - the button's control id
     icon - its icon's file name in theme.osd_row.icon_path, without .png
     prop - a window property the button shows with, or "" for always. The button carries it as well as its group, so
       Kodi passes over a hidden one (through its own onleft/onright) rather than focusing it unseen
     onleft, onright, onup, ondown - its navigation: in their groups the buttons aren't the grouplist's children, so
       its own left/right/up don't reach them #}
<control type="group">
    {% if prop %}<visible>!String.IsEmpty(Window.Property({{ prop }}))</visible>{% endif %}
    <width>{{ theme.action_row.buttons.width }}</width>
    <height>{{ theme.action_row.buttons.height|vscale }}</height>
    <!-- the background: Pre-play's/Seasons'/Episodes' focused-button pill (episode_button_label.xml.tpl),
         brighter (30%, not 20%) -->
    <control type="image">
        <posx>{{ theme.osd_row.pill.x }}</posx>
        <posy>{{ theme.osd_row.pill.y|vscale }}</posy>
        <width>{{ theme.osd_row.pill.w }}</width>
        <height>{{ theme.osd_row.pill.h|vscale }}</height>
        <texture colordiffuse="4DFFFFFF" border="10">script.plex/white-square-rounded.png</texture>
    </control>
    <control type="button" id="{{ id }}">
        {% if prop %}<visible>!String.IsEmpty(Window.Property({{ prop }}))</visible>{% endif %}
        <hitrect x="{{ theme.action_row.hitrect.x }}" y="{{ theme.action_row.hitrect.y|vscale }}" w="{{ theme.action_row.hitrect.w }}" h="{{ theme.action_row.hitrect.h|vscale }}" />
        <posx>0</posx>
        <posy>0</posy>
        <width>{{ theme.action_row.buttons.width }}</width>
        <height>{{ theme.action_row.buttons.height|vscale }}</height>
        <font>font12</font>
        <onup>{{ onup }}</onup>
        <ondown>{{ ondown }}</ondown>
        <onleft>{{ onleft }}</onleft>
        <onright>{{ onright }}</onright>
        <texturefocus{% if theme.buttons.useFocusColor %} colordiffuse="{{ theme.buttons.focusColor|default("FFE5A00D") }}"{% endif %}>{{ theme.osd_row.icon_path }}{{ icon }}.png</texturefocus>
        <texturenofocus colordiffuse="CCE9E6E7">{{ theme.osd_row.icon_path }}{{ icon }}.png</texturenofocus>
        <label> </label>
    </control>
</control>
