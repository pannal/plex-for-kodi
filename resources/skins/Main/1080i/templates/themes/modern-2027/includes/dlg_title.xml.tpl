{# The settings and pickers' heading: font25_title, centred in the panel's top 66. Parameter: prop (the window property
   holding the text). #}
<control type="label">
        <posx>40</posx>
        <posy>0</posy>
        <width>560</width>
        <height>{{ vscale(66) }}</height>
        <font>font25_title</font>
        <align>center</align>
        <aligny>center</aligny>
        <textcolor>FFEEEEEE</textcolor>
        <scroll>true</scroll>
        <scrollspeed>15</scrollspeed>
        <label>$INFO[Window.Property({{ prop }})]</label>
    </control>