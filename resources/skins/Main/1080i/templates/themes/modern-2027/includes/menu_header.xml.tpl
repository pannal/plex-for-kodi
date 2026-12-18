{# The drop shadow (110) and the header bar above a menu list, shown when Window.Property(header) is set: the menu
   surface (111, 112) with the header text. Parameters: label_x, label_width, font, color (the header text),
   divider (True for a hairline under the header). #}
<control type="image" id="110">
    <posx>-60</posx>
    <posy>{{ vperc(vscale(-106)) }}</posy>
    <width>720</width>
    <height>{{ vscale(146) }}</height>
    <texture border="42">script.plex/drop-shadow.png</texture>
</control>
<control type="group">
    <visible>!String.IsEmpty(Window.Property(header))</visible>
    <posx>-20</posx>
    <posy>{{ vscale(-66) }}</posy>
    {% include "includes/menu_panel.xml.tpl" with fill_id=111 & border_id=112 & x=0 & y=0 & width=640 & height=vscale(132) %}
    {% include "includes/menu_label.xml.tpl" with visible="" & x=label_x & y=0 & width=label_width & height=vscale(66) & font=font & align="left" & color=color & scroll=15 & info="Window.Property(header)" %}
    {% if divider %}
    {% include "includes/menu_rule.xml.tpl" with visible="" & x=20 & y=vscale(65) & width=600 %}
    {% endif %}
</control>
