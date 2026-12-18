<control type="image">
    <posx>153r</posx>
    <posy>{{ wordmark_y|vscale }}</posy>
    <width>93</width>
    <height>{{ vscale(43) }}</height>
    <!-- the server type's wordmark (lib/providers.py SKIN_PROPERTY); Silo's and Jellyfin's are not Plex's shape -->
    <aspectratio>keep</aspectratio>
    <texture>script.plex/home/$INFO[Window(10000).Property(script.plex.server_type)].png</texture>
</control>
