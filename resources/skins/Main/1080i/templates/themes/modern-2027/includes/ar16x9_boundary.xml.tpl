<control type="group">
    <visible>!String.IsEmpty(ListItem.Property(is.boundary))</visible>
    <control type="image">
        <posx>0</posx>
        <posy>0</posy>
        <width>512</width>
        <height>{{ vscale(288) }}</height>
        {% if boundary_plain %}<texture colordiffuse="FF404040">script.plex/white-square.png</texture>{% else %}<texture>script.plex/masks/ar16x9-mask.png</texture>
        <colordiffuse>FF404040</colordiffuse>{% endif %}
    </control>
    <control type="image">
        <visible>String.IsEmpty(ListItem.Property(is.updating)) + !String.IsEmpty(ListItem.Property(right.boundary))</visible>
        <posx>225.5</posx>
        <posy>{{ vscale(94) }}</posy>
        <width>61</width>
        <height>{{ vscale(100) }}</height>
        <texture colordiffuse="40000000">script.plex/indicators/chevron-white.png</texture>
    </control>
    <control type="image">
        <visible>String.IsEmpty(ListItem.Property(is.updating)) + !String.IsEmpty(ListItem.Property(left.boundary))</visible>
        <posx>225.5</posx>
        <posy>{{ vscale(94) }}</posy>
        <width>61</width>
        <height>{{ vscale(100) }}</height>
        <texture colordiffuse="40000000">script.plex/indicators/chevron-white-l.png</texture>
    </control>
    <control type="image">
        <visible>!String.IsEmpty(ListItem.Property(is.updating))</visible>
        <posx>192</posx>
        <posy>{{ vscale(80) }}</posy>
        <width>128</width>
        <height>{{ vscale(128) }}</height>
        <texture>script.plex/home/busy.gif</texture>
    </control>
</control>
