{# Bordered translucent focus pill + 3px right accent bar for sidebar rail buttons and section rows.
   Parameters: control_id (button id; "" for the section list row using sidebar_list_focused),
   use_row_focus / row_index (when use_row_focus is True, uses sidebar_row_focused for button control_id / row_index),
   y / bottom, height, bar_y / bar_bottom, bar_h (already scaled), fill, border (colordiffuse values). #}
<control type="image">
    <visible>{% if use_row_focus %}{% include "includes/sidebar_row_focused.xml.tpl" with btn_id=control_id & row_index=row_index %}{% elif control_id %}Control.HasFocus({{ control_id }}){% else %}{% include "includes/sidebar_list_focused.xml.tpl" %}{% endif %}</visible>
    <posx>8</posx>
    {% if bottom %}<bottom>{{ bottom }}</bottom>{% else %}<posy>{{ y }}</posy>{% endif %}
    <width>284</width>
    <height>{{ height }}</height>
    <texture border="12">script.plex/menu/row-focus-10.png</texture>
    <colordiffuse>{{ fill }}</colordiffuse>
</control>
<control type="image">
    <visible>{% if use_row_focus %}{% include "includes/sidebar_row_focused.xml.tpl" with btn_id=control_id & row_index=row_index %}{% elif control_id %}Control.HasFocus({{ control_id }}){% else %}{% include "includes/sidebar_list_focused.xml.tpl" %}{% endif %}</visible>
    <posx>8</posx>
    {% if bottom %}<bottom>{{ bottom }}</bottom>{% else %}<posy>{{ y }}</posy>{% endif %}
    <width>284</width>
    <height>{{ height }}</height>
    <texture border="12">script.plex/menu/row-border-10.png</texture>
    <colordiffuse>{{ border }}</colordiffuse>
</control>
<control type="image">
    <visible>{% if use_row_focus %}{% include "includes/sidebar_row_focused.xml.tpl" with btn_id=control_id & row_index=row_index %}{% elif control_id %}Control.HasFocus({{ control_id }}){% else %}{% include "includes/sidebar_list_focused.xml.tpl" %}{% endif %}</visible>
    <posx>289</posx>
    {% if bar_bottom %}<bottom>{{ bar_bottom }}</bottom>{% else %}<posy>{{ bar_y }}</posy>{% endif %}
    <width>3</width>
    <height>{{ bar_h }}</height>
    <texture>script.plex/white-square.png</texture>
    <colordiffuse>$INFO[Window(10000).Property(script.plex.menu.accent_focus)]</colordiffuse>
</control>
