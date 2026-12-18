<control type="group">
    <visible>!String.IsEmpty(ListItem.Property(is.boundary))</visible>
    <control type="image">
        <posx>0</posx>
        <posy>0</posy>
        <width>240</width>
        <height>{{ vscale(360) }}</height>
        <texture>script.plex/masks/poster-mask.png</texture>
        <colordiffuse>FF404040</colordiffuse>
    </control>
    <control type="image">
        <visible>String.IsEmpty(ListItem.Property(is.updating)) + !String.IsEmpty(ListItem.Property(right.boundary))</visible>
        <posx>89.5</posx>
        <posy>{{ vscale(130) }}</posy>
        <width>61</width>
        <height>{{ vscale(100) }}</height>
        <texture colordiffuse="40000000">script.plex/indicators/chevron-white.png</texture>
    </control>
    <control type="image">
        <visible>String.IsEmpty(ListItem.Property(is.updating)) + !String.IsEmpty(ListItem.Property(left.boundary))</visible>
        <posx>89.5</posx>
        <posy>{{ vscale(130) }}</posy>
        <width>61</width>
        <height>{{ vscale(100) }}</height>
        <texture colordiffuse="40000000">script.plex/indicators/chevron-white-l.png</texture>
    </control>
    <control type="image">
        <visible>!String.IsEmpty(ListItem.Property(is.updating))</visible>
        <posx>56</posx>
        <posy>{{ vscale(116) }}</posy>
        <width>128</width>
        <height>{{ vscale(128) }}</height>
        <texture>script.plex/home/busy.gif</texture>
    </control>
</control>
