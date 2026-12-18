{#- The listview detail pane's title, summary and photo details. Param: scroll_labels. -#}
<control type="group">
    <visible>!String.IsEmpty(Container(101).ListItem.Label2)</visible>
    <control type="label">
        <posx>0</posx>
        <posy>{{ vscale(355) }}</posy>
        <width>310</width>
        <height>{{ vscale(80) }}</height>
        <font>font12</font>
        <align>left</align>
        <aligny>center</aligny>
        <textcolor>FFFFFFFF</textcolor>
        {% if scroll_labels %}<scroll>true</scroll>{% endif %}
        <label>[B]$INFO[Container(101).ListItem.Label][/B]</label>
    </control>
    <control type="label">
        <posx>630</posx>
        <posy>{{ vscale(355) }}</posy>
        <width>310</width>
        <height>{{ vscale(80) }}</height>
        <font>font12</font>
        <align>right</align>
        <aligny>center</aligny>
        <textcolor>FFFFFFFF</textcolor>
        <label>[B]$INFO[Container(101).ListItem.Label2][/B]</label>
    </control>
</control>
<control type="group">
    <visible>String.IsEmpty(Container(101).ListItem.Label2)</visible>
    <control type="label">
        <posx>0</posx>
        <posy>{{ vscale(355) }}</posy>
        <width>630</width>
        <height>{{ vscale(80) }}</height>
        <font>font12</font>
        <align>left</align>
        <aligny>center</aligny>
        <textcolor>FFFFFFFF</textcolor>
        {% if scroll_labels %}<scroll>true</scroll>{% endif %}
        <label>[B]$INFO[Container(101).ListItem.Label][/B]</label>
    </control>
</control>
<control type="image">
    <posx>0</posx>
    <posy>{{ vscale(435) }}</posy>
    <width>630</width>
    <height>{{ vscale(2) }}</height>
    <texture>script.plex/white-square.png</texture>
    <colordiffuse>{% if divider_color %}{{ divider_color }}{% else %}40000000{% endif %}</colordiffuse>
</control>
<control type="textbox">
    <posx>0</posx>
    <posy>{{ vscale(463) }}</posy>
    <width>630</width>
    <height>{{ vscale(307) }}</height>
    <font>font12</font>
    <align>left</align>
    <textcolor>FFDDDDDD</textcolor>
    <label>$INFO[Container(101).ListItem.Property(camera.model),,[CR]]$INFO[Container(101).ListItem.Property(camera.lens),,[CR]]$INFO[Container(101).ListItem.Property(photo.dims),,[CR]]$INFO[Container(101).ListItem.Property(camera.settings),,[CR]]$INFO[Container(101).ListItem.Property(photo.summary),[CR],[CR]]$INFO[Container(101).ListItem.Property(summary)]</label>
    <autoscroll delay="2000" time="2000" repeat="10000"></autoscroll>
</control>
