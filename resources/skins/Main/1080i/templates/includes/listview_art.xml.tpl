{#- The listview detail pane's art: photo and artist. Param: fallback_dir (the thumb_fallbacks folder). -#}
<control type="group">
    <visible>String.IsEqual(Window.Property(media),photo) | String.IsEqual(Window.Property(media),photodirectory)</visible>
    <control type="image">
        <posx>0</posx>
        <posy>0</posy>
        <width>630</width>
        <height>{{ vscale(355) }}</height>
        <texture colordiffuse="A0000000">script.plex/white-square.png</texture>
    </control>
    <control type="image">
        <posx>0</posx>
        <posy>0</posy>
        <width>630</width>
        <height>{{ vscale(355) }}</height>
        <fadetime>500</fadetime>
        <texture background="true" fallback="{{ fallback_dir|default("script.plex/thumb_fallbacks") }}/photo.png">$INFO[Container(101).ListItem.Thumb]</texture>
        <aspectratio>keep</aspectratio>
    </control>
</control>
<control type="image">
    <visible>String.IsEqual(Window.Property(media),artist)</visible>
    <posx>0</posx>
    <posy>0</posy>
    <width>355</width>
    <height>{{ vscale(355) }}</height>
    <fadetime>500</fadetime>
    <texture background="true" fallback="{{ fallback_dir|default("script.plex/thumb_fallbacks") }}/music.png">$INFO[Container(101).ListItem.Thumb]</texture>
    <aspectratio>scale</aspectratio>
</control>
