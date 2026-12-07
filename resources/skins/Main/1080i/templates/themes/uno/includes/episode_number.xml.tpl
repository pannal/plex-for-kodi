<control type="group">
    <visible>!String.IsEmpty(ListItem.Property(episode.number))</visible>
    <posx>0</posx>
    <control type="image">
        <width>48</width>
        <height>{{ vscale(27) }}</height>
        <texture flipx="true" colordiffuse="E60A0F0D">script.plex/masks/badge-mask-tr.png</texture>
    </control>
    <control type="label">
        <width>48</width>
        <height>{{ vscale(27) }}</height>
        <animation effect="zoom" start="80" end="80" time="0" center="auto" condition="true">Conditional</animation>
        <font>font10</font>
        <align>center</align>
        <aligny>center</aligny>
        <textcolor>FFFFFFFF</textcolor>
        <label>$INFO[ListItem.Property(episode.number)]</label>
    </control>
</control>
