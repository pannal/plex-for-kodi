<control type="group">
    <visible>!String.IsEmpty(ListItem.Property(episode.number))</visible>
    <posx>432</posx>
    <control type="image">
        <width>80</width>
        <height>{{ vscale(42) }}</height>
        <texture border="8" colordiffuse="E60A0F0D">script.plex/white-square-rounded.png</texture>
    </control>
    <control type="label">
        <width>80</width>
        <height>{{ vscale(42) }}</height>
        <font>font12</font>
        <align>center</align>
        <aligny>center</aligny>
        <textcolor>FFFFFFFF</textcolor>
        <label>$INFO[ListItem.Property(episode.number)]</label>
    </control>
</control>
