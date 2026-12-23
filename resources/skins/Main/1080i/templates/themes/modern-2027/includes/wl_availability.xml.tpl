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
        <control type="grouplist">
            <width>400</width>
            <height>{{ vscale(34) }}</height>
            <itemgap>0</itemgap>
            <orientation>horizontal</orientation>
            <control type="group">
                <width>30</width>
                <height>{{ vscale(34) }}</height>
                <control type="button">
                    <enable>false</enable>
                    <width min="48" max="360">auto</width>
                    <height>{{ vscale(34) }}</height>
                    <font>font12</font>
                    <align>center</align>
                    <aligny>center</aligny>
                    <disabledcolor>00000000</disabledcolor>
                    <shadowcolor>00000000</shadowcolor>
                    <textoffsetx>15</textoffsetx>
                    <texturefocus>-</texturefocus>
                    <texturenofocus border="12" colordiffuse="$INFO[Window(10000).Property(script.plex.menu.chip)]">script.plex/menu/row-focus-10.png</texturenofocus>
                    <label>[UPPERCASE]$ADDON[{{ core.addon_id }} 34005][/UPPERCASE]</label>
                </control>
                <control type="button">
                    <enable>false</enable>
                    <width min="48" max="360">auto</width>
                    <height>{{ vscale(34) }}</height>
                    <font>font12</font>
                    <align>center</align>
                    <aligny>center</aligny>
                    <disabledcolor>FFFFFFFF</disabledcolor>
                    <shadowcolor>00000000</shadowcolor>
                    <textoffsetx>15</textoffsetx>
                    <texturefocus>-</texturefocus>
                    <texturenofocus border="12" colordiffuse="$INFO[Window(10000).Property(script.plex.menu.border)]">script.plex/menu/row-border-10.png</texturenofocus>
                    <label>[UPPERCASE]$ADDON[{{ core.addon_id }} 34005][/UPPERCASE]</label>
                </control>
            </control>
            <control type="label">
                <width min="18" max="330">auto</width>
                <height>{{ vscale(34) }}</height>
                <font>font12</font>
                <textcolor>00000000</textcolor>
                <shadowcolor>00000000</shadowcolor>
                <label>[UPPERCASE]$ADDON[{{ core.addon_id }} 34005][/UPPERCASE]</label>
            </control>
        </control>
        <control type="label">
            <width>1160</width>
            <height>{{ vscale(34) }}</height>
            <font>font12</font>
            <align>left</align>
            <aligny>center</aligny>
            <textcolor>FFFFFFFF</textcolor>
            <scroll>true</scroll>
            <scrollspeed>35</scrollspeed>
            <label>$INFO[Window.Property(wl_server_availability_verbose)]</label>
        </control>
    </control>