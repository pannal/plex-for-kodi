{% include "includes/card_title_label.xml.tpl" with y=371 & h=72 & focus_if_focused=400 %}
<control type="label">
    <scroll>{% if focused %}Control.HasFocus(400){% else %}false{% endif %}</scroll>
    <posx>0</posx>
    <posy>{{ vscale(401) }}</posy>
    <width>240</width>
    <height>{{ vscale(72) }}</height>
    <font>font8</font>
    <align>center</align>
    <textcolor>A0FFFFFF</textcolor>
    <label>$INFO[ListItem.Property(year)]</label>
</control>
<control type="label">
    <scroll>false</scroll>
    <posx>0</posx>
    <posy>{{ vscale(425) }}</posy>
    <width>240</width>
    <height>{{ vscale(72) }}</height>
    <font>font8</font>
    <align>center</align>
    <textcolor>A0FFFFFF</textcolor>
    <label>$INFO[ListItem.Property(copies)]</label>
</control>
