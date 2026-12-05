<control type="group">
    <visible>!String.IsEmpty(ListItem.Property(episode.number))</visible>
    <posx>452</posx>
    <control type="image">
        <width>60</width>
        <height>{{ vscale(34) }}</height>
        <texture border="8" colordiffuse="E60A0F0D">script.plex/white-square-rounded.png</texture>
    </control>
    <control type="label">
        <width>60</width>
        <height>{{ vscale(34) }}</height>
        <font>font10</font>
        <align>center</align>
        <aligny>center</aligny>
        <textcolor>FFFFFFFF</textcolor>
        <label>$INFO[ListItem.Property(episode.number)]</label>
    </control>
</control>
