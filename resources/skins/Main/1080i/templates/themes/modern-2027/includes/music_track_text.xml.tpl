{# The player screens' track text: the title and, under it, the artist and album, centred in a 1250-wide block at the
   given x, 785 down. Parameter: x. #}
<control type="group">
    <posx>{{ x }}</posx>
    <posy>{{ vscale(785) }}</posy>
    <control type="label">
        <posx>0</posx>
        <posy>0</posy>
        <width>1250</width>
        <height>{{ vscale(61) }}</height>
        <font>font45_title</font>
        <align>center</align>
        <aligny>top</aligny>
        <scroll>true</scroll>
        <scrollspeed>35</scrollspeed>
        <textcolor>FFD2CCCE</textcolor>
        <label>$INFO[MusicPlayer.Title]</label>
    </control>
    <control type="label">
        <posx>0</posx>
        <posy>{{ vscale(68) }}</posy>
        <width>1250</width>
        <height>{{ vscale(30) }}</height>
        <font>font10</font>
        <align>center</align>
        <textcolor>FFD2CCCE</textcolor>
        <shadowcolor>66000000</shadowcolor>
        <label>$INFO[MusicPlayer.Artist]$INFO[MusicPlayer.Album, • ]</label>
    </control>
</control>