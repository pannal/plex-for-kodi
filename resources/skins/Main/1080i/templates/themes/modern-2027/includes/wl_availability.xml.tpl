    <control type="grouplist">
        <visible>!String.IsEmpty(Window.Property(wl_server_availability_verbose))</visible>
        <!-- A line of its own in the content column. The default is the watchlist film screen's
             (script-plex-pre_play-wl.xml.tpl): the streams line between the summary and the buttons, which a
             watchlist film has no stream pills for. Its old 433/130 was the PM4K layout's, beside a poster
             this theme dropped, and drew the row over the title and the meta row. Seasons passes its own. -->
        <posx>{{ posx|default(61) }}</posx>
        <posy>{{ posy|default(355)|vscale }}</posy>
        <width>1360</width>
        <height>{{ vscale(34) }}</height>
        <align>left</align>
        <itemgap>15</itemgap>
        <orientation>horizontal</orientation>
        <usecontrolcoords>true</usecontrolcoords>
        <control type="button">
            <width>auto</width>
            <height>{{ vscale(34) }}</height>
            <font>font12</font>
            <align>center</align>
            <aligny>center</aligny>
            <focusedcolor>FFFFFFFF</focusedcolor>
            <textcolor>FFFFFFFF</textcolor>
            <textoffsetx>15</textoffsetx>
            <texturefocus colordiffuse="40000000" border="8">script.plex/white-square-rounded-top-padded.png</texturefocus>
            <texturenofocus colordiffuse="40000000" border="8">script.plex/white-square-rounded-top-padded.png</texturenofocus>
            <label>[UPPERCASE]$ADDON[{{ core.addon_id }} 34005][/UPPERCASE]</label>
        </control>
        <control type="label">
            <width>1160</width>
            <height>{{ vscale(34) }}</height>
            <font>font12</font>
            <align>left</align>
            <aligny>center</aligny>
            <textcolor>FFFFFFFF</textcolor>
            <scroll>true</scroll>
            <scrollspeed>10</scrollspeed>
            <label>$INFO[Window.Property(wl_server_availability_verbose)]</label>
        </control>
    </control>