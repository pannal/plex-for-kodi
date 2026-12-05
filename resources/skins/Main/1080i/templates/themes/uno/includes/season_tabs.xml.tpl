<control type="list" id="205">
    <visible>Integer.IsGreater(Container(205).NumItems,0)</visible>
    <animation effect="slide" end="220,0" time="200" tween="sine" easing="inout" condition="ControlGroup(9000).HasFocus(0)">Conditional</animation>
    <posx>113</posx>
    <posy>{{ vscale(33) }}</posy>
    <width>1420</width>
    <height>{{ vscale(60) }}</height>
    <orientation>horizontal</orientation>
    <onup>noop</onup>
    <onleft>9000</onleft>
    <onright condition="Control.IsVisible(204)">204</onright>
    <onright>noop</onright>
    <ondown condition="Control.IsVisible(350)">350</ondown>
    {% if episodes %}
    <ondown>400</ondown>
    {% else %}
    <ondown condition="!String.IsEmpty(Window.Property(disable_playback)) + String.IsEmpty(Window.Property(watchlist_enabled))">400</ondown>
    <ondown>300</ondown>
    {% endif %}
    {% for layout in ('itemlayout', 'focusedlayout') %}
    <{{ layout }} width="176" height="{{ vscale(60) }}">
        {% if layout == 'focusedlayout' %}
        <control type="image">
            <visible>Control.HasFocus(205)</visible>
            <width>164</width>
            <height>{{ vscale(60) }}</height>
            <texture border="12" colordiffuse="55FFFFFF">script.plex/white-square-rounded.png</texture>
        </control>
        {% endif %}
        <control type="label">
            <posx>8</posx>
            <width>148</width>
            <height>{{ vscale(60) }}</height>
            <font>font12</font>
            <align>center</align>
            <aligny>center</aligny>
            <textcolor>FFFFFFFF</textcolor>
            {% if layout == 'focusedlayout' %}
            <scroll>true</scroll>
            {% endif %}
            <label>$INFO[ListItem.Label]</label>
        </control>
        <control type="image">
            <visible>!String.IsEmpty(ListItem.Property(current))</visible>
            <posx>50</posx>
            <posy>{{ vscale(54) }}</posy>
            <width>64</width>
            <height>{{ vscale(3) }}</height>
            <texture colordiffuse="FFE5A00D">script.plex/white-square.png</texture>
        </control>
    </{{ layout }}>
    {% endfor %}
</control>
