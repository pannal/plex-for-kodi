{% include "includes/card_title_label.xml.tpl" with y=371 & h=72 %}
<control type="label">
    <visible>!String.IsEmpty(ListItem.Property(subtitle))</visible>
    <scroll>{{ scroll_sub }}</scroll>
    <posx>0</posx>
    <posy>{{ vscale(401) }}</posy>
    <width>240</width>
    <height>{{ vscale(72) }}</height>
    <font>font8</font>
    <align>center</align>
    <textcolor>A0FFFFFF</textcolor>
    <label>$INFO[ListItem.Property(subtitle)]</label>
</control>
{% if not no_year %}<control type="label">
    <visible>!String.IsEmpty(ListItem.Property(year)) + String.IsEmpty(ListItem.Property(subtitle))</visible>
    <scroll>{{ scroll_sub }}</scroll>
    <posx>0</posx>
    <posy>{{ vscale(401) }}</posy>
    <width>240</width>
    <height>{{ vscale(72) }}</height>
    <font>font8</font>
    <align>center</align>
    <textcolor>A0FFFFFF</textcolor>
    <label>$INFO[ListItem.Property(year)]</label>
</control>{% endif %}
