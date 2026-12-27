<control type="label">
    <scroll>{% if scroll_id %}!String.IsEmpty(ListItem.Property(__ID__)) + String.IsEqual(ListItem.Property(__ID__),Container(101).ListItem.Property(__ID__)){% elif focus_list %}Control.HasFocus({{ focus_list }}){% elif focus_if_focused %}{% if focused %}Control.HasFocus({{ focus_if_focused }}){% else %}false{% endif %}{% elif scroll %}{{ scroll }}{% else %}false{% endif %}</scroll>
    <posx>0</posx>
    <posy>{{ vscale(y) }}</posy>
    <width>240</width>
    <height>{{ vscale(h) }}</height>
    <font>font10</font>
    <align>center</align>
    <textcolor>FFFFFFFF</textcolor>
    <label>$INFO[ListItem.Label]</label>
</control>
