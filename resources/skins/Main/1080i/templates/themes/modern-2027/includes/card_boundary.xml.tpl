<control type="group">
    <visible>!String.IsEmpty(ListItem.Property(is.boundary))</visible>
    <control type="image">
        <posx>0</posx>
        <posy>0</posy>
        <width>240</width>
        <height>{{ vscale(360) }}</height>
        <texture colordiffuse="FF404040">script.plex/white-square.png</texture>
    </control>
    <control type="image">
        <visible>String.IsEmpty(ListItem.Property(is.updating)) + !String.IsEmpty(ListItem.Property(right.boundary))</visible>
        <posx>91.5</posx>
        <posy>{{ vscale(130.5) }}</posy>
        <width>61</width>
        <height>{{ vscale(100) }}</height>
        <texture colordiffuse="40000000">script.plex/indicators/chevron-white.png</texture>
    </control>
    <control type="image">
        <visible>String.IsEmpty(ListItem.Property(is.updating)) + !String.IsEmpty(ListItem.Property(left.boundary))</visible>
        <posx>91.5</posx>
        <posy>{{ vscale(130.5) }}</posy>
        <width>61</width>
        <height>{{ vscale(100) }}</height>
        <texture colordiffuse="40000000">script.plex/indicators/chevron-white-l.png</texture>
    </control>
    <control type="image">
        <visible>!String.IsEmpty(ListItem.Property(is.updating))</visible>
        <posx>58</posx>
        <posy>{{ vscale(116.5) }}</posy>
        <width>128</width>
        <height>{{ vscale(128) }}</height>
        <texture>script.plex/home/busy.gif</texture>
    </control>
</control>
