{# Bordered translucent focus pill + 3px right accent bar for sidebar rail buttons and section rows.
   Parameters: control_id (button id; "" for the section list row using sidebar_list_focused),
   y, height, bar_y, bar_h (already scaled), fill, border (colordiffuse values). #}
<control type="image">
    <visible>{% if control_id %}Control.HasFocus({{ control_id }}){% else %}{% include "includes/sidebar_list_focused.xml.tpl" %}{% endif %}</visible>
    <posx>8</posx>
    <posy>{{ y }}</posy>
    <width>284</width>
    <height>{{ height }}</height>
    <texture border="12">script.plex/menu/row-focus-10.png</texture>
    <colordiffuse>{{ fill }}</colordiffuse>
</control>
<control type="image">
    <visible>{% if control_id %}Control.HasFocus({{ control_id }}){% else %}{% include "includes/sidebar_list_focused.xml.tpl" %}{% endif %}</visible>
    <posx>8</posx>
    <posy>{{ y }}</posy>
    <width>284</width>
    <height>{{ height }}</height>
    <texture border="12">script.plex/menu/row-border-10.png</texture>
    <colordiffuse>{{ border }}</colordiffuse>
</control>
<control type="image">
    <visible>{% if control_id %}Control.HasFocus({{ control_id }}){% else %}{% include "includes/sidebar_list_focused.xml.tpl" %}{% endif %}</visible>
    <posx>289</posx>
    <posy>{{ bar_y }}</posy>
    <width>3</width>
    <height>{{ bar_h }}</height>
    <texture>script.plex/white-square.png</texture>
    <colordiffuse>$INFO[Window.Property(menu.accent_focus)]</colordiffuse>
</control>
